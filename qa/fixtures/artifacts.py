"""Stable phase/browser screenshot names that preserve earlier phase evidence."""

import os


def report_prefix():
    phase = os.environ.get("QA_REPORT_PHASE", "phase10")
    if phase not in {f"phase{number}" for number in range(4, 11)}:
        raise ValueError("Unsupported report phase.")
    engine = os.environ.get("QA_BROWSER", "edge")
    if engine not in {"edge", "chromium", "firefox", "webkit"}:
        raise ValueError("Unsupported report browser.")
    return f"{phase}-{engine}" if phase == "phase10" else phase
