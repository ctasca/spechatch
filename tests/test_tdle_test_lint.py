"""Tests for polyglot anti-fake-green static test linting (Spec 000114)."""

from __future__ import annotations

import json
from pathlib import Path

from spechatch.cli import run_cli
from spechatch.test_lint import lint_test_file


def _init_project(tmp_path: Path, *, lint_tests: bool = False, test_paths: list[str]) -> None:
    assert run_cli(["init", "--project", "demo"], cwd=tmp_path) == 0
    (tmp_path / "specs").mkdir(parents=True, exist_ok=True)
    (tmp_path / "specs" / "constitution.md").write_text("# Constitution\n", encoding="utf-8")
    if lint_tests:
        cfg_path = tmp_path / "spechatch.project.yml"
        cfg_text = cfg_path.read_text(encoding="utf-8")
        cfg_path.write_text(
            cfg_text + "\nverify:\n  lint_tests: true\n",
            encoding="utf-8",
        )
    spec_dir = tmp_path / "specs" / "000001-sample"
    spec_dir.mkdir(parents=True, exist_ok=True)
    paths_yaml = "\n".join(f"    - {p}" for p in test_paths)
    (spec_dir / "specification.md").write_text(
        "---\n"
        "id: '000001'\n"
        "kind: spec\n"
        "title: Sample\n"
        "status: in_progress\n"
        "tests:\n"
        "  required: true\n"
        "  paths:\n"
        f"{paths_yaml}\n"
        "---\n\n# 000001 — Sample\n",
        encoding="utf-8",
    )
    (spec_dir / "plan.md").write_text("# Plan\n", encoding="utf-8")
    (spec_dir / "tasks.md").write_text("# Tasks\n", encoding="utf-8")
    assert run_cli(["roadmap", "sync", "--local"], cwd=tmp_path) == 0


def test_python_fake_green_detection_and_valid_patterns(tmp_path: Path) -> None:
    bad_py = tmp_path / "test_bad.py"
    bad_py.write_text(
        "import pytest\n\n"
        "def test_empty():\n"
        "    pass\n\n"
        "def test_trivial():\n"
        "    assert True\n\n"
        "@pytest.mark.skip(reason='later')\n"
        "def test_skipped():\n"
        "    assert 1 + 1 == 2\n\n"
        "def test_unguarded_skip():\n"
        "    pytest.skip('nope')\n"
        "    assert 1 + 1 == 2\n\n"
        "def test_no_assert():\n"
        "    x = 1 + 2\n"
        "    return x\n",
        encoding="utf-8",
    )
    findings = lint_test_file(bad_py, "test_bad.py", spec_id="000001")
    codes = {f.code for f in findings}
    assert codes == {
        "fake_green_empty_test",
        "fake_green_trivial_assert",
        "fake_green_unconditional_skip",
        "fake_green_no_assertions",
    }

    good_py = tmp_path / "test_good.py"
    good_py.write_text(
        "import pytest\n\n"
        "def _assert_valid(v):\n"
        "    assert v > 0\n\n"
        "def test_real_assert():\n"
        "    assert 2 + 2 == 4\n\n"
        "def test_raises():\n"
        "    with pytest.raises(ValueError):\n"
        "        int('bad')\n\n"
        "@pytest.mark.skipif(True, reason='platform')\n"
        "def test_conditional_skip():\n"
        "    assert 'a' in 'abc'\n\n"
        "def test_helper_call():\n"
        "    _assert_valid(5)\n\n"
        "def test_opt_out():  # spechatch: allow-no-assert\n"
        "    x = 1 + 1\n",
        encoding="utf-8",
    )
    assert lint_test_file(good_py, "test_good.py", spec_id="000001") == []


def test_python_syntax_error_emits_finding(tmp_path: Path) -> None:
    broken = tmp_path / "test_broken.py"
    broken.write_text("def test_oops(:\n    pass\n", encoding="utf-8")
    findings = lint_test_file(broken, "test_broken.py")
    assert len(findings) == 1
    assert findings[0].code == "fake_green_syntax_error"


def test_js_ts_go_rust_php_polyglot_linting(tmp_path: Path) -> None:
    # JS / TS
    bad_ts = tmp_path / "app.test.ts"
    bad_ts.write_text(
        "test('empty', () => {});\n"
        "it.skip('skipped', () => { expect(1).toBe(2); });\n"
        "test('trivial', () => { expect(true).toBe(true); });\n"
        "it('no assert', () => { const x = 1; });\n",
        encoding="utf-8",
    )
    ts_codes = {f.code for f in lint_test_file(bad_ts, "app.test.ts")}
    assert ts_codes == {
        "fake_green_empty_test",
        "fake_green_unconditional_skip",
        "fake_green_trivial_assert",
        "fake_green_no_assertions",
    }

    good_ts = tmp_path / "good.spec.ts"
    good_ts.write_text(
        "test('ok', () => { expect(2 + 2).toEqual(4); });\n"
        "it('smoke', () => { // spechatch: allow-no-assert\n"
        "  doWork();\n"
        "});\n",
        encoding="utf-8",
    )
    assert lint_test_file(good_ts, "good.spec.ts") == []

    # Go
    bad_go = tmp_path / "calc_test.go"
    bad_go.write_text(
        "package calc\n"
        "func TestEmpty(t *testing.T) {}\n"
        "func TestSkip(t *testing.T) {\n"
        '    t.Skip("todo")\n'
        '    t.Errorf("bad")\n'
        "}\n"
        "func TestTrivial(t *testing.T) {\n"
        "    assert.True(t, true)\n"
        "}\n"
        "func TestNoAssert(t *testing.T) {\n"
        "    _ = 1 + 1\n"
        "}\n",
        encoding="utf-8",
    )
    go_codes = {f.code for f in lint_test_file(bad_go, "calc_test.go")}
    assert go_codes == {
        "fake_green_empty_test",
        "fake_green_unconditional_skip",
        "fake_green_trivial_assert",
        "fake_green_no_assertions",
    }

    good_go = tmp_path / "good_test.go"
    good_go.write_text(
        "package calc\n"
        "func TestReal(t *testing.T) {\n"
        '    if 1+1 != 2 { t.Fatalf("math broken") }\n'
        "}\n",
        encoding="utf-8",
    )
    assert lint_test_file(good_go, "good_test.go") == []

    # Rust
    bad_rs = tmp_path / "lib.rs"
    bad_rs.write_text(
        "#[test]\nfn empty_test() {}\n"
        "#[test]\n#[ignore]\nfn ignored_test() { assert_eq!(2, 2); }\n"
        "#[test]\nfn trivial_test() { assert!(true); }\n"
        "#[test]\nfn no_assert_test() { let _x = 42; }\n",
        encoding="utf-8",
    )
    rs_codes = {f.code for f in lint_test_file(bad_rs, "lib.rs")}
    assert rs_codes == {
        "fake_green_empty_test",
        "fake_green_unconditional_skip",
        "fake_green_trivial_assert",
        "fake_green_no_assertions",
    }

    good_rs = tmp_path / "good.rs"
    good_rs.write_text(
        "#[test]\nfn works() { assert_eq!(2 + 2, 4); }\n"
        '#[test]\n#[should_panic]\nfn panics() { panic!("boom"); }\n',
        encoding="utf-8",
    )
    assert lint_test_file(good_rs, "good.rs") == []

    # PHP
    bad_php = tmp_path / "SampleTest.php"
    bad_php.write_text(
        "<?php\n"
        "class SampleTest {\n"
        "  public function testEmpty(): void {}\n"
        "  public function testSkipped(): void { $this->markTestSkipped('no'); $this->assertSame(1, 2); }\n"
        "  public function testTrivial(): void { $this->assertTrue(true); }\n"
        "  public function testNoAssert(): void { $x = 1; }\n"
        "}\n",
        encoding="utf-8",
    )
    php_codes = {f.code for f in lint_test_file(bad_php, "SampleTest.php")}
    assert php_codes == {
        "fake_green_empty_test",
        "fake_green_unconditional_skip",
        "fake_green_trivial_assert",
        "fake_green_no_assertions",
    }

    good_php = tmp_path / "GoodTest.php"
    good_php.write_text(
        "<?php\n"
        "class GoodTest {\n"
        "  public function testOk(): void { $this->assertSame(4, 2 + 2); }\n"
        "}\n",
        encoding="utf-8",
    )
    assert lint_test_file(good_php, "GoodTest.php") == []

    # Unsupported extension skipped cleanly
    rb_file = tmp_path / "sample_spec.rb"
    rb_file.write_text("it 'does stuff' do end\n", encoding="utf-8")
    assert lint_test_file(rb_file, "sample_spec.rb") == []


def test_verify_cli_lint_tests_opt_in_and_flag(tmp_path: Path, capsys) -> None:  # type: ignore[no-untyped-def]
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_fake.py").write_text("def test_blank():\n    pass\n", encoding="utf-8")
    _init_project(tmp_path, lint_tests=False, test_paths=["tests"])
    capsys.readouterr()

    # Default off -> passes without fake_green findings
    assert run_cli(["verify", "--json"], cwd=tmp_path) == 0
    out_off = json.loads(capsys.readouterr().out)
    assert out_off["passed"] is True
    assert out_off["findings"] == []

    # Explicit --lint-tests -> fails with fake_green_empty_test
    assert run_cli(["verify", "--lint-tests", "--json"], cwd=tmp_path) == 1
    out_on = json.loads(capsys.readouterr().out)
    assert out_on["passed"] is False
    assert any(f["code"] == "fake_green_empty_test" for f in out_on["findings"])

    # Enabled via spechatch.project.yml verify.lint_tests: true
    cfg_path = tmp_path / "spechatch.project.yml"
    cfg_path.write_text(
        cfg_path.read_text(encoding="utf-8") + "\nverify:\n  lint_tests: true\n",
        encoding="utf-8",
    )
    assert run_cli(["verify", "--json"], cwd=tmp_path) == 1
    out_cfg = json.loads(capsys.readouterr().out)
    assert any(f["code"] == "fake_green_empty_test" for f in out_cfg["findings"])


def test_team_safe_diff_scoped_test_lint_and_opt_out_hints(tmp_path: Path) -> None:
    from spechatch.config import load_project_config
    from spechatch.verify import verify_repository

    tests_dir = tmp_path / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_legacy.py").write_text(
        "import pytest\n\n"
        "@pytest.mark.skip(reason='JIRA-123: legacy flake')\n"
        "def test_old_flake():\n"
        "    assert 1 + 1 == 2\n",
        encoding="utf-8",
    )
    (tests_dir / "test_new.py").write_text(
        "def test_clean_feature():\n    assert 2 + 2 == 4\n",
        encoding="utf-8",
    )
    _init_project(
        tmp_path,
        lint_tests=True,
        test_paths=["tests/test_legacy.py", "tests/test_new.py"],
    )
    cfg = load_project_config(tmp_path / "spechatch.project.yml")

    # Teammate PR touching only tests/test_new.py is NOT blocked by untouched test_legacy.py
    pr_report = verify_repository(
        cfg,
        tmp_path,
        changed_files=["tests/test_new.py"],
    )
    assert pr_report.passed is True
    assert pr_report.findings == []

    # Touching test_legacy.py OR running a full repo audit DOES flag it with opt-out hint
    legacy_pr_report = verify_repository(
        cfg,
        tmp_path,
        changed_files=["tests/test_legacy.py"],
    )
    assert legacy_pr_report.passed is False
    skip_findings = [
        f for f in legacy_pr_report.findings if f.code == "fake_green_unconditional_skip"
    ]
    assert len(skip_findings) == 1
    assert "spechatch: allow-fake-green" in skip_findings[0].message

    full_report = verify_repository(cfg, tmp_path)
    assert full_report.passed is False
    assert any(f.code == "fake_green_unconditional_skip" for f in full_report.findings)
