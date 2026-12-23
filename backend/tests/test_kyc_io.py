"""Canonical output, application binding and rejection without untrusted parsing."""

import hashlib
import json
import re
from dataclasses import FrozenInstanceError
from datetime import date, datetime
from io import BytesIO
from typing import Any, NoReturn
from uuid import UUID

import pytest
from PIL import Image

from app.services.kyc_io import (
    SYNTHETIC_NOTICE,
    DocumentError,
    ValidatedDocument,
    generate_template,
    validate_upload,
)

APPLICATION = UUID("00000000-0000-4000-8000-000000000001")
OTHER_APPLICATION = UUID("00000000-0000-4000-8000-000000000002")
EXPIRES = date(2030, 6, 1)
KEY = bytes(range(32))  # Deliberately public unit fixture, never a configured private key.
MIMES = {"pdf": "application/pdf", "png": "image/png", "jpeg": "image/jpeg"}


def template(format: str = "pdf", **changes: Any) -> bytes:
    arguments = {
        "application_id": APPLICATION,
        "document_type": "SYNTHETIC_IDENTITY",
        "synthetic_identity_reference": "SYN-ID-QA1",
        "expires_on": EXPIRES,
        "format": format,
        "key": KEY,
        **changes,
    }
    return generate_template(**arguments)


def validate(content: bytes, format: str = "pdf", **changes: Any) -> ValidatedDocument:
    extension = "jpg" if format == "jpeg" else format
    arguments = {
        "content": content,
        "filename": f"SYN-document.{extension}",
        "content_type": MIMES[format],
        "application_id": APPLICATION,
        "document_type": "SYNTHETIC_IDENTITY",
        "synthetic_identity_reference": "SYN-ID-QA1",
        "expires_on": EXPIRES,
        "key": KEY,
        "max_file_bytes": 5 * 1024 * 1024,
        **changes,
    }
    return validate_upload(**arguments)


def error_code(content: bytes, status: int, code: str, **changes: Any) -> None:
    with pytest.raises(DocumentError) as caught:
        validate(content, **changes)
    assert caught.value.status_code == status
    assert caught.value.code == code
    assert str(caught.value) == caught.value.message


@pytest.mark.parametrize("format", ["pdf", "png", "jpeg"])
def test_generated_templates_are_deterministic_and_roundtrip_exactly(format: str) -> None:
    content = template(format)
    assert content == template(format)
    result = validate(content, format)
    assert result.content == content
    assert result.format == format
    assert result.media_type == MIMES[format]
    assert result.sha256 == hashlib.sha256(content).hexdigest()
    assert result.size_bytes == len(content) > 0
    assert result.download_extension == ("jpg" if format == "jpeg" else format)
    with pytest.raises(FrozenInstanceError):
        result.size_bytes = 0  # type: ignore[misc]


def test_generated_pdf_has_finite_consistent_stream_and_cross_reference_offsets() -> None:
    content = template()
    assert content.startswith(b"%PDF-1.4\n") and content.endswith(b"\n%%EOF\n")
    assert content.count(b"endobj\n") == 5
    assert SYNTHETIC_NOTICE.encode() in content
    assert b"/Count 1" in content
    assert all(token not in content for token in (b"/JavaScript", b"/OpenAction", b"/EmbeddedFile"))
    stream = re.search(rb"/Length ([0-9]+) >>\nstream\n(.*?)endstream", content, re.S)
    assert stream is not None and int(stream[1]) == len(stream[2])
    xref = re.search(rb"startxref\n([0-9]+)\n", content)
    assert xref is not None
    section = content[int(xref[1]) :]
    assert section.startswith(b"xref\n0 6\n0000000000 65535 f \n")
    for number, row in enumerate(section.splitlines()[3:8], start=1):
        offset = int(row.split()[0])
        assert content[offset:].startswith(f"{number} 0 obj\n".encode())


@pytest.mark.parametrize("format", ["png", "jpeg"])
def test_trusted_image_output_fully_decodes_with_bound_metadata(format: str) -> None:
    with Image.open(BytesIO(template(format))) as image:
        assert image.size == (500, 320)
        assert image.format == format.upper()
        image.load()
        raw = image.info["LoanQualitySynthetic"] if format == "png" else image.info["comment"]
        metadata = json.loads(raw)
        assert metadata["template_version"] == "TEMPLATE-V1"
        assert metadata["application_id"] == str(APPLICATION)
        assert metadata["synthetic_identity_reference"] == "SYN-ID-QA1"
        assert metadata["format"] == format
        assert re.fullmatch(r"[0-9a-f]{64}", metadata["signature"])
        assert set(image.info).isdisjoint({"exif", "icc_profile", "xmp"})


@pytest.mark.parametrize(
    "document_type",
    ["SYNTHETIC_IDENTITY", "MOCK_PAN", "ADDRESS_PROOF", "INCOME_PROOF", "EMPLOYMENT_PROOF"],
)
def test_all_controlled_document_categories_are_bound(document_type: str) -> None:
    content = template(document_type=document_type)
    assert validate(content, document_type=document_type).content == content


@pytest.mark.parametrize("filename", ["SYN-proof.JPG", "SYN-proof.jpeg", "SYN-proof.JPEG"])
def test_jpeg_aliases_and_case_insensitive_extensions(filename: str) -> None:
    assert validate(template("jpeg"), "jpeg", filename=filename).download_extension == "jpg"


@pytest.mark.parametrize(
    "filename",
    [
        "../SYN-proof.pdf",
        "SYN-../proof.pdf",
        "SYN-proof..pdf",
        "C:\\SYN-proof.pdf",
        "\\\\server\\SYN-proof.pdf",
        "SYN-proof.pdf:stream",
        "CON.pdf",
        "NUL.pdf",
        "LPT1.pdf",
        "SYN-proof.pdf.",
        "SYN-proof.pdf ",
        "SYN-proof\r\n.pdf",
        "SYN-proof\x00.pdf",
        "SYN-pröof.pdf",
        "proof.pdf",
        "syn-proof.pdf",
        "SYN-" + "x" * 93 + ".pdf",
    ],
)
def test_unsafe_or_non_synthetic_names_are_rejected(filename: str) -> None:
    error_code(template(), 422, "invalid_filename", filename=filename)


@pytest.mark.parametrize(
    "changes",
    [
        {"filename": "SYN-proof.exe"},
        {"filename": "SYN-proof.pdf.exe"},
        {"filename": "SYN-proof"},
        {"filename": "SYN-proof.png", "content_type": "image/png"},
        {"content_type": "text/html"},
        {"content_type": "application/pdf; charset=utf-8"},
    ],
)
def test_extension_mime_and_magic_must_agree(changes: dict[str, str]) -> None:
    error_code(template(), 415, "unsupported_document_type", **changes)


@pytest.mark.parametrize("format", ["pdf", "png", "jpeg"])
def test_corrupt_truncated_and_appended_content_is_rejected(format: str) -> None:
    content = template(format)
    for changed in (content[:-1], content[:-1] + b"X", content + b"\n<script>forged</script>"):
        error_code(changed, 422, "synthetic_template_required", format=format)


@pytest.mark.parametrize(
    "changes",
    [
        {"application_id": OTHER_APPLICATION},
        {"document_type": "ADDRESS_PROOF"},
        {"synthetic_identity_reference": "SYN-ID-OTHER"},
        {"expires_on": date(2030, 6, 2)},
        {"key": b"x" * 32},
    ],
)
def test_signed_content_cannot_move_between_application_metadata_or_keys(
    changes: dict[str, Any],
) -> None:
    error_code(template(), 422, "synthetic_template_required", **changes)


def test_untrusted_content_is_never_decoded(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden_open(*args: object, **kwargs: object) -> NoReturn:
        raise AssertionError("Untrusted image content must never be decoded.")

    monkeypatch.setattr(Image, "open", forbidden_open)
    error_code(b"%PDF-1.4\nmalformed\n%%EOF\n", 422, "synthetic_template_required")
    error_code(b"\x89PNG\r\n\x1a\nnot-an-image", 422, "synthetic_template_required", format="png")
    error_code(b"\xff\xd8\xffnot-an-image", 422, "synthetic_template_required", format="jpeg")
    assert validate(template("png"), "png").format == "png"


def test_empty_size_boundary_and_executable_magic() -> None:
    content = template()
    assert validate(content, max_file_bytes=len(content)).size_bytes == len(content)
    error_code(content, 413, "document_too_large", max_file_bytes=len(content) - 1)
    error_code(b"", 400, "empty_document")
    error_code(b"MZ executable", 415, "unsupported_document_type")


@pytest.mark.parametrize("limit", [0, -1, True, 1.5])
def test_invalid_size_configuration_is_not_silently_accepted(limit: Any) -> None:
    with pytest.raises(ValueError, match="positive integer"):
        validate(template(), max_file_bytes=limit)


@pytest.mark.parametrize("key", [b"", b"x" * 31, b"x" * 33, "x" * 32])
def test_signing_key_must_be_raw_32_bytes(key: Any) -> None:
    with pytest.raises(ValueError, match="exactly 32 bytes"):
        template(key=key)


@pytest.mark.parametrize(
    "changes",
    [
        {"document_type": "IDENTITY"},
        {"synthetic_identity_reference": "ACTUAL-PAN-REFERENCE"},
        {"synthetic_identity_reference": "SYN-ID-"},
        {"synthetic_identity_reference": "SYN-ID-X\n"},
        {"synthetic_identity_reference": "SYN-ID-" + "X" * 44},
        {"format": "jpg"},
        {"format": "PNG"},
        {"application_id": str(APPLICATION)},
        {"expires_on": "2030-06-01"},
        {"expires_on": datetime(2030, 6, 1)},
    ],
)
def test_metadata_uses_strict_typed_synthetic_values(changes: dict[str, Any]) -> None:
    with pytest.raises(DocumentError) as caught:
        template(**changes)
    assert caught.value.code == "invalid_document_metadata"


def test_maximum_reference_length_and_expired_date_remain_bound() -> None:
    reference = "SYN-ID-" + "X" * 43
    past = date(2020, 1, 1)
    content = template(synthetic_identity_reference=reference, expires_on=past)
    assert (
        validate(content, synthetic_identity_reference=reference, expires_on=past).content
        == content
    )
