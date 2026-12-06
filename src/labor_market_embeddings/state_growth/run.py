"""Authenticated stage boundaries for the retrospective statewide backtest."""

import json
import math
import multiprocessing
import os
import platform
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from dataclasses import fields
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

import numpy as np
import polars as pl
from polars.testing import assert_frame_equal
from threadpoolctl import threadpool_info

from ..growth.run import _digest
from . import features as feature_model
from .features import read_frozen_vectors
from .forecast import InnerPacket, OuterPacket, SplitForecast, forecast_split
from .panel import KEYS, StudyPanel, build_panels
from .references import GRID
from .score import PRIMARY_WIDTHS, score_study
from .sources import load_inputs
from .splits import StudySplit, enumerate_splits


@contextmanager
def _publication(out):
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f"Output directory already contains files: {out}")
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as temporary:
        root = Path(temporary) / "stage"
        root.mkdir()
        yield root
        root.rename(out)


def _record(root, name, rows):
    path = root / name
    return {
        "path": name,
        "sha256": _digest(path),
        "rows": rows,
        "bytes": path.stat().st_size,
    }


def _write(root, inventory, name, frame):
    path = root / name
    path.parent.mkdir(exist_ok=True, parents=True)
    frame.write_parquet(path)
    inventory[name] = _record(root, name, frame.height)


def _receipt(root, stage, tables, start, **metadata):
    (root / f"{stage}.json").write_text(
        json.dumps(
            dict(
                stage=stage,
                tables=tables,
                elapsed_seconds=monotonic() - start,
                **metadata,
            ),
            sort_keys=True,
            allow_nan=False,
        )
    )


def _load(path, stage):
    content = path.read_bytes()
    receipt = json.loads(content)
    if receipt["stage"] != stage:
        raise ValueError(f"Expected {stage} receipt at {path}")
    for name, record in receipt["tables"].items():
        if (
            Path(name).is_absolute()
            or ".." in Path(name).parts
            or name != record["path"]
        ):
            raise ValueError(f"Invalid inventory path {name}")
    return receipt, sha256(content).hexdigest()


def _read(root, inventory, name):
    expected = inventory[name]["sha256"]
    data = (root / name).read_bytes()
    if sha256(data).hexdigest() != expected:
        raise ValueError(f"Hash mismatch: {name}")
    return pl.read_parquet(data)


def _check_inventory(root, inventory):
    for name, record in inventory.items():
        if _digest(root / name) != record["sha256"]:
            raise ValueError(f"Hash mismatch: {name}")


def _partitions(qualification):
    for split in qualification["splits"]:
        widths = (
            qualification["recipe"]["primary_widths"]
            if split["scope"] == "primary"
            else (0,)
        )
        for width in widths:
            yield split, width


def _check_forecast_inventory(root, inventory, qualification):
    expected = {
        f"{split['prefix']}/width-{width}/{field.name}.{suffix}"
        for split, width in _partitions(qualification)
        for field in fields(SplitForecast)
        for suffix in ["npz" if field.name == "model_arrays" else "parquet"]
    }
    if expected != set(inventory):
        raise ValueError("Forecast inventory differs from required split outputs")
    _check_inventory(root, inventory)


def _recipe():
    return {
        "primary_widths": list(PRIMARY_WIDTHS),
        "grid": list(GRID),
        "rank": 8,
        "sweeps": 30,
        "dtype": "float64",
        "objective_relative_tolerance": 1e-6,
        "objective_floor": 1e-12,
        "objective_increase_tolerance": 1e-12,
        "reference_rtol": 1e-10,
        "reference_atol": 1e-10,
        "minimum_inner_years": 4,
        "folds": 5,
        "minimum_complete_origins": 5,
        "practical_gain_pct": 2,
    }


def _environment():
    return {
        "platform": platform.platform(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "packages": {
            p: version(p) for p in ["numpy", "polars", "scipy", "scikit-learn"]
        },
        "device": "cpu",
        "threadpools": threadpool_info(),
        "numpy_build": np.show_config(mode="dicts")["Build Dependencies"],
        "polars_threads": pl.thread_pool_size(),
        "threads": {
            k: os.getenv(k)
            for k in [
                "POLARS_MAX_THREADS",
                "OMP_NUM_THREADS",
                "OPENBLAS_NUM_THREADS",
                "VECLIB_MAXIMUM_THREADS",
                "MKL_NUM_THREADS",
            ]
        },
    }


def qualify(
    catalog: Path, archives: Path, stage1: Path, state_reference: Path, out: Path
) -> Path:
    start = monotonic()
    with _publication(out) as root:
        inputs = load_inputs(catalog, archives, stage1, state_reference)
        inventory = {}
        _write(
            root,
            inventory,
            "leaf_codes.parquet",
            inputs.code_text.select("code").sort("code"),
        )
        splits = []
        for scope, panel in build_panels(inputs).items():
            for name in ["observations", "features", "targets", "coverage"]:
                _write(root, inventory, f"{scope}/{name}.parquet", getattr(panel, name))
            for s in enumerate_splits(panel, scope):
                prefix = f"{scope}/{s.origin_year}/fold-{s.fold}"
                info = {
                    "scope": scope,
                    "origin_year": s.origin_year,
                    "regime": s.regime,
                    "fold": s.fold,
                    "reason": s.reason,
                    "prefix": prefix,
                    "inner": [],
                }

                def save_keys(folder, name, keys, labeled=False, panel=panel):
                    _write(root, inventory, f"{folder}/{name}_keys.parquet", keys)
                    subsets = {}
                    if name != "score":
                        subsets["features"] = panel.features
                    if labeled:
                        subsets["labels"] = panel.targets
                    for kind, source in subsets.items():
                        subset = keys.join(
                            source, on=KEYS, validate="1:1", maintain_order="left"
                        )
                        if not subset.select(KEYS).equals(keys):
                            raise ValueError(f"Missing {kind} rows for {folder}/{name}")
                        _write(
                            root, inventory, f"{folder}/{name}_{kind}.parquet", subset
                        )

                save_keys(prefix, "fit", s.fit_keys, True)
                save_keys(prefix, "prediction", s.prediction_keys)
                save_keys(prefix, "score", s.score_keys)
                for i in s.inner:
                    folder = f"{prefix}/inner-{i.fold}"
                    info["inner"].append(
                        {
                            "fold": i.fold,
                            "validation_year": i.validation_year,
                            "prefix": folder,
                        }
                    )
                    save_keys(folder, "fit", i.fit_keys, True)
                    save_keys(folder, "validation", i.validation_keys, True)
                splits.append(info)
        _receipt(
            root,
            "qualification",
            inventory,
            start,
            splits=splits,
            sources=inputs.identities,
            release_dates={y: d.isoformat() for y, d in inputs.release_dates.items()},
            recipe=_recipe(),
            study="Retrospective on the common 2022 classification and archived extracts",
        )
    return out / "qualification.json"


def _work_item(args):
    qroot, tables, s, width, frozen, root, refroot, reftables = args

    def read(name):
        return _read(qroot, tables, name + ".parquet")

    prefix = s["prefix"]

    def rows(folder, name, labeled):
        base = f"{folder}/{name}"
        keys = read(base + "_keys")
        data = read(base + "_features")
        if not data.select(KEYS).equals(keys):
            raise ValueError(f"Qualification features do not match {base}")
        if labeled:
            labels = read(base + "_labels")
            if not labels.select(KEYS).equals(keys):
                raise ValueError(f"Qualification labels do not match {base}")
            data = data.hstack(labels.drop(KEYS))
        return data

    inner = tuple(
        InnerPacket(
            i["fold"],
            i["validation_year"],
            rows(i["prefix"], "fit", True),
            rows(i["prefix"], "validation", True),
        )
        for i in s["inner"]
    )
    packet = OuterPacket(
        s["scope"],
        s["regime"],
        s["origin_year"],
        s["fold"],
        rows(prefix, "fit", True),
        rows(prefix, "prediction", False),
        inner,
        s["reason"],
    )
    result = forecast_split(packet, frozen, width, include_joint=refroot is not None)
    partition = f"{prefix}/width-{width}"
    inventory = {}
    for field in fields(result):
        value = getattr(result, field.name)
        if field.name == "model_arrays":
            path = f"{partition}/model_arrays.npz"
            np.savez(root / path, **value)
            inventory[path] = _record(root, path, len(value))
            continue
        name = f"{partition}/{field.name}.parquet"
        if refroot is not None and field.name in ("predictions", "choices"):
            previous = _read(refroot, reftables, name)
            current = value.filter(pl.col("arm") != "joint")
            if field.name == "choices":
                current = current.drop("elapsed_seconds")
                previous = previous.drop("elapsed_seconds")
            order = ["arm"] if field.name == "choices" else ["arm", "state", "code"]
            assert_frame_equal(
                current.sort(order), previous.sort(order), rel_tol=1e-10, abs_tol=1e-10
            )
        _write(root, inventory, name, value)
    return partition, inventory


def freeze_forecasts(
    qualification: Path, frozen: Path, out: Path, *, references: Path | None = None
) -> Path:
    start = monotonic()
    stage = "forecasts" if references is not None else "references"
    with _publication(out) as root:
        q, qhash = _load(qualification, "qualification")
        vectors = read_frozen_vectors(frozen)
        leaves = _read(qualification.parent, q["tables"], "leaf_codes.parquet")
        if not vectors.select("code").sort("code").equals(leaves):
            raise ValueError(
                "Frozen codes differ from the authenticated Stage 1 leaf manifest"
            )
        binding = {
            "qualification_sha256": qhash,
            "frozen_sha256": feature_model._FROZEN_SHA256,
            "recipe": q["recipe"],
            "environment": _environment(),
        }
        refroot = reftables = None
        predecessor = {}
        if references is not None:
            ref, refhash = _load(references, "references")
            if any(ref[k] != v for k, v in binding.items()):
                raise ValueError(
                    "References do not match qualification, vectors, recipe or numerical environment"
                )
            refroot, reftables = references.parent, ref["tables"]
            _check_forecast_inventory(refroot, reftables, q)
            predecessor = {
                "references_sha256": refhash,
                "reference_elapsed_seconds": ref["elapsed_seconds"],
            }
        tasks = [
            (qualification.parent, q["tables"], s, w, vectors, root, refroot, reftables)
            for s, w in _partitions(q)
        ]
        workers = int(os.getenv("STATE_NAICS_GROWTH_WORKERS", "1"))
        if not 1 <= workers <= 6:
            raise ValueError("STATE_NAICS_GROWTH_WORKERS must be between 1 and 6")
        inventory = {}

        def collect(results):
            for n, (partition, records) in enumerate(results, 1):
                inventory.update(records)
                print(
                    f"{stage} {n}/{len(tasks)} {partition} ({monotonic() - start:.1f}s)",
                    file=sys.stderr,
                    flush=True,
                )

        if workers == 1:
            collect(map(_work_item, tasks))
        else:
            with ProcessPoolExecutor(
                max_workers=workers, mp_context=multiprocessing.get_context("spawn")
            ) as pool:
                collect(pool.map(_work_item, tasks))
        _receipt(
            root,
            stage,
            inventory,
            start,
            **binding,
            **predecessor,
            workers=workers,
            partitions=len(tasks),
            trial_rows=sum(
                r["rows"] for k, r in inventory.items() if k.endswith("/trials.parquet")
            ),
        )
    return out / f"{stage}.json"


def _validate_scoring_receipts(qualification, qualification_hash, forecasts):
    if forecasts.get("qualification_sha256") != qualification_hash:
        raise ValueError("Forecasts do not match qualification")
    recipe = _recipe()
    if qualification.get("recipe") != recipe or forecasts.get("recipe") != recipe:
        raise ValueError(
            "Qualification and forecast recipes must match the study recipe"
        )
    if forecasts.get("frozen_sha256") != feature_model._FROZEN_SHA256:
        raise ValueError("Unexpected frozen vector identity")
    predecessor = forecasts.get("references_sha256")
    if not isinstance(predecessor, str) or not re.fullmatch(
        "[0-9a-f]{64}", predecessor
    ):
        raise ValueError("Invalid reference receipt identity")
    for receipt, key in [
        (qualification, "elapsed_seconds"),
        (forecasts, "elapsed_seconds"),
        (forecasts, "reference_elapsed_seconds"),
    ]:
        duration = receipt.get(key)
        if (
            type(duration) not in (int, float)
            or not math.isfinite(duration)
            or duration < 0
        ):
            raise ValueError(f"Invalid {key} in {receipt['stage']} receipt")
    count = forecasts.get("trial_rows")
    if (
        type(count) is not int
        or count < 0
        or count
        != sum(
            r["rows"]
            for k, r in forecasts["tables"].items()
            if k.endswith("/trials.parquet")
        )
    ):
        raise ValueError("Invalid trial count in forecast receipt")


def score_forecasts(qualification: Path, forecasts: Path, out: Path) -> Path:
    start = monotonic()
    with _publication(out) as root:
        f, fhash = _load(forecasts, "forecasts")
        q, qhash = _load(qualification, "qualification")
        _validate_scoring_receipts(q, qhash, f)
        _check_forecast_inventory(forecasts.parent, f["tables"], q)

        def read(name):
            return _read(qualification.parent, q["tables"], name + ".parquet")

        panels = {}
        splits = []
        for s in q["splits"]:
            scope = s["scope"]
            if scope not in panels:
                panels[scope] = StudyPanel(
                    pl.DataFrame(),
                    read(scope + "/features"),
                    read(scope + "/targets"),
                    read(scope + "/coverage"),
                    (),
                    (),
                    {},
                )
            splits.append(
                StudySplit(
                    scope,
                    s["regime"],
                    s["origin_year"],
                    s["fold"],
                    pl.DataFrame(),
                    read(s["prefix"] + "/prediction_keys"),
                    read(s["prefix"] + "/score_keys"),
                    (),
                    s["reason"],
                )
            )

        def concatenate(name):
            return pl.concat(
                [
                    _read(forecasts.parent, f["tables"], p)
                    for p in f["tables"]
                    if p.endswith("/" + name + ".parquet")
                ]
            )

        scores = score_study(
            concatenate("predictions"),
            tuple(splits),
            panels,
            concatenate("support"),
            concatenate("failures"),
            _primary_widths=tuple(q["recipe"]["primary_widths"]),
        )
        inventory = {}
        for field in fields(scores):
            _write(
                root, inventory, field.name + ".parquet", getattr(scores, field.name)
            )
        _receipt(
            root,
            "results",
            inventory,
            start,
            qualification_sha256=qhash,
            forecasts_sha256=fhash,
            references_sha256=f["references_sha256"],
            recipe=f["recipe"],
            environment=_environment(),
            reference_elapsed_seconds=f["reference_elapsed_seconds"],
            forecast_elapsed_seconds=f["elapsed_seconds"],
            preprocessing_elapsed_seconds=q["elapsed_seconds"],
            trial_rows=f["trial_rows"],
        )
    return out / "results.json"
