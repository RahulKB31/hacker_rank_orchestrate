"""Packaging check: refuse a zip that contains a secret.

  .venv/bin/python code/runner/package_check.py code.zip [more.zip ...]

Fails (exit 1) if any member is a .env file, or any member's text contains a key-shaped
string (Google AIza..., Anthropic sk-ant-..., OpenAI sk-..., NVIDIA nvapi-..., Groq gsk_...,
OpenRouter sk-or-v1-..., generic `*_API_KEY=<value>`)
or the literal value of any key set in code/.env. Matches are reported by member and
pattern name only; the matched text is never printed.
"""
from __future__ import annotations

import os
import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config.settings import ENV_FILE  # noqa: E402

PATTERNS = {
    "google_api_key": re.compile(rb"AIza[0-9A-Za-z_\-]{35}"),
    "anthropic_key": re.compile(rb"sk-ant-[0-9A-Za-z_\-]{20,}"),
    "nvidia_key": re.compile(rb"nvapi-[0-9A-Za-z_\-]{20,}"),
    "groq_key": re.compile(rb"\bgsk_[0-9A-Za-z]{20,}"),
    "openrouter_key": re.compile(rb"\bsk-or-(?:v1-)?[0-9A-Za-z_\-]{20,}"),
    "openai_key": re.compile(rb"\bsk-(?:proj-)?[0-9A-Za-z_\-]{20,}"),
    # same line only: an empty NAME= followed by the next NAME on a new line is not a value
    "assigned_api_key": re.compile(rb"[A-Z_]*API_KEY[ \t]*[=:][ \t]*['\"]?[0-9A-Za-z_\-]{16,}"),
}


def _env_values(path: Path = ENV_FILE) -> list[bytes]:
    vals = []
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                v = re.split(r"\s+#", v.strip(), maxsplit=1)[0].strip().strip("'\"")
                if re.search(r"KEY|TOKEN|SECRET", k) and len(v) >= 8:
                    vals.append(v.encode())
    return vals


def scan_zip(zpath: Path, env_file: Path = ENV_FILE) -> list[tuple[str, str]]:
    """[(member, finding)] for every problem found."""
    found = []
    secrets = _env_values(env_file)
    with zipfile.ZipFile(zpath) as z:
        for info in z.infolist():
            name = info.filename
            if Path(name).name == ".env" or Path(name).name.startswith(".env.") and Path(name).name != ".env.example":
                found.append((name, "env file in archive"))
            if info.is_dir():
                continue
            data = z.read(info)
            if name.endswith(".zip"):
                found.append((name, "nested zip not scanned"))
            for pname, pat in PATTERNS.items():
                if pat.search(data):
                    found.append((name, pname))
            if any(s in data for s in secrets):
                found.append((name, "value of a key in code/.env"))
    return found


def main(argv: list[str]) -> int:
    bad = 0
    for z in argv or ["code.zip"]:
        res = scan_zip(Path(z))
        for member, what in res:
            print(f"{z}: {member}: {what}")
        print(f"{z}: {'FAIL' if res else 'ok'} ({len(res)} findings)")
        bad += bool(res)
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
