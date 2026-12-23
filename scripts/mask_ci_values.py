"""Register generated local test keys for GitHub log masking; emit nothing locally."""

import ast
import os
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]


def emit_masks(values, emit, *, github_actions):
    if not github_actions:
        return 0
    count = 0
    for value in sorted({value for value in values if isinstance(value, str) and len(value) >= 12}):
        escaped = value.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
        emit("::add-mask::" + escaped)
        count += 1
    return count


def main():
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return
    private = set()
    for key, value in dotenv_values(ROOT / ".env").items():
        if not value:
            continue
        if key.endswith(("_SECRET", "_KEY", "_PASSWORD", "DATABASE_URL")):
            private.add(value)
        if key.endswith("DATABASE_URL"):
            password = make_url(value).password
            if password:
                private.add(password)
    for file in (ROOT / "backend/tests").rglob("*.py"):
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Assign)
                and isinstance(node.value, ast.Constant)
                and isinstance(node.value.value, str)
                and any(
                    isinstance(target, ast.Name) and "PASSWORD" in target.id
                    for target in node.targets
                )
            ):
                private.add(node.value.value)
    emit_masks(private, print, github_actions=True)


if __name__ == "__main__":
    main()
