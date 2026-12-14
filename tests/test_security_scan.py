"""Tests for Layer 2 `spechatch security scan`, SARIF 2.1.0 export, and MCP tool."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from spechatch.cli import run_cli
from spechatch.mcp_server import SpechatchMCPToolset


def _write_scanner_config(tmp_path: Path, scanners_yaml: str) -> None:
    assert run_cli(["init", "--project", "scandemo"], cwd=tmp_path) == 0
    (tmp_path / ".gitignore").write_text(".env\n.spechatch/\n", encoding="utf-8")
    cfg = tmp_path / "spechatch.project.yml"
    cfg.write_text(cfg.read_text(encoding="utf-8") + "\n" + scanners_yaml, encoding="utf-8")


def _py_cmd(script_name: str) -> str:
    return f'"{sys.executable}" {script_name}'


def test_security_scan_parses_all_six_formats(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (tmp_path / "fake_ruff.py").write_text(
        'import json, sys; print(json.dumps([{"code": "S105", "message": "Hardcoded password", '
        '"filename": "app.py", "location": {"row": 12}}])); sys.exit(1)\n',
        encoding="utf-8",
    )
    (tmp_path / "fake_pip_audit.py").write_text(
        'import json, sys; print(json.dumps({"dependencies": [{"name": "urllib3", "version": "1.26.0", '
        '"vulns": [{"id": "CVE-2024-0001", "description": "Header leak", "fix_versions": ["2.2.0"]}]}]})); sys.exit(1)\n',
        encoding="utf-8",
    )
    (tmp_path / "fake_npm_audit.py").write_text(
        'import json, sys; print(json.dumps({"vulnerabilities": {"lodash": {"severity": "high", '
        '"range": "<4.17.21", "via": [{"title": "Prototype Pollution"}]}}})); sys.exit(1)\n',
        encoding="utf-8",
    )
    (tmp_path / "fake_bandit.py").write_text(
        'import json, sys; print(json.dumps({"results": [{"test_id": "B602", "issue_severity": "HIGH", '
        '"issue_text": "shell=True", "filename": "runner.py", "line_number": 42}]})); sys.exit(1)\n',
        encoding="utf-8",
    )
    (tmp_path / "fake_sarif.py").write_text(
        'import json, sys; print(json.dumps({"version": "2.1.0", "runs": [{"results": [{"ruleId": "SEC01", '
        '"level": "error", "message": {"text": "Unsafe eval"}, "locations": [{"physicalLocation": '
        '{"artifactLocation": {"uri": "eval.py"}, "region": {"startLine": 7}}}]}]}]})); sys.exit(1)\n',
        encoding="utf-8",
    )
    (tmp_path / "fake_exit.py").write_text(
        'import sys; print("Secret leak detected in config.py", file=sys.stderr); sys.exit(2)\n',
        encoding="utf-8",
    )

    _write_scanner_config(
        tmp_path,
        f"""security:
  fail_on: high
  scanners:
    ruff-sec:
      command: '{_py_cmd("fake_ruff.py")}'
      format: ruff-json
      severity: medium
    pip-sec:
      command: '{_py_cmd("fake_pip_audit.py")}'
      format: pip-audit-json
      severity: high
    npm-sec:
      command: '{_py_cmd("fake_npm_audit.py")}'
      format: npm-audit-json
      severity: high
    bandit-sec:
      command: '{_py_cmd("fake_bandit.py")}'
      format: bandit-json
      severity: high
    sarif-sec:
      command: '{_py_cmd("fake_sarif.py")}'
      format: sarif
      severity: high
    exit-sec:
      command: '{_py_cmd("fake_exit.py")}'
      format: exit-code
      severity: critical
""",
    )
    capsys.readouterr()

    rc = run_cli(["security", "scan", "--json"], cwd=tmp_path)
    payload = json.loads(capsys.readouterr().out)
    assert rc == 1
    assert payload["passed"] is False
    assert len(payload["scanners_run"]) == 6
    codes = {f["code"] for f in payload["findings"]}
    assert codes == {
        "ruff-sec:S105",
        "pip-sec:CVE-2024-0001",
        "npm-sec:lodash",
        "bandit-sec:B602",
        "sarif-sec:SEC01",
        "exit-sec:exit-2",
    }
    assert payload["summary_by_severity"]["critical"] == 1
    assert payload["summary_by_severity"]["high"] == 4
    assert payload["summary_by_severity"]["medium"] == 1


def test_security_scan_include_audit_and_sarif_file_output(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (tmp_path / "ok_scanner.py").write_text(
        "import sys; print('[]'); sys.exit(0)\n", encoding="utf-8"
    )
    _write_scanner_config(
        tmp_path,
        f"""security:
  fail_on: high
  scanners:
    ruff-sec:
      command: '{_py_cmd("ok_scanner.py")}'
      format: ruff-json
      severity: medium
""",
    )
    # Trigger a Layer 1 finding (AWS key)
    (tmp_path / "specs").mkdir(parents=True, exist_ok=True)
    (tmp_path / "specs" / "leak.md").write_text(
        "Key: " + "AKIA" + "IOSFODNN7EXAMPLE\n",
        encoding="utf-8",
    )
    capsys.readouterr()

    sarif_out = tmp_path / "reports" / "security.sarif"
    rc = run_cli(
        ["security", "scan", "--include-audit", "--sarif", "-o", str(sarif_out)],
        cwd=tmp_path,
    )
    out = capsys.readouterr().out
    assert rc == 1
    assert "Wrote SARIF report" in out
    sarif = json.loads(sarif_out.read_text(encoding="utf-8"))
    assert sarif["version"] == "2.1.0"
    assert sarif["runs"][0]["tool"]["driver"]["name"] == "spechatch"
    rule_ids = [r["ruleId"] for r in sarif["runs"][0]["results"]]
    assert "aws_access_key" in rule_ids


def test_security_scan_missing_binary_and_unknown_scanner_and_mcp(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _write_scanner_config(
        tmp_path,
        """security:
  fail_on: high
  scanners:
    ghost:
      command: "definitely-not-a-real-scanner-binary-xyz --check"
      format: exit-code
      severity: high
""",
    )
    capsys.readouterr()

    # Unknown scanner name fails cleanly
    rc_unknown = run_cli(["security", "scan", "--scanner", "nope"], cwd=tmp_path)
    assert rc_unknown == 1
    assert "Unknown security scanner" in capsys.readouterr().err

    # Missing binary fails by default
    rc_missing = run_cli(["security", "scan", "--json"], cwd=tmp_path)
    payload_missing = json.loads(capsys.readouterr().out)
    assert rc_missing == 1
    assert payload_missing["passed"] is False
    assert payload_missing["scanners_run"][0]["status"] == "missing"

    # --allow-missing succeeds
    rc_allow = run_cli(["security", "scan", "--allow-missing", "--json"], cwd=tmp_path)
    payload_allow = json.loads(capsys.readouterr().out)
    assert rc_allow == 0
    assert payload_allow["passed"] is True

    # MCP tool matches CLI behavior
    toolset = SpechatchMCPToolset(tmp_path)
    mcp_res = toolset.security_scan(allow_missing=True)
    assert mcp_res["passed"] is True
    assert mcp_res["scanners_run"][0]["status"] == "missing"


def test_security_scan_redacts_raw_secrets_across_cli_json_sarif_and_mcp(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    fake_shk = "shk_" + "LeakyScannerToken0123456789"
    fake_llm = "sk-ant-" + "LeakyAnthropicKey9876543210"
    fake_db_pw = "ScannerLeakedDbPass77"

    (tmp_path / "leaky_sarif.py").write_text(
        "import json, sys\n"
        f'tok = "{fake_shk}"\n'
        'print(json.dumps({"version": "2.1.0", "runs": [{"results": [{"ruleId": "TRUFFLE01", '
        '"level": "error", "message": {"text": f"Found secret {tok} in config.py"}, '
        '"locations": [{"physicalLocation": {"artifactLocation": {"uri": "config.py"}, '
        '"region": {"startLine": 3}}}]}]}]}))\n'
        "sys.exit(1)\n",
        encoding="utf-8",
    )
    (tmp_path / "leaky_exit.py").write_text(
        "import sys\n"
        f'print("Leaked {fake_llm} and postgres://ops:{fake_db_pw}@db.prod.example.com/app", file=sys.stderr)\n'
        "sys.exit(2)\n",
        encoding="utf-8",
    )

    _write_scanner_config(
        tmp_path,
        f"""security:
  fail_on: high
  scanners:
    leaky-sarif:
      command: '{_py_cmd("leaky_sarif.py")}'
      format: sarif
      severity: critical
    leaky-exit:
      command: '{_py_cmd("leaky_exit.py")}'
      format: exit-code
      severity: high
""",
    )
    capsys.readouterr()

    # 1. CLI text output
    assert run_cli(["security", "scan"], cwd=tmp_path) == 1
    text_out = capsys.readouterr().out
    for secret in (fake_shk, fake_llm, fake_db_pw):
        assert secret not in text_out
    assert "shk_****6789" in text_out
    assert "sk-a****3210" in text_out
    assert "postgres://ops:Scan****ss77@db.prod.example.com" in text_out

    # 2. CLI --json output
    assert run_cli(["security", "scan", "--json"], cwd=tmp_path) == 1
    json_raw = capsys.readouterr().out
    for secret in (fake_shk, fake_llm, fake_db_pw):
        assert secret not in json_raw
    assert "shk_****6789" in json_raw

    # 3. CLI --sarif output
    assert run_cli(["security", "scan", "--sarif"], cwd=tmp_path) == 1
    sarif_raw = capsys.readouterr().out
    for secret in (fake_shk, fake_llm, fake_db_pw):
        assert secret not in sarif_raw
    assert "shk_****6789" in sarif_raw

    # 4. MCP tool output
    toolset = SpechatchMCPToolset(tmp_path)
    mcp_res = toolset.security_scan()
    mcp_raw = json.dumps(mcp_res)
    for secret in (fake_shk, fake_llm, fake_db_pw):
        assert secret not in mcp_raw
    assert "shk_****6789" in mcp_raw
