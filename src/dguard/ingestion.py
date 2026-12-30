"""Bounded local batch ingestion. File errors reject the whole batch."""
from contextlib import closing
import csv
from dataclasses import dataclass
from decimal import Decimal
from io import BytesIO, StringIO
import json
from pathlib import Path
from zipfile import ZipFile

from openpyxl import load_workbook

from .bronze import Batch, build
from .schema_mapping import load, map_columns


class Reject(ValueError):
    pass


@dataclass
class Result:
    batch: Batch | None
    errors: list[str]


def pairs(items):
    result = dict(items)
    if len(items) != len(result):
        raise Reject("Duplicate JSON property")
    return result


def invalid_constant(_):
    raise Reject("Non-finite JSON number. Supply valid JSON")


def table(rows, limit):
    headers = next(rows, None)
    if not headers:
        raise Reject("Provide a nonempty header row")
    if len(headers) != len(set(headers)):
        raise Reject("Duplicate column names in header")
    records = []
    for pos, row in enumerate(rows, 1):
        if pos > limit:
            raise Reject("Record limit exceeded")
        if len(row) != len(headers):
            raise Reject(f"Column count mismatch at data row {pos}")
        records.append(dict(zip(headers, row)))
    return headers, records


def parse(data, ext, sheet, limits):
    limit = limits["max_records"]
    if ext == ".xlsx":
        with ZipFile(BytesIO(data)) as archive:
            if sum(i.file_size for i in archive.infolist()) > limits["max_uncompressed_bytes"]:
                raise Reject("Workbook expands beyond size limit")
        with closing(load_workbook(BytesIO(data), read_only=True, data_only=False,
                                   keep_links=False)) as book:
            if sheet is not None and sheet not in book.sheetnames:
                raise Reject("Requested worksheet does not exist")
            ws = book.worksheets[0] if sheet is None else book[sheet]
            # Some exporters understate worksheet dimensions, hiding rows.
            ws.reset_dimensions()

            def rows():
                width = None
                for row in ws.iter_rows():
                    if width is None:
                        width = len(row)
                    if any(c.data_type in ("f", "e") for c in row):
                        raise Reject("Export values without Excel formulas or error cells")
                    yield [c.value for c in row] + [None] * (width - len(row))
            return *table(rows(), limit), ws.title
    text = data.decode("utf-8-sig")
    if ext == ".csv":
        return *table(csv.reader(StringIO(text, newline=""), strict=True), limit), None
    rows = json.loads(text, object_pairs_hook=pairs, parse_float=Decimal,
                      parse_constant=invalid_constant)
    if not isinstance(rows, list):
        raise Reject("Expected a JSON array of records")
    if len(rows) > limit:
        raise Reject("Record limit exceeded")
    headers = {}
    for row in rows:
        if not isinstance(row, dict) or any(isinstance(v, (dict, list)) for v in row.values()):
            raise Reject("Each JSON record must be a flat object")
        headers.update(dict.fromkeys(row))
    return list(headers), rows, None


def bounded_read(stream, limit):
    """Avoid a limit-sized allocation on every small file. Probe past the cap."""
    chunks = []
    remaining = limit + 1
    while remaining:
        chunk = stream.read(min(remaining, 65536))
        if not chunk:
            break
        chunks.append(chunk)
        remaining -= len(chunk)
    if chunks and isinstance(chunks[0], str):
        return "".join(chunks).encode()
    return b"".join(chunks)


def ingest(source, *, organization, dataset, filename=None, sheet=None,
           schema=None, explicit=None, settings=None):
    try:
        if not organization.strip() or not dataset.strip():
            raise Reject("Provide organization and dataset identifiers")
        limits = load("settings") | (settings or {})
        schema = load("schema") if schema is None else schema
        path = Path(source) if isinstance(source, (str, Path)) else None
        name = Path(filename or path or getattr(source, "name", "")).name
        ext = Path(name).suffix.lower()
        if ext not in (".csv", ".xlsx", ".json"):
            raise Reject("Supply a .csv, .xlsx or .json filename")
        size = limits["max_bytes"]
        if size <= 0 or limits["max_records"] <= 0:
            raise Reject("File and row limits must be positive")
        if path:
            with path.open("rb") as stream:
                data = bounded_read(stream, size)
        else:
            if hasattr(source, "seek"):
                source.seek(0)
            data = bounded_read(source, size)
        if not data:
            raise Reject("Empty file")
        if len(data) > size:
            raise Reject("File exceeds byte limit")
        headers, rows, title = parse(data, ext, sheet, limits)
        if not rows:
            raise Reject("Dataset has no records")
        mapping = map_columns(headers, schema, explicit)
        if mapping.errors:
            return Result(None, mapping.errors)
        return Result(build(data, name, organization, dataset, title, rows, mapping, schema), [])
    except Reject as error:
        return Result(None, [str(error)])
    except UnicodeError:
        return Result(None, ["Provide UTF-8 CSV or JSON"])
    except OSError:
        return Result(None, ["Cannot read file. Check path and permissions"])
    except MemoryError:
        raise
    except Exception as error:
        # Third-party workbook parsers expose many exception types and may echo cells.
        return Result(None, [f"Check file structure and configuration ({type(error).__name__})"])
