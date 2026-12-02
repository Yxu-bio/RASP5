"""Lossless character encoding; no likelihood calculations."""
import itertools
import json


def encode(matrix, names, config):
    rows = {str(row.get("Name", "")).strip(): row for row in matrix.rows}
    if len(rows) != len(matrix.rows) or any(n not in rows for n in names):
        raise ValueError("corHMM needs unique trait rows for all tree tips.")
    cells, dictionaries = {}, []
    for column in config.columns:
        parsed = {}
        for name in names:
            raw = rows[name].get(column)
            raw = "" if raw is None else str(raw).strip()
            parts = None if raw.upper() in ("", "?", "NA", "N/A", "NAN", "NULL", "NONE", "-") else raw.split("&")
            if parts is not None:
                parts = [v.strip() for v in parts]
                if any(not v or v == "?" for v in parts) or len(set(parts)) != len(parts):
                    raise ValueError("Invalid ambiguous state in %s / %s" % (name, column))
            parsed[name] = parts
        labels = sorted({v for parts in parsed.values() if parts for v in parts})
        if len(labels) < 2:
            raise ValueError("Each selected character needs at least two known states: " + column)
        dictionaries.append(labels)
        cells[column] = parsed
    size = config.rate_categories
    for labels in dictionaries:
        size *= len(labels)
    if size > 64:
        raise ValueError("At most 64 combined observed/hidden states are supported.")
    combinations = list(itertools.product(*dictionaries))
    possible = {n: list(itertools.product(*(cells[c][n] or dictionaries[i] for i,c in enumerate(config.columns)))) for n in names}
    present = set(v for values in possible.values() for v in values)
    if config.collapse:
        combinations = [v for v in combinations if v in present]
    labels = [v[0] if len(v)==1 else json.dumps(list(zip(config.columns, v)), ensure_ascii=False) for v in combinations]
    codes = ["_".join(str(dictionaries[i].index(v)+1) for i,v in enumerate(comb)) for comb in combinations]
    encoded = [[n] + ["?" if cells[c][n] is None else "&".join(str(dictionaries[i].index(v)+1) for v in cells[c][n])
                      for i,c in enumerate(config.columns)] for n in names]
    return dict(labels=labels, codes=codes, rows=encoded, columns=config.columns,
                observations={n:[combinations.index(v)+1 for v in possible[n]] for n in names},
                characters=dict(zip(config.columns,dictionaries)))
