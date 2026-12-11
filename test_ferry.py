from ferry import format_size, scan, detect_dependencies, pack, unpack
import pytest
import zipfile
import json


def test_format_size():
    assert format_size(1024) == "1.00 KiB"
def test_scan(tmp_path):
    (tmp_path / "main.py").write_text("print('Hello')")
    (tmp_path / ".env").write_text("SECRET=123")
    results = scan(tmp_path)
    assert (tmp_path / "main.py") in results
    assert (tmp_path / ".env") not in results
def test_gitignore(tmp_path):
    (tmp_path / "main.py").write_text("print('Hello')")
    (tmp_path / "debug.log").write_text("Debug information")
    (tmp_path / ".gitignore").write_text("*.log")
    results = scan(tmp_path)
    assert (tmp_path / "main.py") in results
    assert (tmp_path / "debug.log") not in results
    assert (tmp_path / ".gitignore") in results
def test_ignored_directories(tmp_path):
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "index.js").write_text("test")
    (tmp_path / "main.py").write_text("print('Hello')")
    (tmp_path / ".venv").mkdir()
    (tmp_path / ".venv" / "config.txt").write_text("test")
    (tmp_path / "README.md").write_text("# Test")
    results = scan(tmp_path)
    assert (tmp_path / "node_modules") not in results
    assert (tmp_path / "node_modules" / "index.js") not in results
    assert (tmp_path / ".venv") not in results
    assert (tmp_path / ".venv" / "config.txt") not in results
    assert (tmp_path / "README.md") in results
    assert (tmp_path / "main.py") in results
    assert len(results) == 2
def test_detect_dependencies(tmp_path):
    (tmp_path / "requirements.txt").write_text("")
    (tmp_path / "package-lock.json").write_text("")
    (tmp_path / "Cargo.toml").write_text("")
    result = detect_dependencies(tmp_path)
    assert "pip install -r requirements.txt" in result
    assert "npm ci" in result
    assert "cargo build" in result
    assert "go mod download" not in result
def test_round_trip(tmp_path):
    original = tmp_path / "original"
    archive = tmp_path / "project.ferry"
    restored = tmp_path / "restored"

    original.mkdir()
    (original / "main.py").write_text("print('Hello')")
    (original / "README.md").write_text("# Test Project")
    (original / "src").mkdir()
    src = original / "src"
    (src / "utils.py").write_text("x = 10")
    (original / ".env").write_text("SECRET=123")

    pack(original, archive)
    unpack(archive, restored)

    assert (original / "main.py").read_text() == (restored / "main.py").read_text()
    assert (original / "README.md").read_text() == (restored / "README.md").read_text()
    assert (src / "utils.py").read_text() == (restored / "src" / "utils.py").read_text()
    assert not (restored / ".env").exists()
def test_invalid_archive(tmp_path):
    archive_path = tmp_path / "invalid.ferry"
    restored = tmp_path / "restored"

    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("hello.txt", "Hello")

    with pytest.raises(ValueError):
        unpack(archive_path, restored)

    assert not restored.exists()
def test_unsafe_path(tmp_path):
    archive_path = tmp_path / "unsafe.ferry"
    restored = tmp_path / "restored"
    manifest = {
        "version": 1,
        "project_name": "Test",
        "file_count": 1,
        "original_size": 5
    }


    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("manifest.json", json.dumps(manifest))
        archive.writestr("workspace/../outside.txt", "Hello")

    with pytest.raises(ValueError, match="Unsafe archive"):
        unpack(archive_path, restored)

    assert not restored.exists()
    assert not (tmp_path / "outside.txt").exists()
