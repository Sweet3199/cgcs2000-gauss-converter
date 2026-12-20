"""CSV / TXT point import, field mapping and report export (standard library only).

Encoding: utf-8-sig -> utf-8 -> gbk -> gb18030 (Chinese field names supported).
Delimiters: comma, tab, semicolon or whitespace are auto-detected.
"""

import csv
import os
import re

FIELD_ALIASES = {
    "name": ("name", "point", "pointname", "pointid", "pt", "id", "点名", "点号", "点号名称", "测点", "点名称"),
    "b": ("b", "lat", "latitude", "纬度", "大地纬度", "bdeg"),
    "l": ("l", "lon", "lng", "long", "longitude", "经度", "大地经度", "ldeg"),
    "h": ("h", "height", "ellh", "ellipsoidheight", "高程", "大地高", "高程h"),
    "x": ("x", "north", "northing", "gx", "gaussx", "高斯x", "北坐标", "纵坐标"),
    "y": ("y", "east", "easting", "gy", "gaussy", "高斯y", "东坐标", "横坐标"),
}

RESULT_HEADER = [
    "point_name", "input_mode", "B_deg", "L_deg", "H", "zone_type",
    "central_meridian", "X_out", "Y_out", "zone",
    "delta_B_arcsec", "delta_L_arcsec", "delta_X_mm", "delta_Y_mm",
]

REPORT_HEADER = [
    "point_name", "delta_B_arcsec", "delta_L_arcsec",
    "delta_X_mm", "delta_Y_mm", "zone_type", "central_meridian",
]


class CsvParseError(Exception):
    """Raised when the point file cannot be parsed or mapped."""


SNIFFER_WARNINGS = []


def detect_encoding(path):
    """Try utf-8 first, fall back to Chinese encodings."""
    failures = []
    for enc in ("utf-8-sig", "utf-8", "gbk", "gb18030"):
        try:
            with open(path, "r", encoding=enc, newline="") as fh:
                fh.read(65536)
            return enc
        except (UnicodeDecodeError, LookupError) as exc:
            failures.append("%s (%s)" % (enc, exc))
    raise CsvParseError("Cannot decode file as UTF-8/GBK: %s [%s]" %
                        (path, "; ".join(failures)))


def _fallback_delimiter(lines):
    """Determine a delimiter by counting occurrences in the sample lines."""
    for candidate in (",", "\t", ";"):
        counts = [line.count(candidate) for line in lines[:20]]
        if counts and min(counts) > 0:
            return candidate
    if all(re.search(r"\s{2,}", line) for line in lines[:5]):
        return " "
    return ","


def detect_delimiter(sample):
    """Detect comma / tab / semicolon / repeated whitespace."""
    lines = [line for line in sample.splitlines() if line.strip()]
    if not lines:
        return ","
    try:
        return csv.Sniffer().sniff(sample[:8192], delimiters=",\t; ").delimiter
    except csv.Error as exc:
        # The sniffer is heuristic and may fail on small samples; record the
        # reason and use the deterministic counting fallback instead.
        SNIFFER_WARNINGS.append(str(exc))
    return _fallback_delimiter(lines)


def _clean(value):
    return (value or "").replace("\ufeff", "").strip().strip('"').strip("'")


def _key(header):
    return re.sub(r"[\s_\-()（）°]", "", _clean(header)).lower()


def _match_field(header, canonical):
    key = _key(header)
    for alias in FIELD_ALIASES[canonical]:
        if key == _key(alias):
            return True
    return False


def _as_float(text):
    text = _clean(text).replace(",", "")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def map_columns(headers, first_row=None):
    """Map header names to canonical roles; infer headerless numeric columns."""
    mapping = {}
    for index, header in enumerate(headers):
        for role in FIELD_ALIASES:
            if role not in mapping and _match_field(header, role):
                mapping[role] = index
                break
    if "b" in mapping and "l" in mapping:
        mapping["mode"] = "BLH"
    elif "x" in mapping and "y" in mapping:
        mapping["mode"] = "XYH"
    elif first_row:
        # Headerless fallback: degrees vs projected metres magnitude test.
        numeric = [_as_float(v) for v in first_row]
        if len(numeric) >= 2 and all(v is not None for v in numeric[:2]):
            if abs(numeric[0]) <= 90 and abs(numeric[1]) <= 180:
                mapping.update({"b": 0, "l": 1, "h": 2 if len(numeric) > 2 else None,
                                "mode": "BLH"})
            else:
                mapping.update({"x": 0, "y": 1, "h": 2 if len(numeric) > 2 else None,
                                "mode": "XYH"})
            if "name" not in mapping and len(numeric) > 3:
                mapping["name"] = 3
    if "mode" not in mapping:
        raise CsvParseError("Cannot map B/L or X/Y columns from header: %r" % headers)
    return mapping


def parse_points(path, forced_mode=None):
    """Parse a CSV/TXT into dicts with keys: name, b, l, h, x, y.

    Returns (meta, points) where meta holds encoding, delimiter, headers,
    mode and any skipped-line messages.
    """
    if not os.path.isfile(path):
        raise CsvParseError("File not found: %s" % path)
    encoding = detect_encoding(path)
    with open(path, "r", encoding=encoding, newline="") as fh:
        sample = fh.read(8192)
        fh.seek(0)
        delimiter = detect_delimiter(sample)
        raw_rows = [row for row in csv.reader(fh, delimiter=delimiter) if any(_clean(c) for c in row)]
    if not raw_rows:
        raise CsvParseError("Empty point file: %s" % path)

    first = raw_rows[0]
    first_has_header = any(
        _match_field(cell, role)
        for cell in first for role in ("b", "l", "x", "y")
    )
    if first_has_header:
        headers = [_clean(cell) for cell in first]
        mapping = map_columns(headers, raw_rows[1] if len(raw_rows) > 1 else None)
        data_rows = raw_rows[1:]
    else:
        headers = ["col%d" % (i + 1) for i in range(len(first))]
        mapping = map_columns(headers, first)
        data_rows = raw_rows

    if forced_mode in ("BLH", "XYH"):
        mapping["mode"] = forced_mode

    points, warnings = [], []
    for line_no, row in enumerate(data_rows, start=2 if first_has_header else 1):
        try:
            name_idx = mapping.get("name")
            name = _clean(row[name_idx]) if name_idx is not None and name_idx < len(row) else ""
            name = name or "P%d" % (line_no - 1)
            point = {"name": name, "b": None, "l": None, "h": None, "x": None, "y": None}
            if mapping["mode"] == "BLH":
                point["b"] = _as_float(row[mapping["b"]])
                point["l"] = _as_float(row[mapping["l"]])
            else:
                point["x"] = _as_float(row[mapping["x"]])
                point["y"] = _as_float(row[mapping["y"]])
            h_idx = mapping.get("h")
            if h_idx is not None and h_idx < len(row):
                point["h"] = _as_float(row[h_idx])
            required = (point["b"], point["l"]) if mapping["mode"] == "BLH" else (point["x"], point["y"])
            if any(v is None for v in required):
                raise ValueError("missing numeric coordinate")
            points.append(point)
        except (IndexError, ValueError, TypeError) as exc:
            warnings.append("line %d skipped: %s" % (line_no, exc))
    if not points:
        raise CsvParseError("No valid point rows found in %s" % path)
    meta = {"encoding": encoding, "delimiter": repr(delimiter),
            "headers": headers, "mode": mapping["mode"], "warnings": warnings}
    return meta, points


def write_results(path, rows):
    """Write forward-conversion results with residuals."""
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=RESULT_HEADER)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in RESULT_HEADER})
    return path


def write_report(path, per_point, summary, zone_type="3", central_meridian=""):
    """Write residual statistics report with the required 7-column header."""
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(REPORT_HEADER)
        for row in per_point:
            writer.writerow([
                row.get("point_name", ""),
                "%.9f" % row.get("delta_B_arcsec", 0.0),
                "%.9f" % row.get("delta_L_arcsec", 0.0),
                "%.6f" % row.get("delta_X_mm", 0.0),
                "%.6f" % row.get("delta_Y_mm", 0.0),
                row.get("zone_type", zone_type),
                row.get("central_meridian", central_meridian),
            ])
        for label, title in (("max", "MAX"), ("mean", "MEAN"), ("rms", "RMS")):
            writer.writerow([
                title,
                "%.9f" % summary["delta_B_arcsec"][label],
                "%.9f" % summary["delta_L_arcsec"][label],
                "%.6f" % summary["delta_X_mm"][label],
                "%.6f" % summary["delta_Y_mm"][label],
                zone_type, central_meridian,
            ])
    return path
