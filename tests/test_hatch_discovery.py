"""Tests for `spechatch hatch` deterministic brownfield surface discovery engine (000089)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from spechatch.cli import run_cli
from spechatch.hatch import discover_brownfield_surfaces


def test_hatch_python_ast_routes_cli_models_and_test_correlation(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    src = tmp_path / "src" / "shop"
    src.mkdir(parents=True)
    tests = tmp_path / "tests"
    tests.mkdir()

    (src / "billing.py").write_text(
        """from dataclasses import dataclass
from pydantic import BaseModel

class Invoice(BaseModel):
    id: str
    amount: int

@dataclass
class LineItem:
    sku: str

@router.post("/invoices")
def create_invoice():
    \"\"\"Create a new invoice.\"\"\"
    return {}

@app.route("/health", methods=["GET", "HEAD"])
def health():
    return "ok"

@cli.command("sync-invoices")
def sync_invoices():
    \"\"\"Sync invoices from ledger.\"\"\"
    pass

def build_parser(subparsers):
    subparsers.add_parser("reconcile", help="Reconcile billing ledger")
""",
        encoding="utf-8",
    )
    (tests / "test_billing.py").write_text("def test_invoice(): assert True\n", encoding="utf-8")
    (tests / "test_checkout_flow.py").write_text(
        "from shop.billing import Invoice\ndef test_flow(): assert Invoice\n",
        encoding="utf-8",
    )

    rc = run_cli(["hatch", "--json"], cwd=tmp_path)
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["languages"] == ["python"]
    assert len(payload["candidates"]) == 1
    cand = payload["candidates"][0]
    assert cand["slug"] == "billing"
    assert cand["language"] == "python"
    assert cand["source_files"] == ["src/shop/billing.py"]

    endpoints = {(e["method"], e["path"]) for e in cand["endpoints"]}
    assert ("POST", "/invoices") in endpoints
    assert ("GET", "/health") in endpoints
    assert ("HEAD", "/health") in endpoints

    cmd_names = {c["name"] for c in cand["commands"]}
    assert cmd_names == {"sync-invoices", "reconcile"}

    model_names = {(m["name"], m["kind"]) for m in cand["models"]}
    assert ("Invoice", "pydantic") in model_names
    assert ("LineItem", "dataclass") in model_names

    assert cand["linked_tests"] == ["tests/test_billing.py", "tests/test_checkout_flow.py"]


def test_hatch_polyglot_typescript_go_rust_and_php(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # TypeScript Express + Next.js route + test
    (tmp_path / "web" / "api" / "orders").mkdir(parents=True)
    (tmp_path / "web" / "api" / "orders" / "route.ts").write_text(
        "export interface OrderDTO { id: string }\n"
        "export async function GET() { return null }\n"
        "export async function POST() { return null }\n",
        encoding="utf-8",
    )
    (tmp_path / "web" / "api" / "orders" / "orders.test.ts").write_text(
        "test('orders', () => {})\n", encoding="utf-8"
    )

    # Go Gin + net/http + test
    (tmp_path / "cmd").mkdir()
    (tmp_path / "cmd" / "payments.go").write_text(
        "package cmd\n"
        "type Payment struct { ID string }\n"
        "func HandleRefund() {}\n"
        "func Register(r Router) {\n"
        '  r.POST("/refunds", HandleRefund)\n'
        '  http.HandleFunc("/status", HandleRefund)\n'
        "}\n",
        encoding="utf-8",
    )
    (tmp_path / "cmd" / "payments_test.go").write_text("package cmd\n", encoding="utf-8")

    # Rust Actix + Axum + test
    (tmp_path / "crates").mkdir()
    (tmp_path / "crates" / "ledger.rs").write_text(
        "pub struct LedgerEntry { pub id: u64 }\n"
        '#[get("/ledger")]\n'
        "pub async fn list_ledger() {}\n"
        'fn routes(app: Router) { app.route("/ledger/sync", post(list_ledger)); }\n',
        encoding="utf-8",
    )
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "ledger_test.rs").write_text("#[test] fn ok() {}\n", encoding="utf-8")

    # PHP Laravel + Symfony + Artisan + PHPUnit
    (tmp_path / "app" / "Http" / "Controllers").mkdir(parents=True)
    (tmp_path / "app" / "Http" / "Controllers" / "InvoiceController.php").write_text(
        "<?php\n"
        "class InvoiceController {\n"
        "  #[Route('/api/invoices', methods: ['GET', 'POST'])]\n"
        "  public function index() {}\n"
        "}\n"
        "Route::apiResource('/v2/invoices', InvoiceController::class);\n"
        "protected $signature = 'invoices:sync';\n"
        "#[AsCommand(name: 'app:invoices-export')]\n",
        encoding="utf-8",
    )
    (tmp_path / "tests" / "Feature").mkdir(parents=True)
    (tmp_path / "tests" / "Feature" / "InvoiceTest.php").write_text(
        "<?php class InvoiceTest {}\n", encoding="utf-8"
    )

    rc = run_cli(["hatch", "--json"], cwd=tmp_path)
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert set(payload["languages"]) == {"go", "php", "rust", "typescript"}
    by_lang = {c["language"]: c for c in payload["candidates"]}

    # TypeScript
    ts = by_lang["typescript"]
    assert ts["slug"] == "orders"
    assert {(e["method"], e["path"]) for e in ts["endpoints"]} == {
        ("GET", "/orders"),
        ("POST", "/orders"),
    }
    assert ts["linked_tests"] == ["web/api/orders/orders.test.ts"]

    # Go
    go = by_lang["go"]
    assert {(e["method"], e["path"]) for e in go["endpoints"]} == {
        ("POST", "/refunds"),
        ("ANY", "/status"),
    }
    assert go["linked_tests"] == ["cmd/payments_test.go"]

    # Rust
    rs = by_lang["rust"]
    assert {(e["method"], e["path"]) for e in rs["endpoints"]} == {
        ("GET", "/ledger"),
        ("POST", "/ledger/sync"),
    }
    assert rs["linked_tests"] == ["tests/ledger_test.rs"]

    # PHP
    php = by_lang["php"]
    assert {(e["method"], e["path"]) for e in php["endpoints"]} == {
        ("GET", "/api/invoices"),
        ("POST", "/api/invoices"),
        ("RESOURCE", "/v2/invoices"),
    }
    assert {c["name"] for c in php["commands"]} == {"invoices:sync", "app:invoices-export"}
    assert php["linked_tests"] == ["tests/Feature/InvoiceTest.php"]


def test_hatch_scoping_limit_lang_filter_and_text_preview(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    (tmp_path / "a" / "alpha.py").write_text("def run_alpha(): pass\n", encoding="utf-8")
    (tmp_path / "b" / "beta.py").write_text(
        "@router.get('/b1')\ndef b1(): pass\n@router.post('/b2')\ndef b2(): pass\n",
        encoding="utf-8",
    )
    (tmp_path / "b" / "gamma.php").write_text(
        "<?php Route::get('/g', fn() => 1);\n", encoding="utf-8"
    )

    # Path scope to directory `a`
    rc = run_cli(["hatch", "a", "--json"], cwd=tmp_path)
    assert rc == 0
    scoped = json.loads(capsys.readouterr().out)
    assert [c["slug"] for c in scoped["candidates"]] == ["alpha"]

    # --limit 1 returns highest-scored candidate (`beta` has 2 endpoints)
    rc_lim = run_cli(["hatch", "--limit", "1", "--json"], cwd=tmp_path)
    assert rc_lim == 0
    limited = json.loads(capsys.readouterr().out)
    assert [c["slug"] for c in limited["candidates"]] == ["beta"]

    # --lang-filter php returns only PHP
    rc_php = run_cli(["hatch", "--lang-filter", "php", "--dry-run"], cwd=tmp_path)
    assert rc_php == 0
    text_out = capsys.readouterr().out
    assert "[php] Gamma" in text_out
    assert "Preview only (--dry-run)" in text_out


def test_hatch_empty_vendor_skip_broken_syntax_and_invalid_path(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Vendor/skipped dirs should be ignored
    (tmp_path / "node_modules" / "pkg").mkdir(parents=True)
    (tmp_path / "node_modules" / "pkg" / "index.js").write_text(
        "app.get('/ignored', () => {})\n", encoding="utf-8"
    )
    (tmp_path / "vendor" / "lib").mkdir(parents=True)
    (tmp_path / "vendor" / "lib" / "routes.php").write_text(
        "<?php Route::get('/ignored', fn() => 1);\n", encoding="utf-8"
    )

    rc_empty = run_cli(["hatch", "--dry-run"], cwd=tmp_path)
    assert rc_empty == 0
    out_empty = capsys.readouterr().out
    assert "No candidate modules discovered" in out_empty

    # Broken Python syntax & binary file are skipped gracefully without crashing
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "broken.py").write_text("def nope(:\n", encoding="utf-8")
    (tmp_path / "src" / "binary.py").write_bytes(b"\x00\xff\xfe\x00")
    (tmp_path / "src" / "good.py").write_text("def ok(): return 1\n", encoding="utf-8")
    report = discover_brownfield_surfaces(tmp_path)
    assert [c.slug for c in report.candidates] == ["good"]

    # Nonexistent target path exits 1
    rc_missing = run_cli(["hatch", "does/not/exist"], cwd=tmp_path)
    assert rc_missing == 1
    assert "does not exist" in capsys.readouterr().err
