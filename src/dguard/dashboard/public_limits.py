"""Resource budgets for untrusted interactive uploads only."""
from contextlib import contextmanager
import csv
from io import BytesIO, StringIO
import os
from time import monotonic
from xml.parsers import expat
from zipfile import ZipFile, ZIP_STORED, ZIP_DEFLATED

from openpyxl.utils.cell import coordinate_to_tuple

from ..ingestion import Reject

_next_fit = 0
EXPANDED = 20 * 1024**2


def setting(name, ceiling):
    try:
        return min(ceiling, max(1, int(os.getenv("DGUARD_MAX_"+name, ceiling))))
    except ValueError:
        return ceiling


def limits(historical):
    rows = setting("HISTORY_ROWS", 5000) if historical else setting("ASSESSMENT_ROWS", 1000)
    return setting("UPLOAD_MB", 10), rows, setting("COLUMNS", 50)


@contextmanager
def operation(lock, training=False):
    global _next_fit
    if not lock.acquire(blocking=False):
        raise Reject("Server busy. Try again after the current operation finishes.")
    try:
        if training:
            now = monotonic()
            if now < _next_fit:
                raise Reject("Training cooldown. Wait 30 seconds before retrying.")
            _next_fit = now + 30
        yield
    finally:
        lock.release()


def workbook(data, rows, columns):
    # Bound sparse coordinates and XML complexity before openpyxl allocates cells.
    def reject(*args):
        raise Reject("Use a simple values-only XLSX without links, formulas or embedded content.")

    count = depth = cells = lines = 0

    def start(name, attrs):
        nonlocal count, depth, cells, lines
        count += 1
        depth += 1
        tag = name.split("}")[-1]
        if count > 800000 or depth > 40 or tag in ("f","externalLink","oleObject"):
            reject()
        if attrs.get("TargetMode","").lower() == "external":
            reject()
        if tag == "row":
            lines += 1
            cells = 0
            if not 1 <= int(attrs.get("r",lines)) <= rows+1 or lines > rows+1:
                raise Reject(f"Workbook exceeds {rows} records.")
        if tag == "c":
            cells += 1
            r,c = coordinate_to_tuple(attrs["r"])
            if not (1 <= r <= rows+1 and 1 <= c <= columns and cells <= columns):
                raise Reject(f"Use at most {rows} records and {columns} columns.")

    def end(name):
        nonlocal depth
        depth -= 1

    if data.count(b"PK\x01\x02") > 128 or not data.startswith(b"PK\x03\x04"):
        reject()
    with ZipFile(BytesIO(data)) as archive:
        files = archive.infolist()
        names = set(archive.namelist())
        if (len(files)>128 or len(names)!=len(files) or
                not {"[Content_Types].xml","xl/workbook.xml"} <= names):
            reject()
        if sum(f.file_size for f in files)>EXPANDED:
            raise Reject("Expanded workbook exceeds 20 MiB.")
        for f in files:
            name = f.filename
            if (f.flag_bits & 1 or f.compress_type not in (ZIP_STORED,ZIP_DEFLATED)
                    or name.startswith("/") or ".." in name.split("/") or "\\" in name
                    or not name.endswith((".xml",".rels","/"))):
                reject()
            if f.is_dir():
                continue
            if not name.startswith("xl/worksheets/") and name!="xl/sharedStrings.xml" and f.file_size>524288:
                reject()
            parser = expat.ParserCreate(namespace_separator="}")
            parser.StartDoctypeDeclHandler = reject
            parser.StartElementHandler = start
            parser.EndElementHandler = end
            lines = 0
            with archive.open(f) as stream:
                parser.ParseFile(stream)


def parse(data, ext, sheet, historical, reader):
    mb, rows, columns = limits(historical)
    if not data or len(data)>mb*1024**2 or ext not in (".csv",".xlsx",".json"):
        raise Reject(f"Choose a nonempty CSV, JSON or XLSX up to {mb} MiB.")
    cfg = dict(max_bytes=mb*1024**2, max_records=rows, max_uncompressed_bytes=EXPANDED)
    try:
        if ext==".xlsx":
            workbook(data,rows,columns)
        else:
            text = data.decode("utf-8-sig")
            if "\x00" in text:
                raise Reject("Use UTF-8 text without binary data.")
            if ext==".csv":
                if text.lstrip().startswith(("[","{","<")):
                    raise Reject("Expected a CSV header.")
                for i,row in enumerate(csv.reader(StringIO(text,newline=""),strict=True)):
                    if i>rows or len(row)>columns or len(row)<2:
                        raise Reject(f"Use up to {rows} records and 2-{columns} CSV columns.")
            elif (text.count(":") > rows*columns*2 or text.count(",") > rows*columns*2
                  or text.count("{") > rows*2 or text.count("[") > rows*columns):
                raise Reject("JSON exceeds the public cell budget.")
        result = reader(data,ext,sheet,cfg)
        if ext==".xlsx" and not sheet:
            return result
        headers, records = result[2:4]
        if len(headers)>columns:
            raise Reject(f"Maximum {columns} columns.")
        if any(not h.strip() or len(h)>128 for h in headers):
            raise Reject("Use nonempty column names up to 128 characters.")
        for record in records:
            for value in record.values():
                token = str(value)
                if len(token)>512 or "\x00" in token:
                    raise Reject("Use cells up to 512 characters without null bytes.")
        return result
    except Reject:
        raise
    except Exception:
        raise Reject("Malformed upload. Check the file format, encoding and workbook structure.") from None
