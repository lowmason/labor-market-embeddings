"""Check the held Wave 10 evidence gates with synthetic fixtures."""

import hashlib
from types import SimpleNamespace

import polars as pl
import pytest


@pytest.fixture
def source():
    from labor_market_embeddings.synthetic_naics import scale_wave10_requalification

    return scale_wave10_requalification


def test_changed_plan15_pass_fails_before_inner_replay(tmp_path, monkeypatch, source):
    path = tmp_path / "scale-2022-wave9-requalification/scoped-pass/receipt.json"
    path.parent.mkdir(parents=True)
    pin = hashlib.sha256(b"approved").hexdigest()
    path.write_bytes(b"substituted")
    monkeypatch.setattr(source, "PINS", {str(path.relative_to(tmp_path)): pin})

    with pytest.raises(ValueError, match="Digest mismatch"):
        source.verify_wave10_stop(tmp_path)

    assert not (tmp_path / source.RUN_NAME).exists()


@pytest.mark.parametrize("omission", ["dispatch", "row"])
def test_missing_repair_attempt_is_rejected(source, omission):
    current = dict(zip(source.HELD_TRANCHES, (2500, 152, 26), strict=True))
    source._check_request_counts(current)
    terminal = source.HELD_TRANCHES[-1]
    if omission == "dispatch":
        current.pop(terminal)
    else:
        current[terminal] -= 1

    with pytest.raises(ValueError, match="request|attempt"):
        source._check_request_counts(current)


@pytest.mark.parametrize(
    ("field", "replacement"), [("decision", "pass"), ("sequence", 34)]
)
def test_terminal_decision_is_bound_to_the_final_screen(source, field, replacement):
    first_round = {
        "eligible": 2498,
        "attempted": 2500,
        "overall": {"exact": 2465, "reviewed": 2498},
        "by_format": {
            "short_phrase": {"exact": 783, "reviewed": 798},
            "compact_description": {"exact": 890, "reviewed": 900},
            "owner_style": {"exact": 492, "reviewed": 500},
            "close_code": {"exact": 300, "reviewed": 300},
        },
    }
    summary = {
        "wave": 10,
        "dispatch": source.HELD_TRANCHES[-1],
        "sequence": 35,
        "decision": "stop",
        "failed_rate_waves": [],
        "exhausted_semantic_codes": ["334418"],
        "recurring_pairs": [{"status": "resolved"}] * 16,
        "quota_deficits": [None] * 284,
        "first_round": first_round,
        "wave_rates": {"10": first_round},
    }
    signed_screen = {"sequence": 35}
    source._check_terminal(summary, signed_screen)

    with pytest.raises(ValueError, match="held qualification"):
        source._check_terminal({**summary, field: replacement}, signed_screen)


def test_replay_rejects_changed_selected_row(tmp_path, monkeypatch, source):
    ledger = SimpleNamespace(root=tmp_path / source.RUN, prepare_sha256="prepare")
    relative = f"assemblies/{source.ASSEMBLY}"
    archived = {
        "candidates.jsonl": b'{"example_id":"synthetic","description":"held"}\n'
    }
    receipt = {
        "schema_version": 1,
        "stage": "assemblies",
        "prepare_sha256": "prepare",
        "files": {name: source._hash(raw) for name, raw in archived.items()},
    }
    directory = ledger.root / relative
    directory.mkdir(parents=True)
    (directory / "receipt.json").write_bytes(source._json(receipt))
    for name, raw in archived.items():
        (directory / name).write_bytes(raw)
    monkeypatch.setattr(
        source,
        "PINS",
        {f"{source.ASSEMBLY_PATH}/receipt.json": source._hash(source._json(receipt))},
    )
    sink = source._ReceiptReplay(ledger)
    assert sink._publish_node(relative, {}, archived) == receipt

    with pytest.raises(ValueError, match="differs"):
        sink._publish_node(
            relative,
            {},
            {
                "candidates.jsonl": b'{"example_id":"synthetic","description":"different"}\n'
            },
        )
    assert (directory / "candidates.jsonl").read_bytes() == archived["candidates.jsonl"]


@pytest.mark.parametrize("change", ["missing", "changed_field"])
def test_predecessor_witness_must_survive_field_for_field(source, change):
    previous = pl.DataFrame({"example_id": ["held"], "judgment_sha256": ["old"]})
    corpus = pl.concat(
        [previous, pl.DataFrame({"example_id": ["added"], "judgment_sha256": ["new"]})]
    )
    assert source._predecessor_ids(corpus, previous) == ["held"]
    if change == "missing":
        corpus = corpus.tail(1)
    else:
        corpus = corpus.with_columns(pl.lit("new").alias("judgment_sha256"))

    with pytest.raises(ValueError, match="predecessor"):
        source._predecessor_ids(corpus, previous)


def test_all_accepted_recurring_pair_witnesses_must_survive(source):
    pairs = [
        {
            "codes": ["111111", "111112"],
            "status": "resolved",
            "affected_codes": ["111111"],
            "resolution_review_ids": {"111111": ["review-a", "review-b"]},
        }
    ]
    judgments = {
        "review-a": {"example_id": "a", "outcome": "exact", "independent_exact": True},
        "review-b": {"example_id": "b", "outcome": "exact", "independent_exact": True},
    }
    selected = {
        eid: {"code": "111111", "alternative_code": "111112", "format": "close_code"}
        for eid in ("a", "b")
    }
    assert source._boundary_groups(pairs, judgments, selected) == [["a", "b"]]
    selected.pop("b")

    with pytest.raises(ValueError, match="recurring-pair witness"):
        source._boundary_groups(pairs, judgments, selected)
