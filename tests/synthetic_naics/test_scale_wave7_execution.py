"""Exercise the authorized Wave 7 execution boundary with fictional requests."""

from types import SimpleNamespace

import pytest
from test_scale_wave7_dispatch import release_inputs  # noqa: F401

from labor_market_embeddings.synthetic_naics import scale_cli
from labor_market_embeddings.synthetic_naics import scale_wave7_dispatch as dispatch
from labor_market_embeddings.synthetic_naics.cli import _hash, _json

RUN_NAME = "scale-2022-wave7-execution"


def execute(run):
    scale_cli.main(["execute-wave7", "--run-dir", str(run)])


def test_execute_wave7_cli_is_registered(tmp_path):
    with pytest.raises(FileNotFoundError):
        execute(tmp_path / RUN_NAME)


@pytest.fixture
def execution(release_inputs, monkeypatch):  # noqa: F811
    from labor_market_embeddings.synthetic_naics import scale_wave7_execution as wave7

    source, design, codes = release_inputs
    root = source.root.parent.parent / RUN_NAME
    pass_path = source.root.parent / dispatch.RELEASE / "pass.json"
    passed = _hash(pass_path.read_bytes())
    receipt = source.requests(*dispatch.INITIAL, design)
    monkeypatch.setattr(wave7, "PASS_SHA256", passed)
    monkeypatch.setattr(wave7, "INITIAL_SHA256", _hash(_json(receipt)))
    monkeypatch.setattr(wave7, "_opening", lambda *a, **kw: SimpleNamespace(sequence=0))
    return root, source, design, codes, receipt


def test_initial_requests_copy_signed_bytes_and_preserve_manifest_order(execution):
    root, source, design, codes, receipt = execution
    execute(root)
    execute(root)
    ledger = scale_cli.open_ledger(root)
    assert ledger.requests(*dispatch.INITIAL, design) == receipt
    assert ledger.read_requests(*dispatch.INITIAL)[2]["manifest_order"] == codes
    assert ledger.read_requests(*dispatch.INITIAL)[3] == _hash(_json(receipt))
    assert {p.name: p.read_bytes() for p in (root / dispatch.KEY).iterdir()} == {
        p.name: p.read_bytes() for p in (source.root / dispatch.KEY).iterdir()
    }


@pytest.mark.parametrize("site", ["copy", "source"])
def test_reopening_rejects_changed_input_even_after_success(execution, site):
    root, source, _, codes, _ = execution
    execute(root)
    ledger = scale_cli.open_ledger(root)
    path = (
        (root if site == "copy" else source.root) / dispatch.KEY / f"{codes[0]}.jsonl"
    )
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ValueError, match="Digest"):
        ledger.read_requests(*dispatch.INITIAL)


def test_another_wave_and_unqualified_repairs_are_refused(execution):
    root, _, design, _, _ = execution
    execute(root)
    ledger = scale_cli.open_ledger(root)
    with pytest.raises(ValueError, match="bounded"):
        ledger.requests(8, 1, "initial", design)
    with pytest.raises(ValueError, match="pending"):
        ledger.requests(7, 2, "repair", design)
    assert set(ledger._names("requests")) == {dispatch.NAME}


def test_opening_reuses_selection_verified_by_signed_pass(execution, monkeypatch):
    root, _, _, _, _ = execution
    read_selection = dispatch.qualification._reviewed_selection
    calls = []

    def read_once(current):
        calls.append(current.root)
        return read_selection(current)

    monkeypatch.setattr(dispatch.qualification, "_reviewed_selection", read_once)
    execute(root)
    assert len(calls) == 1


@pytest.mark.parametrize("pin", ["PASS_SHA256", "INITIAL_SHA256"])
def test_source_signature_pin_is_required_before_publication(
    execution, monkeypatch, pin
):
    from labor_market_embeddings.synthetic_naics import scale_wave7_execution as wave7

    root, _, _, _, _ = execution
    monkeypatch.setattr(wave7, pin, "0" * 64)
    with pytest.raises(ValueError, match="authorized|Digest"):
        execute(root)
    assert not root.exists()


def test_initial_batch_ingest_binds_worker_and_signed_request(execution):
    import json

    from test_scale_ledger import response

    from labor_market_embeddings.synthetic_naics import scale_wave7_execution as wave7

    root, source, _, _, receipt = execution
    execute(root)
    with wave7.verified_execution(root) as current:
        batch = next(iter(receipt["batches"]))
        rows, key, digest = current.read_batch(batch)
        raw = response(rows).write_ndjson().encode()
        with pytest.raises(ValueError, match="actual generator identity"):
            current.ingest(batch, raw, "fixture model", {})
        accepted = current.ingest(
            batch, raw, "fixture model", {"worker_id": "worker a"}
        )
        assert accepted["parents"] == {key: digest}
        assert accepted["generation_config"] == {"worker_id": "worker a"}
        assert digest == wave7.INITIAL_SHA256
        assert not (source.root / "responses").exists()
        candidate = root / "responses" / batch / "receipt.json"
        assert json.loads(candidate.read_bytes()) == accepted
