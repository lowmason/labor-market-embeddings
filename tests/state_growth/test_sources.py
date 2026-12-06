"""Offline checks for the statewide source projection."""

import json
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

import pytest

from labor_market_embeddings.state_growth import sources
from labor_market_embeddings.state_growth.sources import load_inputs, project_annual

HEADER = (
    "area_fips,own_code,industry_code,agglvl_code,size_code,year,qtr,"
    "disclosure_code,annual_avg_estabs_count,annual_avg_emplvl,total_annual_wages\n"
)
PRIVATE_DETAIL = "01000,5,311111,58,0,2022,A,N,0,0,0\n"
CATALOG = Path(__file__).resolve().parents[2] / "config/state_naics_sources.json"


def _archive(path, *, year=2022, extra_rows=""):
    national = f"{HEADER}US000,5,10,11,0,{year},A,,2,20,100\n"
    statewide = (
        HEADER
        + PRIVATE_DETAIL
        + "01000,5,311112,57,0,2022,A,,2,20,100\n"
        + "01000,3,311113,58,0,2022,A,,2,20,100\n"
        + "01000,5,311114,58,1,2022,A,,2,20,100\n"
        + "01000,5,10,51,0,2022,A,,2,20,100\n"
        + extra_rows
    ).replace(",2022,", f",{year},")
    with ZipFile(path, "w") as zipped:
        zipped.writestr(f"{year}.annual US000 U.S. TOTAL.csv", national)
        zipped.writestr(f"{year}.annual 01000 Alabama -- Statewide.csv", statewide)
    return sha256(national.encode()).hexdigest()


def test_project_annual_uses_direct_private_cells(tmp_path):
    archive = tmp_path / "2022.zip"
    national_sha256 = _archive(archive)

    detail, totals = project_annual(archive, 2022, ("01",), national_sha256)

    assert detail.select("state", "native_code").rows() == [("01", "311111")]
    assert detail["disclosure_code"].to_list() == ["N"]
    assert totals["employment"].to_list() == [20]
    assert totals["establishments"].to_list() == [2]


def test_rejects_changed_archive_and_duplicate_source_key(tmp_path, monkeypatch):
    archive = tmp_path / "2022.zip"
    national_sha256 = _archive(archive, extra_rows=PRIVATE_DETAIL)
    with pytest.raises(ValueError, match="Duplicate"):
        project_annual(archive, 2022, ("01",), national_sha256)

    archive = tmp_path / "2012.zip"
    national_sha256 = _archive(archive, year=2012)
    receipt = json.loads(CATALOG.read_bytes())
    receipt["state_fips"] = ["01"]
    receipt["source_archives"][0].update(
        sha256=sha256(archive.read_bytes()).hexdigest(), national_member_sha256=national_sha256
    )
    catalog = tmp_path / "catalog.json"
    content = json.dumps(receipt).encode()
    catalog.write_bytes(content)
    monkeypatch.setattr(sources, "CATALOG_SHA256", sha256(content).hexdigest())
    with pytest.raises(FileNotFoundError, match=r"2013\.zip"):
        load_inputs(catalog, tmp_path, tmp_path / "stage1", tmp_path / "states.csv")

    with archive.open("ab") as source:
        source.write(b"!")
    with pytest.raises(ValueError, match=r"SHA-256.*2012\.zip"):
        load_inputs(catalog, tmp_path, tmp_path / "stage1", tmp_path / "states.csv")


def test_rejects_wrong_national_digest(tmp_path):
    archive = tmp_path / "2022.zip"
    _archive(archive)

    with pytest.raises(ValueError, match="SHA-256.*US000"):
        project_annual(archive, 2022, ("01",), "0" * 64)
