"""Select range columns without confusing encoded area letters with booleans."""
import re


ENCODED_HEADERS = {
    "range", "ranges", "distribution", "distributions", "area", "areas",
    "state", "states", "state columns", "range_state", "geography", "geographic_range",
}


def _text(value):
    return "" if value is None else str(value).strip()


def binary_column_candidates(matrix, builder):
    return [column for column in matrix.state_columns if matrix.rows and all(
        builder._is_binary_like(_text(row.get(column))) for row in matrix.rows)]


def binary_columns(matrix, builder):
    columns = list(matrix.state_columns)
    rows = list(matrix.rows)
    result = []
    for column in columns:
        values = [_text(row.get(column)) for row in rows]
        if not values or not any(values) or not all(builder._is_binary_like(v) for v in values):
            continue
        # Other columns cannot prove whether F/N/T/Y here are area codes.
        if column.lower() in ENCODED_HEADERS and any(v in {"F", "N", "T", "Y"} for v in values):
            continue
        explicit = any(v not in {"", "F", "N", "T", "Y", "-", "?"}
                       and v.lower() not in {"nan", "none"} for v in values)
        if explicit:
            result.append(column)
    return result


def detect_range_input(matrix, builder):
    columns = list(matrix.state_columns)
    if not columns or not matrix.rows:
        raise ValueError("No matrix columns/rows are available.")
    binary = binary_columns(matrix, builder)
    named = [c for c in columns if c.lower() in ENCODED_HEADERS and c not in binary]
    encoded = []
    for column in columns:
        if column in binary:
            continue
        values = [_text(row.get(column)) for row in matrix.rows]
        nonempty = [v for v in values if v]
        if nonempty and all(re.fullmatch(r"[A-Z]+(?:[+|,;/][A-Z]+)*", v) for v in nonempty):
            encoded.append(column)
    candidates = named or encoded
    if len(candidates) == 1 and not binary:
        return {"mode": "encoded", "source_columns": candidates, "preferred_column": candidates[0]}
    if binary and not candidates:
        return {"mode": "binary", "source_columns": binary, "preferred_column": binary[0]}
    if candidates or binary:
        raise ValueError("Multiple possible distribution columns were found. Select the range column or binary area columns.")
    raise ValueError("Distribution format was not recognized. Select a range column or check the matrix values.")
