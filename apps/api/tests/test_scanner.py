from pathlib import Path

from sentinel_api.scanner import scan_project


def test_scan_is_read_only_and_skips_dependency_folders(tmp_path: Path):
    (tmp_path / "src").mkdir()
    (tmp_path / "node_modules" / "pkg").mkdir(parents=True)
    (tmp_path / "src" / "main.tsx").write_text("export const value = 1", encoding="utf-8")
    (tmp_path / "package.json").write_text(
        '{"dependencies":{"react":"18.0.0"}}', encoding="utf-8"
    )
    (tmp_path / "node_modules" / "pkg" / "ignored.js").write_text("ignored", encoding="utf-8")

    before = (tmp_path / "src" / "main.tsx").read_text(encoding="utf-8")
    report = scan_project(str(tmp_path))

    assert report["read_only"] is True
    assert report["file_count"] == 2
    assert "React" in report["technologies"]
    assert "src/main.tsx" in report["files"]
    assert not any("node_modules" in item for item in report["files"])
    assert (tmp_path / "src" / "main.tsx").read_text(encoding="utf-8") == before


def test_scan_rejects_non_directory(tmp_path: Path):
    file_path = tmp_path / "file.txt"
    file_path.write_text("x", encoding="utf-8")
    try:
        scan_project(str(file_path))
    except ValueError as exc:
        assert "dossier" in str(exc)
    else:
        raise AssertionError("Expected ValueError")
