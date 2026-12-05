import json
import subprocess
import sys
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape
from zipfile import ZipFile

import numpy as np
import polars as pl
import pytest

from labor_market_embeddings.growth import run
from labor_market_embeddings.growth.sources import Source, SourceCatalog, acquire_inputs
from labor_market_embeddings.growth.text import TextVectors


def workbook(path, rows, template="index"):
    fixture = Path(__file__).parent / "fixtures" / "naics" / f"{template}.xlsx"
    xml_rows = []
    for index, row in enumerate(rows, 1):
        cells = [
            f'<c r="{chr(65 + col)}{index}" t="inlineStr"><is><t>{escape(value)}</t></is></c>'
            for col, value in enumerate(row)
            if value
        ]
        xml_rows.append(f'<row r="{index}">{"".join(cells)}</row>')
    sheet = (
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f"<sheetData>{''.join(xml_rows)}</sheetData></worksheet>"
    )
    with ZipFile(fixture) as base, ZipFile(path, "w") as output:
        for entry in base.namelist():
            output.writestr(
                entry, sheet if entry.endswith("/sheet1.xml") else base.read(entry)
            )


def miniature(root, *, broken=False):
    codes = [f"111{group}{leaf:02}" for group in range(5) for leaf in range(7)]
    sources = []

    def census(name, rows, template="index"):
        path = root / f"{name}.xlsx"
        workbook(path, rows, template)
        sources.append(Source(name, path.as_uri(), path.name))

    hierarchy = sorted({c[:length] for length in range(2, 7) for c in codes})
    for year in (2012, 2017, 2022):
        census(
            f"structure_{year}",
            [
                ("Title",),
                ("Edition",),
                ("Change Indicator", f"{year} NAICS Code", f"{year} NAICS Title"),
                *(("", c, f"Industry {c}") for c in hierarchy),
            ],
        )
    for old, new in ((2012, 2017), (2017, 2022)):
        census(
            f"concordance_{old}_{new}",
            [
                ("Title",),
                ("Edition",),
                (
                    f"{old} NAICS Code",
                    f"{old} NAICS Title",
                    f"{new} NAICS Code",
                    f"{new} NAICS Title",
                ),
                *((c, f"Industry {c}", c, f"Industry {c}") for c in codes),
            ],
        )
    census(
        "descriptions_2022",
        [("Code", "Description"), *((c, f"Description {c}") for c in codes)],
        "descriptions",
    )
    census(
        "index_2022",
        [("NAICS22", "INDEX ITEM DESCRIPTION"), *((c, f"Item {c}") for c in codes)],
    )
    for year in range(2012, 2026):
        levels = [100 + i * (year - 2010) for i in range(len(codes))]
        records = pl.DataFrame(
            {
                "industry_code": [*codes, "10"],
                "agglvl_code": [18] * len(codes) + [11],
                "annual_avg_emplvl": [*levels, sum(levels) + int(broken) * 1000],
            }
        )
        records = records.with_columns(
            pl.lit("US000").alias("area_fips"),
            pl.lit(5).alias("own_code"),
            pl.lit(0).alias("size_code"),
            pl.lit("A").alias("qtr"),
            pl.lit("").alias("disclosure_code"),
            pl.lit(year).alias("year"),
            pl.lit(1).alias("annual_avg_estabs"),
            (10 * pl.col("annual_avg_emplvl")).alias("total_annual_wages"),
        )
        archive = root / f"{year}.zip"
        with ZipFile(archive, "w") as release:
            release.writestr(f"{year}.annual US000 U.S. TOTAL.csv", records.write_csv())
        sources.append(
            Source(
                f"qcew_{year}",
                archive.as_uri(),
                f"{year}.csv",
                year,
                date(year + 1, 6, 1),
            )
        )
    receipt = acquire_inputs(
        SourceCatalog(tuple(sources), (), "1" * 64), root / "inputs"
    )
    return receipt, codes


class Vectors:
    def __init__(self, codes):
        self.codes = codes
        values = np.random.default_rng(9).normal(size=(len(codes), 24))
        self.table = pl.DataFrame({"code": codes, "vector": values.tolist()})

    def vectors(self, excluded_groups):
        allowed = sorted({c[:4] for c in self.codes} - excluded_groups)
        return TextVectors(self.table, self.table, {"allowed_groups": allowed})


def test_offline_study(tmp_path, monkeypatch):
    receipt, codes = miniature(tmp_path)
    from labor_market_embeddings.growth import forecast

    monkeypatch.setattr(forecast, "GRID", (1.0,))
    q = run.qualify(receipt, tmp_path / "q")
    assert json.loads(q.read_bytes())["prefit"]["qualified_origin_count"] >= 5
    f = run.freeze_forecasts(q, tmp_path / "f", Vectors(codes))
    data = json.loads(f.read_bytes())
    assert data["model_budget"]["penalty_grid"] == [1.0]
    assert all(
        set(record["allowed_groups"]).isdisjoint(record["excluded_groups"])
        for record in data["text_records"]
    )
    table = f.parent / data["tables"]["primary_predictions"]["path"]
    predictions = pl.read_parquet(table)
    assert "growth" not in predictions.columns
    assert {"frozen", "adapted"} <= set(predictions["arm"])
    r = run.score_forecasts(q, f, tmp_path / "s")
    previous = r.read_bytes()
    with pytest.raises(FileExistsError):
        run.score_forecasts(q, f, tmp_path / "s")
    assert r.read_bytes() == previous
    assert set(json.loads(r.read_bytes())["contrasts"]) == {
        "adapted_vs_selected",
        "adapted_vs_frozen",
        "frozen_vs_selected",
    }
    q.write_bytes(q.read_bytes() + b" ")
    with pytest.raises(ValueError, match="qualification hash"):
        run.score_forecasts(q, f, tmp_path / "bad")
    q.write_bytes(q.read_bytes()[:-1])
    table.write_bytes(b"modified")
    with pytest.raises(ValueError, match="hash"):
        run.score_forecasts(q, f, tmp_path / "bad")


def test_ineligible_inputs_preserve_qualification_and_skip_scoring(tmp_path):
    receipt, codes = miniature(tmp_path, broken=True)
    q = run.qualify(receipt, tmp_path / "q")
    data = json.loads(q.read_bytes())
    assert (
        data["blocked_reason"]
        and (q.parent / data["tables"]["coverage"]["path"]).exists()
    )
    with pytest.raises(ValueError, match="reconciliation"):
        run.freeze_forecasts(q, tmp_path / "f", Vectors(codes))


def test_non_hf_cli_help():
    script = """
import sys
from labor_market_embeddings.growth.cli import main
try:
    main(['--help'])
except SystemExit as exc:
    assert exc.code == 0
assert not {'torch', 'sentence_transformers'} & sys.modules.keys()
"""
    help_text = subprocess.check_output([sys.executable, "-c", script], text=True)
    assert all(
        command in help_text for command in ("fetch", "qualify", "forecast", "score")
    )


def test_cli_reports_coverage_and_receipt(tmp_path, capsys):
    from labor_market_embeddings.growth.cli import main

    receipt, _ = miniature(tmp_path, broken=True)
    out = tmp_path / "q"
    assert main(["qualify", "--inputs", str(receipt), "--out", str(out)]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert str(out / "coverage.parquet") in lines
    assert str(out / "qualification.json") in lines
