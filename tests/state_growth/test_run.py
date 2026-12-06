import json
import sys
from dataclasses import replace
from datetime import date
from hashlib import sha256

import polars as pl
import pytest

from labor_market_embeddings.state_growth import cli, features, run

from .test_panel import inputs


def command(monkeypatch, stage, **paths):
    args = [
        arg
        for name, path in paths.items()
        for arg in ("--" + name.replace("_", "-"), str(path))
    ]
    monkeypatch.setattr(sys, "argv", ["state-naics-growth", stage, *args])
    cli.main()


@pytest.fixture
def qualification(tmp_path, monkeypatch):
    source = inputs()
    source = replace(
        source, code_text=source.code_text.with_columns(sector_code=pl.lit("31-33"))
    )
    years = range(2012, 2026)
    states = ["01", "02", "03"]

    def expand(rows):
        return (
            rows.filter(year=2022)
            .drop("year", "state")
            .join(pl.DataFrame({"year": years}), how="cross")
            .join(pl.DataFrame({"state": states}), how="cross")
        )

    detail = expand(source.detail).with_columns(
        disclosure_code=pl.when(
            (pl.col("year") == 2019)
            & (pl.col("state") == "01")
            & (pl.col("native_code") == "311111")
        )
        .then(pl.lit("N"))
        .otherwise(pl.lit(""))
    )
    source = replace(
        source,
        detail=detail,
        totals=expand(source.totals),
        bridge=source.bridge.drop("vintage").join(
            pl.DataFrame({"vintage": [2012, 2017, 2022]}), how="cross"
        ),
        states=pl.DataFrame({"state_fips": states, "division_code": states}),
        release_dates={y: date(y + 1, 8, 1) for y in years},
    )
    monkeypatch.setattr(run, "load_inputs", lambda *args: source)
    enumerate_all = run.enumerate_splits
    monkeypatch.setattr(
        run, "enumerate_splits", lambda panel, scope: enumerate_all(panel, scope)[:6]
    )
    monkeypatch.setattr(run, "PRIMARY_WIDTHS", (1,))
    frozen = tmp_path / "vectors.parquet"
    source.code_text.select("code").with_row_index().with_columns(
        vector=pl.Series([[float(i)] + [0.0] * 383 for i in range(6)])
    ).drop("index").write_parquet(frozen)
    monkeypatch.setattr(
        features, "_FROZEN_SHA256", sha256(frozen.read_bytes()).hexdigest()
    )
    command(
        monkeypatch,
        "qualify",
        catalog=tmp_path,
        archives=tmp_path,
        stage1=tmp_path,
        state_reference=tmp_path,
        out=tmp_path / "q",
    )
    return tmp_path / "q" / "qualification.json", frozen


@pytest.fixture
def pipeline(qualification, tmp_path, monkeypatch):
    q, f = qualification
    command(monkeypatch, "references", qualification=q, frozen=f, out=tmp_path / "r")
    command(
        monkeypatch,
        "forecast",
        qualification=q,
        frozen=f,
        references=tmp_path / "r" / "references.json",
        out=tmp_path / "f",
    )
    return q, tmp_path / "f" / "forecasts.json"


def test_offline_receipt_round_trip(pipeline, tmp_path, monkeypatch):
    q, f = pipeline

    def tables(receipt, name):
        return pl.concat(
            [
                pl.read_parquet(receipt.parent / r["path"])
                for r in json.loads(receipt.read_text())["tables"].values()
                if r["path"].endswith("/" + name + ".parquet")
            ]
        )

    pred = tables(f, "predictions").filter(
        scope="primary", regime="known_pair", state="01", code="311111"
    )
    assert "selected_reference" in pred["arm"]
    assert tables(f, "choices")["selected_family"].drop_nulls().len()
    trials = tables(f, "trials")
    joint = trials.filter(pl.col("arm") == "joint")
    assert joint.height > 0
    assert joint.select(
        (pl.col("objectives").list.len() == pl.col("sweeps") + 1).all()
    ).item()
    assert joint["stop_reason"].is_in(["converged", "budget_limit"]).all()
    assert (
        trials.filter(pl.col("arm") != "joint")
        .select(
            pl.all_horizontal(
                pl.col("objectives", "sweeps", "stop_reason").is_null()
            ).all()
        )
        .item()
    )
    for d in ["s1", "s2"]:
        command(monkeypatch, "score", qualification=q, forecasts=f, out=tmp_path / d)
    for p in (tmp_path / "s1").glob("*.parquet"):
        assert pl.read_parquet(p).equals(pl.read_parquet(tmp_path / "s2" / p.name))
    cov = pl.read_parquet(tmp_path / "s1" / "coverage.parquet").filter(
        scope="primary", regime="known_pair"
    )
    assert cov["supported_rows"].item() == cov["scoreable_rows"].item() + 1


def test_forecast_loader_never_opens_outer_targets(
    qualification, tmp_path, monkeypatch
):
    q, f = qualification
    real = run._read
    names = []

    def observe(root, inventory, name):
        names.append(name)
        return real(root, inventory, name)

    monkeypatch.setattr(run, "_read", observe)
    run.freeze_forecasts(q, f, tmp_path / "r")
    assert any("fit_labels" in n for n in names)
    allowed = {"leaf_codes.parquet"}
    for split in json.loads(q.read_text())["splits"]:
        for folder, roles in [
            (split["prefix"], ("fit", "prediction")),
            *((i["prefix"], ("fit", "validation")) for i in split["inner"]),
        ]:
            for role in roles:
                allowed.update(
                    f"{folder}/{role}_{kind}.parquet" for kind in ("features", "keys")
                )
                if role != "prediction":
                    allowed.add(f"{folder}/{role}_labels.parquet")
    assert set(names) == allowed
    for name in allowed:
        if name.endswith("_features.parquet"):
            rows = pl.read_parquet(q.parent / name).select(run.KEYS)
            keys = pl.read_parquet(q.parent / name.replace("_features", "_keys"))
            assert rows.equals(keys.sort(run.KEYS))


def test_tampered_forecast_has_no_results_receipt(pipeline, tmp_path, monkeypatch):
    q, f = pipeline
    before = (q.read_bytes(), f.read_bytes())
    next(f.parent.rglob("predictions.parquet")).write_bytes(b"tampered")
    with pytest.raises(SystemExit) as exc:
        command(monkeypatch, "score", qualification=q, forecasts=f, out=tmp_path / "s")
    assert exc.value.code != 0 and not (tmp_path / "s" / "results.json").exists()
    assert before == (q.read_bytes(), f.read_bytes())


def test_worker_spawn_preserves_choices(qualification, tmp_path, monkeypatch):
    q, f = qualification
    ref = run.freeze_forecasts(q, f, tmp_path / "r")
    monkeypatch.setenv("STATE_NAICS_GROWTH_WORKERS", "2")
    combined = run.freeze_forecasts(q, f, tmp_path / "combined", references=ref)
    receipt = json.loads(combined.read_text())
    assert receipt["workers"] == 2 and receipt["partitions"] == 12


def test_frozen_codes_must_match_full_codebook(qualification, tmp_path, monkeypatch):
    q, f = qualification
    pl.read_parquet(f).slice(1).write_parquet(f)
    monkeypatch.setattr(features, "_FROZEN_SHA256", sha256(f.read_bytes()).hexdigest())
    with pytest.raises(ValueError, match="leaf manifest"):
        run.freeze_forecasts(q, f, tmp_path / "references")
    assert not (tmp_path / "references").exists()


def test_incomplete_forecast_inventory_rejected_before_outcomes(
    pipeline, tmp_path, monkeypatch
):
    q, f = pipeline
    receipt = json.loads(f.read_text())
    del receipt["tables"][
        next(k for k in receipt["tables"] if k.endswith("/model_arrays.npz"))
    ]
    f.write_text(json.dumps(receipt))

    def no_outcomes(*args):
        pytest.fail("Opened a table before verifying the complete forecast inventory")

    monkeypatch.setattr(run, "_read", no_outcomes)
    with pytest.raises(ValueError, match="inventory"):
        run.score_forecasts(q, f, tmp_path / "s")


def test_invalid_forecast_metadata_precedes_all_outcome_reads(
    pipeline, tmp_path, monkeypatch
):
    q, f = pipeline
    original = json.loads(f.read_text())

    def deny_read(*args):
        pytest.fail("Incomplete forecast receipt reached table loader")

    monkeypatch.setattr(run, "_read", deny_read)
    for field, value in [
        ("references_sha256", None),
        ("references_sha256", "x" * 64),
        ("recipe", {}),
        ("frozen_sha256", "1" * 64),
        ("elapsed_seconds", -2),
        ("reference_elapsed_seconds", "err"),
        ("trial_rows", False),
    ]:
        receipt = original.copy()
        if value is None:
            del receipt[field]
        else:
            receipt[field] = value
        f.write_text(json.dumps(receipt))
        with pytest.raises(ValueError):
            run.score_forecasts(q, f, tmp_path / "bad")
        assert not (tmp_path / "bad").exists()
