import json
from pathlib import Path

import pytest

from labor_market_embeddings.relatedness.cli import main


def test_public_mode_never_touches_protected_inputs(tmp_path):
    output = tmp_path / "receipt.json"
    args = [
        "public",
        "--config",
        "config/shared_employer_2022.json",
        "--out",
        str(output),
    ]
    assert main(args) == 0
    original = output.read_bytes()
    assert main(args) == 0
    assert output.read_bytes() == original
    assert "19576" in json.dumps(json.loads(original))
    assert list(tmp_path.iterdir()) == [output]


def test_unadmitted_cli_refuses_before_metadata_read(monkeypatch):
    monkeypatch.setattr(
        Path, "read_bytes", lambda *_: pytest.fail("unauthorized input")
    )
    with pytest.raises(ValueError, match="release"):
        main(
            [
                "admitted",
                "--purpose",
                "support_receipt",
                "--admission",
                "/missing",
                "--freeze",
                "/missing",
                "--operator",
                "fixture",
                "--run-id",
                "fixture",
            ]
        )


def test_public_refuses_displaced_config_before_read(tmp_path, monkeypatch):
    monkeypatch.setattr(
        Path, "read_bytes", lambda *_: pytest.fail("unassigned metadata")
    )
    with pytest.raises(ValueError, match="documentary"):
        main(
            [
                "public",
                "--config",
                str(tmp_path / "member"),
                "--out",
                str(tmp_path / "out"),
            ]
        )
