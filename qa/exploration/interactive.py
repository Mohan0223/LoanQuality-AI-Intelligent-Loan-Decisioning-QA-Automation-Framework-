"""Agent-chosen browser actions with a sanitized journal, not human manual execution."""

import hashlib
import json
import re
import secrets
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import httpx
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def now():
    return datetime.now(UTC).isoformat()


def fingerprint():
    digest = hashlib.sha256()
    project = ROOT.parent
    for directory in ("frontend/src", "backend/app", "backend/migrations/versions"):
        for file in sorted((project / directory).rglob("*")):
            if file.suffix in {".py", ".tsx", ".ts", ".css"}:
                digest.update(str(file.relative_to(project)).replace("\\", "/").encode())
                digest.update(file.read_bytes())
    return digest.hexdigest()


def main():
    from fixtures.database import guarded_connection
    from pages.portal import Portal
    from tests.frontend.conftest import UITarget

    run_id = "EXP09-" + uuid4().hex[:12]
    output = ROOT / "reports/phase9-exploration" / run_id
    output.mkdir(parents=True)
    private = set()
    records = []
    command_file = ROOT.parent / ".local" / f"phase9-commands-{run_id}.jsonl"
    command_file.touch(exist_ok=False)

    def commands():
        with command_file.open(encoding="utf-8") as stream:
            while True:
                line = stream.readline()
                if line.strip():
                    yield line
                else:
                    time.sleep(0.15)

    def emit(record):
        body = json.dumps(record, ensure_ascii=False)
        for value in private:
            body = body.replace(value, "[REDACTED]")
        safe = json.loads(body)
        records.append(safe)
        (output / "journal.json").write_text(
            json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        print(json.dumps(safe, ensure_ascii=True), flush=True)

    connection = guarded_connection("TEST_DATABASE_URL", "loanquality_test")
    accounts = {}
    with httpx.Client(base_url="http://127.0.0.1:8001", timeout=10) as client:
        target = UITarget(connection, client, ROOT.parent / ".local/mail/test")
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge", headless=True)
            context = browser.new_context(
                viewport={"width": 1280, "height": 900}, accept_downloads=True
            )
            page = context.new_page()
            portal = Portal(page, target.base_url)
            emit(
                {
                    "type": "SESSION",
                    "mode": "AGENT_GUIDED_INTERACTIVE",
                    "human_manual_execution": False,
                    "run_id": run_id,
                    "started_at": now(),
                    "browser": browser.version,
                    "app_version": client.get("/api/v1/system/version").json()["data"],
                    "source_sha256": fingerprint(),
                    "evidence_directory": str(output.relative_to(ROOT.parent)),
                    "command_file": str(command_file.relative_to(ROOT.parent)),
                }
            )
            try:
                for raw in commands():
                    command = json.loads(raw)
                    action = command["action"]
                    if action == "finish":
                        break
                    record = {"type": "ACTION", "at": now(), "command": command}
                    try:
                        if action == "account":
                            name = command["alias"]
                            account = target.new_account()
                            password = secrets.token_urlsafe(24) + "!9aA"
                            private.add(password)
                            portal.register(account, password)
                            token = target.token(account, "VERIFY_EMAIL")
                            private.add(token)
                            portal.verify(token)
                            portal.sign_in(account, password)
                            page.get_by_role("heading", name="Overview", exact=True).wait_for()
                            accounts[name] = (account, password)
                            record["synthetic_account_reference"] = account.email
                            record["setup"] = (
                                "UI account setup is scripted; it is not a manual case result."
                            )
                        elif action == "signin":
                            account, password = accounts[command["alias"]]
                            portal.sign_in(account, password)
                            page.get_by_role("heading", name="Overview", exact=True).wait_for()
                        elif action == "goto":
                            path = command["path"]
                            if not path.startswith("/") or path.startswith("//"):
                                raise ValueError("Only local application paths are allowed.")
                            portal.open(path)
                        elif action == "fill":
                            if re.search("password|token|code", command["label"], re.I):
                                raise ValueError(
                                    "Secret form values belong only to protected setup actions."
                                )
                            value = command["value"]
                            if value == "@yesterday":
                                value = (datetime.now(UTC).date() - timedelta(days=1)).isoformat()
                            page.get_by_label(command["label"], exact=True).fill(value)
                        elif action in {"click", "focus"}:
                            locator = page.get_by_role(
                                command.get("role", "button"), name=command["name"], exact=True
                            )
                            locator.click() if action == "click" else locator.focus()
                        elif action == "select":
                            page.get_by_label(command["label"], exact=True).select_option(
                                command["value"]
                            )
                        elif action == "press":
                            page.keyboard.press(command["key"])
                        elif action == "viewport":
                            page.set_viewport_size(
                                {"width": command["width"], "height": command["height"]}
                            )
                        elif action == "choose_template":
                            with page.expect_download() as downloaded:
                                page.get_by_role(
                                    "button", name="Download synthetic template", exact=True
                                ).click()
                            download = downloaded.value
                            content = Path(download.path()).read_bytes()
                            extension = download.suggested_filename.rsplit(".", 1)[-1]
                            page.get_by_label(
                                "Generated synthetic document", exact=True
                            ).set_input_files(
                                {
                                    "name": download.suggested_filename,
                                    "buffer": content,
                                    "mimeType": {
                                        "pdf": "application/pdf",
                                        "png": "image/png",
                                        "jpeg": "image/jpeg",
                                        "jpg": "image/jpeg",
                                    }[extension],
                                }
                            )
                            record["template"] = {
                                "bytes": len(content),
                                "sha256": hashlib.sha256(content).hexdigest(),
                            }
                        elif action == "fetch":
                            path = command["path"]
                            if not path.startswith("/api/v1/") or "/auth/" in path:
                                raise ValueError("Only non-auth local API evidence is allowed.")
                            reply = page.request.get("http://127.0.0.1:8001" + path)
                            record["response"] = {
                                "status": reply.status,
                                "content_type": reply.headers.get("content-type"),
                                "bytes": len(reply.body()),
                            }
                            if "application/json" in reply.headers.get("content-type", ""):
                                body = reply.json()
                                record["response"]["body"] = body
                        elif action == "storage":
                            rows = connection.execute(
                                "SELECT d.id,d.expires_on,d.purged_at IS NOT NULL,"
                                "d.encrypted_content IS NOT NULL FROM kyc_documents d "
                                "JOIN loan_applications l ON l.id=d.application_id "
                                "JOIN applicants a ON a.id=l.applicant_id "
                                "JOIN users u ON u.id=a.user_id "
                                "WHERE l.id=%s AND u.email=ANY(%s)",
                                (
                                    command["application_id"],
                                    [item[0].email for item in accounts.values()],
                                ),
                            ).fetchall()
                            record["storage"] = [
                                {
                                    "document_id": str(row[0]),
                                    "expires_on": row[1].isoformat(),
                                    "purged": row[2],
                                    "encrypted_content_present": row[3],
                                }
                                for row in rows
                            ]
                            connection.rollback()
                        elif action == "capture":
                            if page.locator('input[type="password"]').count() or re.search(
                                r"/(verify-email|reset-password)", page.url
                            ):
                                raise ValueError("Capture is disabled on credential/token forms.")
                            name = command["name"]
                            if re.fullmatch(r"[a-z0-9-]{1,64}", name) is None:
                                raise ValueError("Use a safe evidence name.")
                            path = output / (name + ".png")
                            page.locator("#main-content").screenshot(path=str(path))
                            record["screenshot"] = str(path.relative_to(ROOT.parent))
                        elif action == "inspect":
                            pass
                        else:
                            raise ValueError("Unsupported interactive action.")
                        record["headings"] = page.get_by_role("heading").all_text_contents()
                        record["main_text"] = page.locator("#main-content").inner_text(
                            timeout=5000
                        )[:6500]
                        record["focus"] = page.evaluate(
                            "() => ({tag:document.activeElement.tagName, "
                            "text:document.activeElement.textContent?.slice(0,120), "
                            "label:document.activeElement.getAttribute('aria-label')})"
                        )
                        record["url"] = page.evaluate("location.href")
                    except Exception as error:
                        record["action_error_type"] = type(error).__name__
                    emit(record)
            finally:
                context.close()
                browser.close()
                try:
                    target.cleanup()
                    emit(
                        {
                            "type": "CLEANUP",
                            "at": now(),
                            "generated_accounts": len(accounts),
                            "result": "SCOPED_CLEANUP_COMPLETED",
                        }
                    )
                finally:
                    connection.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
