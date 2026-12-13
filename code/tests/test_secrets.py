"""Secrets hygiene: the template holds names only; the packaging check catches keys."""
import re
import zipfile

import pytest

from config.settings import CODE_DIR
from runner.package_check import scan_zip

pytestmark = pytest.mark.fast


def test_env_example_has_names_only():
    p = CODE_DIR / ".env.example"
    assert p.is_file(), "code/.env.example is the documented template"
    filled = []
    for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        assert "=" in s, f"line {n} is not NAME="
        value = re.split(r"\s+#", s.split("=", 1)[1], maxsplit=1)[0].strip()
        if value:
            filled.append(s.split("=", 1)[0])
    assert filled == [], f"values must be empty in .env.example: {filled}"


def test_env_file_is_gitignored():
    gi = (CODE_DIR.parent / ".gitignore").read_text()
    assert re.search(r"^\.env$", gi, re.M)


def _zip(tmp_path, files: dict) -> str:
    z = tmp_path / "code.zip"
    with zipfile.ZipFile(z, "w") as f:
        for name, data in files.items():
            f.writestr(name, data)
    return z


def test_package_check_flags_key_shaped_strings(tmp_path):
    env = tmp_path / ".env"
    env.write_text("GEMINI_API_KEY=" + "not-a-real-key-but-long-enough\n")  # built at runtime
    fake_google = "AIza" + "B" * 35
    z = _zip(tmp_path, {
        "code/ok.py": "print('hello')\n",
        "code/leak1.md": f"key {fake_google}\n",
        "code/leak2.txt": "sk-ant-" + "x" * 30,
        "code/leak3.log": "OPENAI_API_KEY=" + "abcdefghijklmnopqrstuv",  # built at runtime: no key-shaped literal in source
        "code/leak4.json": '{"k": "not-a-real-key-but-long-enough"}',
        "code/.env": "X=1",
    })
    found = scan_zip(z, env_file=env)
    members = {m for m, _ in found}
    assert {"code/leak1.md", "code/leak2.txt", "code/leak3.log", "code/leak4.json", "code/.env"} <= members
    assert "code/ok.py" not in members


def test_package_check_passes_clean_archive_and_names_only_template(tmp_path):
    z = _zip(tmp_path, {"code/main.py": "x = 1\n",
                        "code/.env.example": "GEMINI_API_KEY=\nGROQ_API_KEY=\nOPENROUTER_API_KEY=\nAGENT_MODEL=\n"})
    assert scan_zip(z, env_file=tmp_path / "missing.env") == []


def test_package_check_flags_nvidia_key(tmp_path):
    import zipfile

    from runner.package_check import scan_zip
    z = tmp_path / "code.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("code/x.py", "k = 'nvapi-" + "A" * 40 + "'\n")
    assert any("nvidia_key" in str(f) for f in scan_zip(z, tmp_path / "missing.env"))
