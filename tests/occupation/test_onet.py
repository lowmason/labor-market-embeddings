import hashlib
from zipfile import ZipFile

import polars as pl
import pytest

from labor_market_embeddings.occupation.onet import aggregate_profiles, load_onet

TARGET = "11-1011"
UNCOVERED = "11-1021"
PROFILE_HEADER = (
    "O*NET-SOC Code\tElement ID\tElement Name\tScale ID\tData Value\tN\tStandard Error\t"
    "Lower CI Bound\tUpper CI Bound\tRecommend Suppress\tNot Relevant\tDate\tDomain Source\n"
)


@pytest.fixture
def release(tmp_path):
    tables = {
        "Occupation Data": "O*NET-SOC Code\tTitle\tDescription\n11-1011.00\tChief\tLeads.\n"
        "13-1011.01\tNon-prefix child\tWorks.\n13-1011.02\tMissing\tWorks too.\n",
        "Alternate Titles": "O*NET-SOC Code\tAlternate Title\tShort Title\tSource(s)\n"
        "13-1011.01\tCafé lead\tLead\t01,03\n13-1011.03\tOnly content\tTitle\t03\n",
        "Task Statements": "O*NET-SOC Code\tTask ID\tTask\tTask Type\tIncumbents Responding\t"
        "Date\tDomain Source\n13-1011.01\t007\tSet hiring goals.\tCore\t13\t11/2020\tIncumbent\n",
        "Tasks to DWAs": "O*NET-SOC Code\tTask ID\tDWA ID\tDate\tDomain Source\n"
        "13-1011.01\t007\t4.A.1.a.1.I01.D01\t11/2020\tAnalyst\n",
        "DWA Reference": "Element ID\tIWA ID\tDWA ID\tDWA Title\n"
        "4.A.1.a.1\t4.A.1.a.1.I01\t4.A.1.a.1.I01.D01\tSet deadlines.\n",
    }
    for table in ("Skills", "Knowledge", "Abilities", "Work Activities"):
        tables[table] = PROFILE_HEADER + (
            "13-1011.01\t1.A.1\tElement\tIM\t2.00\t43\t0.10\t1.8\t2.2\tN\tn/a\t11/2020\tAnalyst\n"
            "13-1011.01\t1.A.1\tElement\tLV\t\t\t\t\t\tY\tY\t11/2020\tIncumbent\n"
            "13-1011.04\t1.A.1\tElement\tLV\t2.00\t\t\t\t\tN\tn/a\t11/2020\tAnalyst\n"
        )
    archive = tmp_path / "database.zip"
    with ZipFile(archive, "w") as db:
        for name, data in tables.items():
            db.writestr(f"db_25_1_text/{name}.txt", data)
    crosswalk = tmp_path / "crosswalk.csv"
    crosswalk.write_text(
        "O*NET-SOC 2019 Code,O*NET-SOC 2019 Title,2018 SOC Code,2018 SOC Title\n"
        "11-1011.00,Chief,11-1011,Chief\n13-1011.01,Non-prefix child,11-1011,Chief\n"
        "11-1021.00,Only crosswalk,11-1021,Other\n",
        encoding="utf-8",
    )
    config = {
        "sources": {
            "onet_archive": {
                "path": archive.name,
                "sha256": digest(archive),
                "release": "25.1",
                "taxonomy_edition": "O*NET-SOC 2019",
            },
            "onet_soc_crosswalk": {
                "path": crosswalk.name,
                "sha256": digest(crosswalk),
                "release": "2019 to 2018",
                "taxonomy_edition": "O*NET-SOC 2019",
                "target_taxonomy_edition": "SOC 2018",
            },
        }
    }
    nodes = pl.DataFrame(
        {
            "soc_code": [TARGET, UNCOVERED, "13-0000"],
            "level": ["detailed", "detailed", "major"],
        }
    )
    return tmp_path, config, nodes


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_official_mapping_preserves_native_code(release):
    edges, _, _ = load_onet(*release)
    by_native = {row["native_code"]: row for row in edges.to_dicts()}
    published_target = TARGET
    edge = by_native["13-1011.01"]
    unresolved_edge = by_native["13-1011.02"]
    assert edge["soc_code"] == published_target
    assert unresolved_edge["soc_code"] is None
    assert edge["status"] == "mapped"
    assert edge["mapping_path"] == "publisher_crosswalk"
    assert edge["crosswalk_source_row"] == 3
    assert edge["archive_release"] == "25.1"
    assert edge["crosswalk_release"] == "2019 to 2018"
    assert edge["archive_source_id"] == "onet_archive"
    assert edge["crosswalk_source_id"] == "onet_soc_crosswalk"
    assert edge["taxonomy_edition"] == "O*NET-SOC 2019"
    assert unresolved_edge["status"] == "unresolved"
    assert unresolved_edge["crosswalk_source_row"] is None
    assert by_native["13-1011.03"]["status"] == "unresolved"
    assert by_native["13-1011.04"]["status"] == "unresolved"
    assert by_native["11-1021.00"]["soc_code"] == UNCOVERED


@pytest.mark.parametrize("source_id", ["onet_archive", "onet_soc_crosswalk"])
def test_rejects_unpinned_bytes(release, source_id):
    _, config, _ = release
    config["sources"][source_id]["sha256"] = "0" * 64
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        load_onet(*release)


@pytest.mark.parametrize("source_id", ["onet_archive", "onet_soc_crosswalk"])
def test_rejects_unknown_native_edition(release, source_id):
    _, config, _ = release
    config["sources"][source_id]["taxonomy_edition"] = None
    with pytest.raises(ValueError, match="taxonomy edition"):
        load_onet(*release)


def test_rejects_unknown_target_edition(release):
    _, config, _ = release
    config["sources"]["onet_soc_crosswalk"]["target_taxonomy_edition"] = None
    with pytest.raises(ValueError, match="target taxonomy edition"):
        load_onet(*release)


@pytest.mark.parametrize(
    ("csv_row", "reason"),
    [
        ("13-1011.01,Conflict,11-1021,Other", "conflicting"),
        ("13-1011.02,Major group,13-0000,Group", "non-detailed"),
        ("13-1011.02,Unknown group,13-9999,Group", "non-detailed"),
    ],
)
def test_rejects_invalid_published_mapping(release, csv_row, reason):
    root, config, _ = release
    metadata = config["sources"]["onet_soc_crosswalk"]
    path = root / metadata["path"]
    with path.open("a", encoding="utf-8") as stream:
        stream.write(f"{csv_row}\n")
    metadata["sha256"] = digest(path)
    with pytest.raises(ValueError, match=reason):
        load_onet(*release)


def test_retains_native_text_relationship_and_precision(release):
    _, content, profiles = load_onet(*release)
    assert set(content["field"]) == {
        "occupation_data",
        "alternate_titles",
        "task_statements",
        "tasks_to_dwas",
        "dwa_reference",
    }
    alt = content.filter(pl.col("field") == "alternate_titles").row(0, named=True)
    task = content.filter(pl.col("field") == "task_statements").row(0, named=True)
    link = content.filter(pl.col("field") == "tasks_to_dwas").row(0, named=True)
    dwa = content.filter(pl.col("field") == "dwa_reference").row(0, named=True)
    assert (alt["text"], alt["short_title"], alt["title_sources"]) == (
        "Café lead",
        "Lead",
        "01,03",
    )
    assert (task["task_id"], link["task_id"], link["dwa_id"]) == (
        "007",
        "007",
        dwa["dwa_id"],
    )
    assert dwa["native_code"] is None and dwa["element_id"] == "4.A.1.a.1"
    assert task["date"] == "11/2020"
    assert link["source_row"] == 2 and link["source_member"].endswith(
        "/Tasks to DWAs.txt"
    )
    assert link["source_id"] == "onet_archive" and link["release"] == "25.1"
    assert set(profiles["field"]) == {
        "skills",
        "knowledge",
        "abilities",
        "work_activities",
    }
    im, lv = profiles.filter(
        (pl.col("field") == "skills") & (pl.col("native_code") == "13-1011.01")
    ).to_dicts()
    assert (
        im["value"],
        im["native_value"],
        im["n"],
        im["standard_error"],
        im["lower_ci_bound"],
        im["upper_ci_bound"],
    ) == (
        2.0,
        "2.00",
        "43",
        "0.10",
        "1.8",
        "2.2",
    )
    assert (
        im["recommend_suppress"],
        im["not_relevant"],
        im["date"],
        im["domain_source"],
    ) == (
        "N",
        "n/a",
        "11/2020",
        "Analyst",
    )
    assert (
        lv["value"] is None
        and lv["recommend_suppress"] == "Y"
        and lv["not_relevant"] == "Y"
    )


def test_profile_weights_and_uncovered_codes():
    edges = pl.DataFrame(
        {
            "native_code": ["a", "b", "c", "d", "e"],
            "soc_code": [TARGET, TARGET, TARGET, None, "11-1031"],
        }
    )
    profiles = pl.DataFrame(
        {
            "native_code": ["a", "b", "c", "a", "b", "c", "a", "b", "d", "a", "a"],
            "field": ["skills"] * 9 + ["abilities", "skills"],
            "element_id": ["element"] * 9 + ["element", "second"],
            "scale_id": ["IM"] * 3 + ["LV"] * 3 + ["OTHER"] * 2 + ["IM"] * 3,
            "value": [2.0, 6.0, None, 0.0, 9.0, 50.0, 30.0, 40.0, 99.0, 4.0, 8.0],
            "recommend_suppress": ["N"] * 6 + ["Y", "N", "N", "N", "N"],
            "not_relevant": ["n/a"] * 5 + ["Y", "N", "Y", "N", "N", "N"],
        }
    )
    summaries = aggregate_profiles(edges, profiles, (TARGET, UNCOVERED, "11-1031"))
    skills = summaries.filter(
        (pl.col("field") == "skills") & (pl.col("element_id") == "element")
    )
    primary = skills.filter(
        (pl.col("weight_scheme") == "equal") & (pl.col("scale_id") == "IM")
    ).row(0, named=True)
    leave_one_out = skills.filter(
        (pl.col("weight_scheme") == "leave_one_out") & (pl.col("scale_id") == "IM")
    )
    uncovered = summaries.filter(pl.col("soc_code") == UNCOVERED).row(0, named=True)
    assert (primary["value"], primary["n_observed"], primary["n_mapped"]) == (4.0, 2, 3)
    assert primary["observed_weight"] == pytest.approx(2 / 3)
    assert sorted(leave_one_out.drop_nulls("value")["value"].unique()) == [2.0, 6.0]
    assert uncovered["value"] is None and uncovered["n_mapped"] == 0
    assert uncovered["field"] is None and uncovered["observed_weight"] == 0.0
    sensitivity = {row["excluded_child"]: row for row in leave_one_out.to_dicts()}
    assert sensitivity["a"]["value"] == 6.0 and sensitivity["b"]["value"] == 2.0
    assert sensitivity["a"]["n_mapped"] == 2 and sensitivity["a"]["n_observed"] == 1
    assert sensitivity["a"]["observed_weight"] == pytest.approx(1 / 2)
    lv = skills.filter(
        (pl.col("weight_scheme") == "equal") & (pl.col("scale_id") == "LV")
    ).row(0, named=True)
    assert (lv["value"], lv["n_observed"], lv["n_mapped"]) == (4.5, 2, 3)
    other = skills.filter(pl.col("scale_id") == "OTHER").row(0, named=True)
    assert (other["value"], other["n_observed"], other["n_mapped"]) == (None, 0, 3)
    assert summaries.filter(pl.col("field") == "abilities")["value"].to_list() == [4.0]
    assert summaries.filter(pl.col("element_id") == "second")["value"].to_list() == [
        8.0
    ]
    missing_profile = summaries.filter(pl.col("soc_code") == "11-1031").row(
        0, named=True
    )
    assert (
        missing_profile["field"],
        missing_profile["value"],
        missing_profile["n_mapped"],
    ) == (None, None, 1)


def test_rejects_duplicate_native_profile_keys(release):
    root, config, _ = release
    metadata = config["sources"]["onet_archive"]
    path = root / metadata["path"]
    with ZipFile(path) as db:
        members = {member: db.read(member) for member in db.namelist()}
    member = "db_25_1_text/Skills.txt"
    first_record = members[member].splitlines(keepends=True)[1]
    members[member] += first_record.replace(b"2.00", b"3.00")
    with ZipFile(path, "w") as db:
        for member, payload in members.items():
            db.writestr(member, payload)
    metadata["sha256"] = digest(path)
    with pytest.raises(ValueError, match="duplicate native profile keys"):
        load_onet(*release)


@pytest.mark.parametrize(
    "native_key",
    [
        pytest.param("", id="null"),
        pytest.param('""', id="empty"),
        pytest.param('"  "', id="whitespace"),
    ],
)
def test_rejects_blank_publisher_native_key(release, native_key):
    root, config, _ = release
    metadata = config["sources"]["onet_soc_crosswalk"]
    path = root / metadata["path"]
    with path.open("a", encoding="utf-8") as stream:
        stream.write(f"{native_key},Unidentified child,{TARGET},Chief\n")
    metadata["sha256"] = digest(path)
    with pytest.raises(ValueError, match=r"blank native code at source row 5\b"):
        load_onet(*release)


def test_preserves_occupation_description(release):
    _, content, _ = load_onet(*release)
    occupation = content.filter(
        (pl.col("field") == "occupation_data") & (pl.col("native_code") == "13-1011.01")
    ).row(0, named=True)
    assert (occupation["title"], occupation["text"], occupation["source_row"]) == (
        "Non-prefix child",
        "Works.",
        3,
    )


def test_preserves_task_link_date_and_domain_source(release):
    _, content, _ = load_onet(*release)
    link = content.filter(pl.col("field") == "tasks_to_dwas").row(0, named=True)
    assert (link["date"], link["domain_source"]) == ("11/2020", "Analyst")


def test_preserves_profile_date_and_native_flags(release):
    _, _, profiles = load_onet(*release)
    records = profiles.filter(
        (pl.col("field") == "skills") & (pl.col("native_code") == "13-1011.01")
    ).sort("scale_id")
    assert records.select(
        "scale_id", "date", "recommend_suppress", "not_relevant"
    ).rows() == [
        ("IM", "11/2020", "N", "n/a"),
        ("LV", "11/2020", "Y", "Y"),
    ]
