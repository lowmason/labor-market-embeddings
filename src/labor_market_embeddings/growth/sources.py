"""Acquire and verify frozen public inputs for the national growth study."""

import csv
import hashlib
import json
import re
import shutil
import tomllib
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from pathlib import Path, PurePosixPath
from tempfile import NamedTemporaryFile, TemporaryDirectory
from urllib.error import HTTPError, URLError
from urllib.request import urlopen
from zipfile import ZipFile


@dataclass(frozen=True)
class ScopeRuling:
    from_vintage: int
    from_code: str
    to_vintage: int
    to_code: str
    coverage: str
    source_locator: str

    def __post_init__(self):
        if self.coverage not in {"full", "partial", "unknown"}:
            raise ValueError(f"Invalid scope coverage: {self.coverage!r}")
        if not self.source_locator.strip():
            raise ValueError("A scope ruling requires a source locator")


@dataclass(frozen=True)
class Source:
    source_id: str
    url: str
    path: str
    requested_year: int | None = None
    released_on: date | None = None
    release_evidence: str | None = None
    revision_status: str = "unknown"


@dataclass(frozen=True)
class SourceCatalog:
    sources: tuple[Source, ...]
    scope_rulings: tuple[ScopeRuling, ...]
    catalog_sha256: str


@dataclass(frozen=True)
class VerifiedInputs:
    _files: dict[str, Path]
    _release_dates: dict[int, date | None]
    missing_years: tuple[int, ...]
    scope_rulings: tuple[ScopeRuling, ...]

    def file(self, source_id: str) -> Path:
        try:
            return self._files[source_id]
        except KeyError:
            raise KeyError(f"No verified file for source {source_id!r}") from None

    def release_date(self, year: int) -> date | None:
        return self._release_dates.get(year)


def _sha256(path: Path) -> str:
    with path.open("rb") as source_file:
        return hashlib.file_digest(source_file, "sha256").hexdigest()


def _relative_path(value: str) -> Path:
    path = Path(value)
    if path.is_absolute() or not path.parts or ".." in path.parts:
        raise ValueError(f"Expected safe relative source path: {value!r}")
    return path


def _release_date(value: date | str | None) -> date | None:
    if value in (None, "unknown"):
        return None
    if type(value) is date:
        return value
    return date.fromisoformat(value)


def read_catalog(path: Path) -> SourceCatalog:
    """Read source locations and cited metadata and hash the exact TOML bytes."""
    content = path.read_bytes()
    document = tomllib.loads(content.decode("utf-8"))
    sources = []
    source_ids = set()
    local_paths = set()
    years = set()
    for entry in document["sources"]:
        source = Source(**(entry | {"released_on": _release_date(entry.get("released_on"))}))
        local_path = _relative_path(source.path)
        if not source.source_id or source.source_id in source_ids:
            raise ValueError(f"Invalid or duplicate source_id: {source.source_id!r}")
        if local_path in local_paths:
            raise ValueError(f"Duplicate source path: {source.path!r}")
        if source.requested_year is not None:
            if source.requested_year in years:
                raise ValueError(f"Duplicate annual release: {source.requested_year}")
            years.add(source.requested_year)
        if source.released_on is not None and not source.release_evidence:
            raise ValueError(f"Missing release evidence for {source.source_id}")
        source_ids.add(source.source_id)
        local_paths.add(local_path)
        sources.append(source)
    rulings = tuple(ScopeRuling(**ruling) for ruling in document.get("scope_rulings", []))
    return SourceCatalog(tuple(sources), rulings, hashlib.sha256(content).hexdigest())


def _verify_national_rows(path: Path, year: int) -> None:
    with path.open(encoding="utf-8-sig", newline="") as source_file:
        rows = csv.DictReader(source_file, strict=True)
        required = {"area_fips", "year", "qtr"}
        if not required.issubset(rows.fieldnames or ()):
            raise ValueError(f"Missing annual national columns in {path.name}")
        row_count = 0
        for row in rows:
            row_count += 1
            if (row["area_fips"], row["year"], row["qtr"]) != ("US000", str(year), "A"):
                raise ValueError(f"Invalid annual national row at line {rows.line_num}")
        if not row_count:
            raise ValueError(f"No annual national rows in {path.name}")


def _is_national_member(member: str, year: int) -> bool:
    return bool(
        re.fullmatch(
            rf"{year}\.annual US000(?: .+)?\.csv",
            PurePosixPath(member).name,
            re.IGNORECASE,
        )
    )


def project_national_csv(archive: Path, year: int, destination: Path) -> str:
    """Publish the archive's single validated national annual CSV byte for byte."""
    with ZipFile(archive) as zipped:
        members = [
            member
            for member in zipped.infolist()
            if _is_national_member(member.filename, year)
            and not member.is_dir()
        ]
        if len(members) != 1:
            raise ValueError(f"Expected one national member for {year}, found {len(members)}")
        member = members[0]
        destination.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=destination.parent) as staging:
            projection = Path(staging) / destination.name
            with zipped.open(member) as source_file, projection.open("wb") as output:
                shutil.copyfileobj(source_file, output)
            _verify_national_rows(projection, year)
            projection.replace(destination)
    return member.filename


def _source_metadata(source: Source) -> dict:
    metadata = asdict(source)
    del metadata["path"]
    metadata["released_on"] = source.released_on.isoformat() if source.released_on else None
    return metadata


def _stored_path(source: Source, digest: str) -> Path:
    return Path("files") / digest / _relative_path(source.path)


def _fetch_source(source: Source, staging: Path, root: Path) -> dict:
    entry = _source_metadata(source) | {
        "retrieved_at": datetime.now(UTC).isoformat(),
        "path": None,
        "sha256": None,
    }
    download = staging / "download"
    try:
        with urlopen(source.url, timeout=60) as response, download.open("wb") as output:
            shutil.copyfileobj(response, output)
    except HTTPError as error:
        if error.code not in (404, 410):
            raise
        return entry | {"status": "unavailable", "reason": f"HTTP {error.code}"}
    except URLError as error:
        if not isinstance(error.reason, FileNotFoundError):
            raise
        return entry | {"status": "unavailable", "reason": str(error.reason)}

    content = download
    if source.requested_year is not None:
        content = staging / "projection"
        entry["archive_sha256"] = _sha256(download)
        entry["archive_member"] = project_national_csv(download, source.requested_year, content)
    digest = _sha256(content)
    relative_path = _stored_path(source, digest)
    destination = root / relative_path
    destination.parent.mkdir(parents=True, exist_ok=True)
    content.replace(destination)
    return entry | {"status": "available", "path": relative_path.as_posix(), "sha256": digest}


def _matches_catalog(payload: dict, catalog: SourceCatalog) -> bool:
    if (
        payload["catalog_sha256"] != catalog.catalog_sha256
        or payload["scope_rulings"] != [asdict(ruling) for ruling in catalog.scope_rulings]
    ):
        return False

    entries = {entry["source_id"]: entry for entry in payload["entries"]}
    if len(entries) != len(catalog.sources):
        return False
    for source in catalog.sources:
        entry = entries[source.source_id]
        if any(entry[key] != value for key, value in _source_metadata(source).items()):
            return False
        if entry["status"] == "available":
            if not _is_sha256(entry["sha256"]):
                return False
            if entry["path"] != _stored_path(source, entry["sha256"]).as_posix():
                return False
    return True


def acquire_inputs(catalog: SourceCatalog, root: Path) -> Path:
    """Publish a receipt after fetching and qualifying each public source."""
    root.mkdir(parents=True, exist_ok=True)
    receipt = root / "inputs.json"
    try:
        current = json.loads(receipt.read_bytes())
        if _matches_catalog(current, catalog):
            _verify_receipt(current, root)
            return receipt
    except (OSError, ValueError, KeyError, TypeError):
        pass

    entries = []
    for source in catalog.sources:
        with TemporaryDirectory(dir=root) as staging:
            entries.append(_fetch_source(source, Path(staging), root))

    payload = {
        "catalog_sha256": catalog.catalog_sha256,
        "entries": entries,
        "scope_rulings": [asdict(ruling) for ruling in catalog.scope_rulings],
    }
    # Files are addressed by content, so publishing a new receipt cannot invalidate an old one.
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=root, delete_on_close=False) as output:
        json.dump(payload, output, indent=2)
        output.write("\n")
        output.close()
        Path(output.name).replace(receipt)
    return receipt


def verify_inputs(receipt_path: Path) -> VerifiedInputs:
    """Verify each published source hash and load the receipt's release metadata."""
    payload = json.loads(receipt_path.read_bytes())
    return _verify_receipt(payload, receipt_path.parent)


def _is_sha256(value: object) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _verify_receipt(payload: dict, root: Path) -> VerifiedInputs:
    if not _is_sha256(payload.get("catalog_sha256")):
        raise ValueError("Missing or invalid catalog_sha256 in receipt")
    root = root.resolve()
    files = {}
    release_dates = {}
    missing_years = []
    source_ids = set()
    for entry in payload["entries"]:
        source_id = entry["source_id"]
        if source_id in source_ids:
            raise ValueError(f"Duplicate receipt source_id: {source_id!r}")
        source_ids.add(source_id)
        year = entry["requested_year"]
        if year is not None:
            if year in release_dates:
                raise ValueError(f"Duplicate annual release in receipt: {year}")
            release_dates[year] = _release_date(entry["released_on"])

        if entry["status"] == "unavailable" and not entry.get("path"):
            reason = entry.get("reason")
            if not isinstance(reason, str) or not reason.strip():
                raise ValueError(f"Missing unavailable reason for source {source_id!r}")
            if year is not None:
                missing_years.append(year)
            continue
        if entry["status"] != "available" or not entry.get("path"):
            raise ValueError(f"Invalid receipt status or path for source {source_id!r}")
        if year is not None:
            if not _is_sha256(entry.get("archive_sha256")):
                raise ValueError(f"Missing or invalid archive_sha256 for source {source_id!r}")
            member = entry.get("archive_member")
            if not isinstance(member, str) or not _is_national_member(member, year):
                raise ValueError(f"Missing or invalid archive_member for source {source_id!r}")
        file_path = (root / _relative_path(entry["path"])).resolve()
        if not file_path.is_relative_to(root):
            raise ValueError(f"Source {source_id!r} resolves outside the receipt directory")
        if not file_path.is_file() or _sha256(file_path) != entry["sha256"]:
            raise ValueError(f"sha256 verification failed for source {source_id!r}: {file_path}")
        files[source_id] = file_path

    rulings = tuple(ScopeRuling(**ruling) for ruling in payload["scope_rulings"])
    return VerifiedInputs(files, release_dates, tuple(sorted(missing_years)), rulings)
