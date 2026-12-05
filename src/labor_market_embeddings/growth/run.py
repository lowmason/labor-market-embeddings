"""Publish immutable, hash-linked stages of the retrospective national study."""

import json
from dataclasses import asdict
from hashlib import file_digest, sha256
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

import polars as pl

from . import forecast as forecast_model
from .forecast import ForecastResult, predict_primary, predict_recent
from .naics import NaicsData, build_stable_bridge, read_naics
from .panel import Panel, StudyPanels, build_panels
from .score import CONTRASTS, score_study
from .sources import verify_inputs
from .splits import assign_group_folds, enumerate_splits, prefit_resolution
from .text import TextProvider


def _digest(path):
    with path.open("rb") as source:
        return file_digest(source, "sha256").hexdigest()


def _publish(out, name, tables, metadata, started):
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as temporary:
        stage = Path(temporary) / "stage"
        stage.mkdir()
        inventory = {}
        for key, table in tables.items():
            path = stage / f"{key}.parquet"
            table.write_parquet(path)
            inventory[key] = {
                "path": path.name,
                "sha256": _digest(path),
                "rows": table.height,
                "bytes": path.stat().st_size,
            }
        receipt = stage / f"{name}.json"
        receipt.write_text(
            json.dumps(
                dict(
                    **metadata,
                    stage=name,
                    tables=inventory,
                    elapsed_seconds=monotonic() - started,
                ),
                sort_keys=True,
                allow_nan=False,
            )
        )
        if out.exists() and any(out.iterdir()):
            raise FileExistsError(
                f"Study stage already contains files: {out}. Use a new directory."
            )
        stage.rename(out)
    return out / receipt.name


def _load(path, stage, expected_hash=None):
    content = path.read_bytes()
    digest = sha256(content).hexdigest()
    if expected_hash is not None and digest != expected_hash:
        raise ValueError(f"{stage} hash mismatch: {path}")
    metadata = json.loads(content)
    if metadata["stage"] != stage:
        raise ValueError(f"Expected {stage} receipt at {path}")
    tables = {}
    for key, record in metadata["tables"].items():
        filename = record["path"]
        if filename != f"{key}.parquet" or Path(filename).name != filename:
            raise ValueError(f"Invalid table path: {filename}")
        data = (path.parent / filename).read_bytes()
        if sha256(data).hexdigest() != record["sha256"]:
            raise ValueError(f"Table hash mismatch: {filename}")
        tables[key] = pl.read_parquet(data)
    return metadata, tables, digest


def qualify(receipt: Path, out: Path) -> Path:
    started = monotonic()
    content = receipt.read_bytes()
    digest = sha256(content).hexdigest()
    inputs = verify_inputs(receipt)
    if _digest(receipt) != digest:
        raise ValueError("inputs hash changed during qualification")
    source = json.loads(content)
    naics = read_naics(inputs)
    bridge = build_stable_bridge(naics)
    panels = build_panels(inputs, naics, bridge)
    stable = naics.nodes.filter(pl.col("vintage") == 2022).join(
        bridge.accepted.select(pl.col("canonical_code").alias("code")).unique(),
        on="code",
    )
    groups = assign_group_folds(stable)
    splits = enumerate_splits(panels.primary, groups)
    inventory = pl.DataFrame(
        [
            {
                "regime": s.regime,
                "origin_year": s.origin_year,
                "fold": s.heldout_fold,
                "train_count": s.train_keys.height,
                "forecast_count": s.forecast_keys.height,
                "excluded_groups": sorted(s.excluded_groups),
                "reason": s.reason,
                "inner_years": [
                    rotations[0].validation_year
                    for rotations in s.inner_candidates
                    if rotations
                ],
            }
            for s in splits
        ]
    )
    tables = {
        "stable_bridge": bridge.accepted,
        "exclusions": bridge.excluded,
        "coverage": panels.coverage,
        "observations": panels.observations,
        "reconciliation": panels.reconciliation,
        "groups": groups,
        "splits": inventory,
        "code_text": naics.code_text,
        "phrases": naics.phrases,
    }
    for name, panel in (("primary", panels.primary), ("recent", panels.recent)):
        tables[f"{name}_features"] = panel.features
        tables[f"{name}_targets"] = panel.targets
    prefit = prefit_resolution(panels.primary, splits)
    reason = "annual reconciliation failed" if panels.scoring_blocked else None
    if not prefit["qualified_origin_count"] and reason is None:
        reason = "no qualified primary origins"
    return _publish(
        out,
        "qualification",
        tables,
        {
            "classification": "retrospective common NAICS 2022",
            "inputs_sha256": digest,
            "catalog_sha256": source["catalog_sha256"],
            "sources": source["entries"],
            "prefit": prefit,
            "blocked_reason": reason,
        },
        started,
    )


def _panels(tables):
    return StudyPanels(
        Panel(tables["primary_features"], tables["primary_targets"]),
        Panel(tables["recent_features"], tables["recent_targets"]),
        tables["coverage"],
        tables["reconciliation"],
        tables["observations"],
    )


def _eligible(metadata):
    if metadata["blocked_reason"]:
        raise ValueError(f"Qualification blocked: {metadata['blocked_reason']}")


class _RecordedText:
    def __init__(self, provider):
        self.provider = provider
        self.records = {}

    def vectors(self, excluded_groups):
        vectors = self.provider.vectors(excluded_groups)
        self.records[tuple(sorted(excluded_groups))] = vectors.record | {
            "excluded_groups": sorted(excluded_groups)
        }
        return vectors


def freeze_forecasts(qualification: Path, out: Path, text: TextProvider) -> Path:
    started = monotonic()
    metadata, tables, digest = _load(qualification, "qualification")
    _eligible(metadata)
    if getattr(text, "qualification_sha256", digest) != digest:
        raise ValueError("Text provider qualification hash mismatch")
    panels = _panels(tables)
    tracker = _RecordedText(text)
    splits = enumerate_splits(panels.primary, tables["groups"])
    primary = predict_primary(panels.primary, splits, tracker)
    recent = predict_recent(panels.recent, primary.final_known, tracker)
    versions = {}
    for package in (
        "polars",
        "numpy",
        "scikit-learn",
        "scipy",
        "sentence-transformers",
        "transformers",
        "datasets",
        "accelerate",
        "torch",
    ):
        try:
            versions[package] = version(package)
        except PackageNotFoundError:
            continue
    output, selections = {}, {}
    for name, result in (("primary", primary), ("recent", recent)):
        for attr in ("predictions", "expected_keys", "failures"):
            output[f"{name}_{attr}"] = getattr(result, attr)
        selections[name] = [asdict(record) for record in result.selections]
    return _publish(
        out,
        "forecasts",
        output,
        {
            "qualification_sha256": digest,
            "selections": selections,
            "text_records": list(tracker.records.values()),
            "model_budget": {
                "penalty_grid": forecast_model.GRID,
                "pca_components": 16,
                "transfer_folds": 5,
                "minimum_earlier_years": 4,
            },
            "package_versions": versions,
            "frozen_inference": getattr(text, "frozen_inference", None),
        },
        started,
    )


def score_forecasts(qualification: Path, forecast_receipt: Path, out: Path) -> Path:
    started = monotonic()
    forecast, frozen, forecast_hash = _load(forecast_receipt, "forecasts")
    metadata, tables, digest = _load(
        qualification, "qualification", forecast["qualification_sha256"]
    )
    _eligible(metadata)

    def result(name):
        return ForecastResult(
            frozen[f"{name}_predictions"],
            frozen[f"{name}_expected_keys"],
            (),
            frozen[f"{name}_failures"],
        )

    scores = score_study(
        result("primary"),
        result("recent"),
        _panels(tables),
        frozenset(tables["stable_bridge"]["canonical_code"]),
    )
    output = {
        name: getattr(scores, name)
        for name in (
            "paired",
            "origin_losses",
            "summary",
            "sensitivity",
            "strata",
            "failures",
        )
    }
    contrasts = {
        f"{arm}_vs_{ref}": scores.summary.filter(
            (pl.col("arm") == arm) & (pl.col("reference") == ref)
        ).to_dicts()
        for arm, ref in CONTRASTS
    }
    return _publish(
        out,
        "results",
        output,
        {
            "qualification_sha256": digest,
            "forecasts_sha256": forecast_hash,
            "decision": scores.decision,
            "contrasts": contrasts,
        },
        started,
    )


def real_text(qualification, cache_dir, device):
    from .hf_text import MODEL, REVISION, WINDOW, make_hf_provider

    started = monotonic()

    metadata, tables, digest = _load(qualification, "qualification")
    _eligible(metadata)
    provider = make_hf_provider(
        NaicsData(
            pl.DataFrame(), pl.DataFrame(), tables["code_text"], tables["phrases"]
        ),
        cache_dir,
        device,
    )
    provider.qualification_sha256 = digest
    model = provider.backend.load_base(device)
    if (
        model[0].auto_model.config._commit_hash != REVISION
        or model.max_seq_length != WINDOW
        or model.get_sentence_embedding_dimension() != 384
    ):
        raise ValueError(
            "Pinned MiniLM revision, dimension or truncation window mismatch"
        )
    provider.control = provider._encode(model)
    if set(provider.control[0]["vector"].list.len()) != {384}:
        raise ValueError("Frozen inference must return 384 dimensions")
    provider.frozen_inference = {
        "model": MODEL,
        "revision": REVISION,
        "dimensions": 384,
        "token_limit": WINDOW,
        "documents": provider.control[0].height,
        "truncated": provider.control[1],
        "device": device,
        "seconds": monotonic() - started,
        "checkpoint_directory": str(cache_dir.resolve()),
    }
    return provider
