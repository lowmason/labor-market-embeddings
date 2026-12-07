"""Only fictional text enters this operator integration fixture."""

import json
import os
import subprocess
import sys
from pathlib import Path

import polars as pl
import pytest

from labor_market_embeddings.synthetic_naics import scale_release as release


@pytest.fixture
def operator(tmp_path, monkeypatch):
    queries = ["amber lantern", "cobalt hammer", "silver sail", "violet bead"]
    roles = pl.DataFrame(
        {
            "role": ["validation", "test", "test", "test"],
            "entry_id": [1, 2, 3, 4],
            "code": ["000001"] * 4,
            "text": queries,
        }
    )
    csv = tmp_path / "index_roles.csv"
    roles.select("entry_id", "code", "role").write_csv(csv)
    roles.write_parquet(tmp_path / "naics_index_roles.parquet")
    pl.DataFrame(
        {key: ["incumbent"] for key in ("title", "description", "examples", "excluded")}
    ).write_parquet(tmp_path / "naics_descriptions.parquet")
    pl.DataFrame({"activity": ["baseline"]}).write_parquet(
        tmp_path / "naics_redirections.parquet"
    )
    pins = {
        name: release._hash((tmp_path / name).read_bytes())
        for name in release.INPUT_SHA256
    }
    monkeypatch.setattr(release, "INPUT_SHA256", pins)
    monkeypatch.setattr(release, "ROLE_SHA256", pins[csv.name])
    monkeypatch.setattr(release, "ROLE_COUNTS", {"validation": 1, "test": 3})
    rows = [
        (
            "private-one",
            "We make amber lantern parts with a cobalt hammer and silver sail.",
        ),
        ("private-two", "We repair the amber lantern and violet bead equipment."),
        ("safe", "We supply amber lanterns by rail."),
    ]

    def run(fault="", **kwargs):
        if not (upstream := os.environ.get("NAICS_EMBEDDER_REPO")):
            pytest.skip("requires pinned upstream")
        paths, bindings = [], {}
        for kind in ("held", "proposed"):
            active = rows.copy()
            if fault == "near" and kind == "proposed":
                active.append(("near-id", queries[0]))
            frame = pl.DataFrame(
                active, schema=["example_id", "description"], orient="row"
            )
            candidates, template = (
                tmp_path / f"{kind}.ndjson",
                tmp_path / f"{kind}.json",
            )
            candidates.write_bytes(release.candidate_bytes(frame))
            template.write_bytes(
                release._json(release.comparison_template(frame, "a" * 64))
            )
            paths.extend((candidates, template))
            bindings[kind + "_template_sha256"] = release._hash(template.read_bytes())
        if fault == "baseline":
            (tmp_path / "naics_redirections.parquet").write_bytes(b"changed")
        if fault == "stale":
            bindings["held_template_sha256"] = "1" * 64
        if fault == "tampered":
            paths[2].write_bytes(paths[2].read_bytes().replace(b"rail", b"road"))
        before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
        request = {
            "paths": list(map(str, [*paths, tmp_path, csv, upstream])),
            "kwargs": {**bindings, **kwargs},
            "pins": pins,
        }
        result = subprocess.run(
            [sys.executable, __file__],
            input=json.dumps(request),
            text=True,
            capture_output=True,
            check=True,
        )
        assert before == {p.name: p.read_bytes() for p in tmp_path.iterdir()}
        assert result.stderr == ""
        response = json.loads(result.stdout)
        if "hold" in response:
            raise ValueError(response["hold"])
        return response["wire"].encode(), response["evidence"]

    return run


def test_wave7_exact_query_counts_and_reselection(operator):
    wire, evidence = operator(
        protected_ids=["safe"], required_witness_groups=[["safe", "private-two"]]
    )
    assert json.loads(wire)["example_id"] == "safe"
    assert evidence["proposed"]["excluded_synthetic_rows"] == 2
    assert evidence["proposed"]["match_counts"] == {
        "validation": {"exact": 1, "near_duplicate": 0},
        "test": {"exact": 3, "near_duplicate": 0},
    }
    assert all(
        x not in json.dumps(evidence)
        for x in ["private-one", "private-two", "amber lantern"]
    )
    release.verify_wave7_survivor_selection(wire, evidence)
    with pytest.raises(ValueError):
        release.verify_wave7_survivor_selection(wire + b"reselected", evidence)


@pytest.mark.parametrize(
    "fault,protected,witness",
    [
        ("near", [], []),
        ("stale", [], []),
        ("tampered", [], []),
        ("baseline", [], []),
        ("", ["private-one"], []),
        ("", [], [["private-two"]]),
    ],
)
def test_wave7_hold_is_generic(operator, fault, protected, witness, capfd):
    with pytest.raises(ValueError, match="no outputs released") as caught:
        operator(fault, protected_ids=protected, required_witness_groups=witness)
    assert caught.value.__context__ is None
    out, err = capfd.readouterr()
    assert not out and not err


if __name__ == "__main__":
    request = json.load(sys.stdin)
    release.INPUT_SHA256 = request["pins"]
    release.ROLE_SHA256 = request["pins"]["index_roles.csv"]
    release.ROLE_COUNTS = {"validation": 1, "test": 3}
    try:
        wire, evidence = release.run_wave7_contributor_exclusion(
            *map(Path, request["paths"]), **request["kwargs"]
        )
    except ValueError as error:
        assert error.__context__ is None
        print(json.dumps({"hold": str(error)}))
    else:
        print(json.dumps({"wire": wire.decode(), "evidence": evidence}))
