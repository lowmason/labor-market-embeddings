import hashlib
import json
from datetime import date
from zipfile import ZipFile

import pytest
from polars import read_csv

from labor_market_embeddings.growth.sources import (
    acquire_inputs,
    project_national_csv,
    read_catalog,
    verify_inputs,
)


NATIONAL_MEMBER = "2012.annual US000 U.S. TOTAL.csv"
NATIONAL_BYTES = b'area_fips,year,qtr\r\n"US000",2012,A\r\n'


@pytest.fixture
def annual_archive(tmp_path):
    archive = tmp_path / "annual.zip"
    with ZipFile(archive, "w") as zipped:
        zipped.writestr(NATIONAL_MEMBER, NATIONAL_BYTES)
        zipped.writestr("2012.annual 01000 Alabama.csv", "area_fips,year,qtr\n01000,2012,A\n")
    return archive


def catalog_for(tmp_path, archive_url):
    path = tmp_path / "catalog.toml"
    path.write_text(
        f'''[[sources]]
source_id = "qcew_2012"
url = "{archive_url}"
path = "qcew/2012.csv"
requested_year = 2012
released_on = 2013-09-26
release_evidence = "https://www.bls.gov/example/"
revision_status = "final"
'''
    )
    return path


def test_project_national_bytes(tmp_path, annual_archive):
    national = tmp_path / "national.csv"
    assert project_national_csv(annual_archive, 2012, national) == NATIONAL_MEMBER
    assert read_csv(national)["area_fips"].unique().to_list() == ["US000"]
    assert national.read_bytes() == NATIONAL_BYTES


def test_two_national_members_are_rejected(tmp_path, annual_archive):
    with ZipFile(annual_archive, "a") as zipped:
        zipped.writestr(f"duplicate/{NATIONAL_MEMBER}", NATIONAL_BYTES)
    national = tmp_path / "national.csv"
    with pytest.raises(ValueError, match="national member"):
        project_national_csv(annual_archive, 2012, national)
    assert not national.exists()


@pytest.mark.parametrize("row", ["01000,2012,A", "US000,2013,A", "US000,2012,1"])
def test_bad_national_row_is_rejected(tmp_path, row):
    archive = tmp_path / "bad.zip"
    with ZipFile(archive, "w") as zipped:
        zipped.writestr(NATIONAL_MEMBER, NATIONAL_BYTES + row.encode() + b"\n")
    national = tmp_path / "national.csv"
    with pytest.raises(ValueError, match="annual national row"):
        project_national_csv(archive, 2012, national)
    assert not national.exists()


def test_unavailable_year_has_no_source_path(tmp_path):
    catalog = read_catalog(catalog_for(tmp_path, (tmp_path / "missing.zip").as_uri()))
    receipt = acquire_inputs(catalog, tmp_path / "inputs")
    verified = verify_inputs(receipt)
    assert verified.missing_years == (2012,)
    with pytest.raises(KeyError, match="qcew_2012"):
        verified.file("qcew_2012")
    entry = json.loads(receipt.read_bytes())["entries"][0]
    assert entry["status"] == "unavailable"
    assert entry["reason"]
    assert entry.get("path") is None


def test_receipt_round_trip_and_retry(tmp_path, annual_archive):
    catalog_path = catalog_for(tmp_path, annual_archive.as_uri())
    with catalog_path.open("a") as catalog_file:
        catalog_file.write(
            '''
[[scope_rulings]]
from_vintage = 2012
from_code = "111110"
to_vintage = 2017
to_code = "111110"
coverage = "full"
source_locator = "https://www.census.gov/example/"
'''
        )
    catalog = read_catalog(catalog_path)
    root = tmp_path / "inputs"
    receipt = acquire_inputs(catalog, root)
    receipt_bytes = receipt.read_bytes()
    payload = json.loads(receipt_bytes)
    entry = payload["entries"][0]
    assert entry["archive_member"] == NATIONAL_MEMBER
    assert entry["archive_sha256"] == hashlib.sha256(annual_archive.read_bytes()).hexdigest()
    assert payload["catalog_sha256"] == hashlib.sha256(catalog_path.read_bytes()).hexdigest()
    assert entry["release_evidence"] == "https://www.bls.gov/example/"
    verified = verify_inputs(receipt)
    assert verified.file("qcew_2012").read_bytes() == NATIONAL_BYTES
    assert verified.release_date(2012) == date(2013, 9, 26)
    assert verified.missing_years == ()
    assert verified.scope_rulings[0].source_locator == "https://www.census.gov/example/"
    assert not list(root.rglob("*.zip"))
    annual_archive.unlink()
    assert acquire_inputs(catalog, root).read_bytes() == receipt_bytes


def test_hash_mismatch_rejected(tmp_path, annual_archive):
    catalog = read_catalog(catalog_for(tmp_path, annual_archive.as_uri()))
    receipt = acquire_inputs(catalog, tmp_path / "inputs")
    verify_inputs(receipt).file("qcew_2012").write_bytes(b"modified")
    with pytest.raises(ValueError, match="sha256"):
        verify_inputs(receipt)


def test_reference_file_stored_without_transformation(tmp_path):
    reference = tmp_path / "structure.xlsx"
    reference.write_bytes(b"reference workbook fixture")
    catalog = tmp_path / "catalog.toml"
    catalog.write_text(
        f'''[[sources]]
source_id = "structure_2022"
url = "{reference.as_uri()}"
path = "census/structure.xlsx"
'''
    )
    receipt = acquire_inputs(read_catalog(catalog), tmp_path / "inputs")
    assert verify_inputs(receipt).file("structure_2022").read_bytes() == reference.read_bytes()
    assert verify_inputs(receipt).release_date(2022) is None


def test_incomplete_receipt_is_rebuilt_on_retry(tmp_path, annual_archive):
    catalog = read_catalog(catalog_for(tmp_path, annual_archive.as_uri()))
    receipt = acquire_inputs(catalog, tmp_path / "inputs")
    payload = json.loads(receipt.read_bytes())
    payload["entries"] = []
    receipt.write_text(json.dumps(payload))

    repaired = acquire_inputs(catalog, receipt.parent)

    assert verify_inputs(repaired).file("qcew_2012").read_bytes() == NATIONAL_BYTES


@pytest.mark.parametrize(
    ("field", "modified"),
    [
        ("released_on", "2013-09-01"),
        ("release_evidence", "https://www.example.com/edited"),
        ("revision_status", "preliminary"),
        ("url", "https://www.example.com/edited"),
        ("requested_year", 2013),
        ("scope_rulings", []),
    ],
)
def test_retry_rebuilds_receipt_with_changed_catalog_metadata(
    tmp_path, annual_archive, field, modified
):
    catalog_path = catalog_for(tmp_path, annual_archive.as_uri())
    with catalog_path.open("a") as catalog_file:
        catalog_file.write(
            '''
[[scope_rulings]]
from_vintage = 2012
from_code = "111110"
to_vintage = 2017
to_code = "111110"
coverage = "full"
source_locator = "https://www.census.gov/example/"
'''
        )
    catalog = read_catalog(catalog_path)
    receipt = acquire_inputs(catalog, tmp_path / "inputs")
    original = json.loads(receipt.read_bytes())
    edited = json.loads(receipt.read_bytes())
    section = edited if field == "scope_rulings" else edited["entries"][0]
    section[field] = modified
    receipt.write_text(json.dumps(edited))

    restored = json.loads(acquire_inputs(catalog, receipt.parent).read_bytes())

    section = restored if field == "scope_rulings" else restored["entries"][0]
    expected = original if field == "scope_rulings" else original["entries"][0]
    assert section[field] == expected[field]


@pytest.mark.parametrize(
    ("section", "field", "value"),
    [
        ("receipt", "catalog_sha256", None),
        ("receipt", "catalog_sha256", "bad"),
        ("entry", "archive_sha256", None),
        ("entry", "archive_sha256", "bad"),
        ("entry", "archive_member", None),
        ("entry", "archive_member", "2013.annual US000 U.S. TOTAL.csv"),
    ],
)
def test_verify_rejects_bad_provenance(tmp_path, annual_archive, section, field, value):
    catalog = read_catalog(catalog_for(tmp_path, annual_archive.as_uri()))
    receipt = acquire_inputs(catalog, tmp_path / "inputs")
    payload = json.loads(receipt.read_bytes())
    metadata = payload if section == "receipt" else payload["entries"][0]
    if value is None:
        del metadata[field]
    else:
        metadata[field] = value
    receipt.write_text(json.dumps(payload))

    with pytest.raises(ValueError, match=field):
        verify_inputs(receipt)


def test_verify_requires_unavailable_reason(tmp_path):
    catalog = read_catalog(catalog_for(tmp_path, (tmp_path / "missing.zip").as_uri()))
    receipt = acquire_inputs(catalog, tmp_path / "inputs")
    payload = json.loads(receipt.read_bytes())
    del payload["entries"][0]["reason"]
    receipt.write_text(json.dumps(payload))

    with pytest.raises(ValueError, match="reason"):
        verify_inputs(receipt)
