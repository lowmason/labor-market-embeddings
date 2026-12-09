import builtins
import hashlib
import json
import shutil
from pathlib import Path

import polars as pl
import pytest
from .test_catalog import catalog_case
from .test_census import _CATEGORY_HEADER, _CROSSWALK_HEADER, _pin
from .test_evidence import published_fixture, save_decision
from .test_onet import release


@pytest.fixture
def bundle_inputs(tmp_path, catalog_case, release):
    producer, refs, catalog, *_ = catalog_case
    root, onet, _ = release
    for source in onet["sources"].values():
        shutil.copyfile(root / source["path"], refs / source["path"])
    crosswalk = onet["sources"]["onet_soc_crosswalk"]
    path = refs / crosswalk["path"]
    frame = pl.read_csv(path).with_columns(pl.lit("29-1221").alias("2018 SOC Code"))
    frame.write_csv(path)
    crosswalk["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    nodes = pl.read_parquet(producer / "soc_nodes.parquet")
    codes = nodes.filter(pl.col("level") == "detailed")["code"]
    categories = [f"{i:04},Group,,broad\n" for i in range(568)]
    categories.extend(["9830,Military,,none\n", "9920,Unemployed,,none\n"])
    edges = [f"{i % 568:04},Group,{code},Job,broad\n" for i, code in enumerate(codes)]
    census = {"sources": {
        "census_workbook": _pin(refs, "official.xlsx", b"workbook"),
        "census_categories": _pin(refs, "categories.csv", (_CATEGORY_HEADER + "".join(categories)).encode()),
        "census_soc_crosswalk": _pin(refs, "edges.csv", (_CROSSWALK_HEADER + "".join(edges)).encode(), target_taxonomy_edition="SOC 2018"),
    }}
    detached = producer / "evidence"
    detached.mkdir()
    evidence = published_fixture(detached)
    (detached / ".git").rename(producer / ".git")
    for source in evidence["sources"].values():
        if source["manifest"]:
            source["manifest"]["path"] = "evidence/outputs.json"
    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps(dict(catalog=catalog, census=census, onet=onet, evidence=evidence)))
    return cfg, producer, refs


def add_unfinished_judge_freeze(config_path, producer):
    config = json.loads(config_path.read_bytes())
    sources = config["evidence"]["sources"]
    source = sources["oews_naics3"]
    primary = dict(upstream_ids=[], upstream_partitions=[], lineage_complete=True,
                   known_overlap=[], authorities=[])
    common = dict(consumer=source["consumer"], assignment="approved",
                  consumer_commit="1" * 40, exposure="unexposed",
                  overlap={"checked": True, "cases": []}, split="a" * 64)
    development = dict(**common, source_id="independent", release="v2",
                       partition="dev", role="development", lineage_ids=[])
    development["receipt"] = save_decision(producer, "development.json", development)
    sources["independent"] = {
        **source, **primary, "release": "v2", "policy": "unassigned",
        "roles": ["development"], "partitions": {"development": "dev"},
        "admissions": {"development": development["receipt"]},
    }
    judge = dict(**common, source_id="oews_naics3", release=source["release"],
                 partition="blind", role="sealed_judge", signed_by="owner",
                 judge_sha256="a" * 64, independent_development=development,
                 freeze={key: "a" * 64 for key in (
                     "candidate", "reference", "support_rules", "practical_margins"
                 )})
    source.update(**primary, roles=["sealed_judge"], partitions={"sealed_judge": "blind"},
                  admissions={"sealed_judge": save_decision(producer, "judge.json", judge)})
    config_path.write_text(json.dumps(config))


def test_stage9_bundle_replays_with_protected_payloads_absent(bundle_inputs, tmp_path, monkeypatch):
    from labor_market_embeddings.occupation.run import build_stage9

    cfg, producer, refs = bundle_inputs
    from labor_market_embeddings.retrieval.admission import metadata_digest

    add_unfinished_judge_freeze(cfg, producer)
    forbidden = producer / "evidence/table.parquet"
    assert not forbidden.exists()
    def guard(original):
        def checked(path, *args, **kwargs):
            if isinstance(path, (str, Path)):
                assert Path(path).resolve() != forbidden.resolve(), "protected member opened"
            return original(path, *args, **kwargs)
        return checked
    monkeypatch.setattr(Path, "open", guard(Path.open))
    monkeypatch.setattr(builtins, "open", guard(builtins.open))
    first = build_stage9(cfg, producer, refs, tmp_path / "first")
    second = build_stage9(cfg, producer, refs, tmp_path / "second")
    first_manifest = json.loads((first / "outputs.json").read_bytes())
    second_manifest = json.loads((second / "outputs.json").read_bytes())
    roles = json.loads((first / "source_roles.json").read_bytes())
    report = json.loads((first / "report.json").read_bytes())
    assert report["detailed_soc_count"] == 867
    assert report["census_2018"] == {"codes": 570, "mapped_soc": 867, "special_codes": 2}
    assert first_manifest == second_manifest
    assert not any(row["role"] == "sealed_judge" and row["disposition"] == "eligible" for row in roles)
    assert report["schema_version"] == 1
    assert report["input_lock_digest"] == metadata_digest(json.loads(cfg.read_bytes()))
    assert report["config_sha256"] == hashlib.sha256(cfg.read_bytes()).hexdigest()
    assert set(first_manifest) == {f.name for f in first.iterdir()} - {"outputs.json"}
    assert set(first_manifest) == {
        "soc_catalog.parquet", "occupation_content.parquet", "onet_mappings.parquet",
        "onet_content.parquet", "onet_child_profiles.parquet", "onet_soc_profiles.parquet",
        "census_mappings.parquet", "source_roles.json", "report.json",
    }
    scope = ("consumer", "source_id", "release", "partition", "role", "disposition",
             "blockers", "known_overlap", "exposure_status", "admission_status", "sealed_read_gate")
    assert report["downstream_gates"] == [{k: row[k] for k in scope} for row in roles]
    judge = next(row for row in roles if row["source_id"] == "oews_naics3"
                 and row["role"] == "sealed_judge")
    assert judge["blockers"] == ["missing_signed_scoring_freeze"]
    assert judge["disposition"] == "blocked"
    assert judge["sealed_read_gate"] == "closed"
    assert report["mapping_counts"]["census"] == {
        "exact": 269, "ambiguous": 299, "special": 2, "unmatched": 0,
    }
    assert set(report["mapping_counts"]["onet"]) == {"mapped", "unresolved"}
    for name, entry in first_manifest.items():
        data = (first / name).read_bytes()
        assert entry == {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    with pytest.raises(FileExistsError):
        build_stage9(cfg, producer, refs, first)


def test_bad_reference_leaves_no_bundle(bundle_inputs, tmp_path):
    from labor_market_embeddings.occupation.run import build_stage9

    cfg, producer, refs = bundle_inputs
    (refs / "categories.csv").write_bytes(b"changed")
    out = tmp_path / "failed"
    with pytest.raises(ValueError):
        build_stage9(cfg, producer, refs, out)
    assert not out.exists()


@pytest.mark.parametrize("failure", ["manifest", "authority", "symlink"])
def test_refuses_invalid_bundle_inputs(bundle_inputs, tmp_path, failure):
    from labor_market_embeddings.occupation.run import build_stage9

    cfg, producer, refs = bundle_inputs
    out = tmp_path / "failed"
    if failure == "manifest":
        (producer / "evidence/outputs.json").write_text("{}")
    if failure == "authority":
        config = json.loads(cfg.read_bytes())
        config["evidence"]["authorities"]["protocol"]["sha256"] = "0" * 64
        cfg.write_text(json.dumps(config))
    if failure == "symlink":
        out.symlink_to(tmp_path / "missing")
    with pytest.raises(FileExistsError if failure == "symlink" else ValueError):
        build_stage9(cfg, producer, refs, out)
    assert not out.exists()
    assert out.is_symlink() == (failure == "symlink")

def test_concurrent_empty_destination_is_preserved(bundle_inputs, tmp_path, monkeypatch):
    from labor_market_embeddings.occupation import run

    cfg, producer, refs = bundle_inputs
    out = tmp_path / "claimed"
    write_json = run._json
    claimed = []
    def competing_writer(path, document):
        write_json(path, document)
        if path.name == "outputs.json":
            out.mkdir()
            claimed.append(out.stat().st_ino)
    monkeypatch.setattr(run, "_json", competing_writer)
    with pytest.raises(FileExistsError):
        run.build_stage9(cfg, producer, refs, out)
    assert claimed == [out.stat().st_ino]
    assert list(out.iterdir()) == []
