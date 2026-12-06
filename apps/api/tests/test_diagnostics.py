from pathlib import Path
from sentinel_api.diagnostics.engine import diagnose_project

def test_diagnostics_detects_json_error_debugger_and_wildcard_dependency(tmp_path: Path):
    (tmp_path / "src").mkdir()
    (tmp_path / "package.json").write_text('{"dependencies":{"demo":"*"}}', encoding="utf-8")
    (tmp_path / "tsconfig.json").write_text('{ invalid', encoding="utf-8")
    (tmp_path / "src" / "app.js").write_text('function run() {\n debugger;\n // TODO finish\n}', encoding="utf-8")
    report = diagnose_project(str(tmp_path))
    codes = {item["code"] for item in report["findings"]}
    assert {"CFG-001", "DEP-001", "CODE-001", "CODE-002"}.issubset(codes)
    assert report["read_only"] is True
    assert report["network_checks_performed"] is False
    assert (tmp_path / "package.json").read_text(encoding="utf-8") == '{"dependencies":{"demo":"*"}}'

def test_diagnostics_skips_node_modules(tmp_path: Path):
    (tmp_path / "node_modules" / "pkg").mkdir(parents=True)
    (tmp_path / "node_modules" / "pkg" / "bad.json").write_text('{bad', encoding="utf-8")
    report = diagnose_project(str(tmp_path))
    assert report["findings_count"] == 0
