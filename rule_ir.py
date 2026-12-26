"""Shared, solver-independent validation and grid normalization."""
from fractions import Fraction
import math
import re

CORE = ("width_min", "spacing_self", "enclosed", "separation", "no_overlap")
LEGACY = ("width_max", "spacing", "inside", "overlap", "extension", "expression")


def positive(value, field):
    if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
        raise ValueError(f"{field} must be a finite positive number")
    return Fraction(str(value))


def normalize(spec, *, legacy=False):
    if not isinstance(spec, dict):
        raise ValueError("expected spec mapping")
    layers = spec.get("layers")
    if not isinstance(layers, dict) or not layers:
        raise ValueError("missing layers")
    seen = set()
    for name, pair in layers.items():
        if (not isinstance(name, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", name)
                or name.lower() in seen or not isinstance(pair, list) or len(pair) != 2
                or any(type(v) is not int or not 0 <= v <= 65535 for v in pair)):
            raise ValueError(f"invalid or ambiguous layer {name}")
        seen.add(name.lower())
    dbu = positive(spec.get("dbu_nm", 1), "dbu_nm")
    grid = positive(spec.get("grid_nm", float(dbu)), "grid_nm")
    if grid % dbu:
        raise ValueError("grid_nm must be an integer multiple of dbu_nm")
    rules = spec.get("rules")
    if not isinstance(rules, list) or not rules:
        raise ValueError("expected nonempty rules list")
    result = []
    for i, raw in enumerate(rules):
        if not isinstance(raw, dict):
            raise ValueError(f"rules[{i}] must be a mapping")
        rule = raw.copy()
        kind = rule.get("type")
        if kind not in CORE and not (legacy and kind in LEGACY):
            raise ValueError(f"rules[{i}] unsupported type {kind!r}")
        if rule.get("unit", "um") != "um":
            raise ValueError(f"rules[{i}] expected um")
        if kind == "expression":
            if not isinstance(rule.get("expression"), str) or not rule["expression"].strip():
                raise ValueError("missing expression")
        else:
            fields = ["layer"]
            if kind not in ("width_min", "width_max", "spacing_self"):
                fields.append("other_layer")
            for field in fields:
                if not isinstance(rule.get(field), str) or rule[field] not in layers:
                    raise ValueError(f"rules[{i}] missing or undefined {field}")
        if kind not in ("no_overlap", "inside", "overlap", "expression"):
            if "threshold" in rule and "value" in rule:
                raise ValueError("ambiguous threshold and value")
            amount = positive(rule.pop("value", rule.get("threshold")), f"rules[{i}].threshold")
            steps = amount * 1000 / grid
            count = math.floor(steps) if kind == "width_max" else math.ceil(steps)
            if not count:
                raise ValueError("maximum below one grid step")
            rule["threshold"] = float(count * grid / 1000)
        result.append(rule)
    return dict(spec, rules=result, grid_nm=float(grid), dbu_nm=float(dbu))


def compile_ir(spec):
    """One row per source rule. Categories are labels, not unique keys."""
    spec = normalize(spec)
    dbu = Fraction(str(spec["dbu_nm"]))
    grid = Fraction(str(spec["grid_nm"]))
    rows = []
    for index, rule in enumerate(spec["rules"]):
        kind = rule["type"]
        row = {"index": index, "type": kind, "layer": rule["layer"],
               "category": rule.get("category", ""), "other_layer": rule.get("other_layer")}
        if kind != "no_overlap":
            units = Fraction(str(rule["threshold"])) * 1000 / dbu
            if units.denominator != 1:
                raise ValueError("threshold lost precision in DBU conversion")
            row["minimum_dbu"] = int(units)
        rows.append(row)
    return {"schema": "rule2drc.v1", "dbu_nm": spec["dbu_nm"],
            "grid_dbu": int(grid / dbu), "layers": spec["layers"], "rules": rows}


def coverage(spec):
    rows = spec.get("rules") if isinstance(spec, dict) else None
    if not isinstance(rows, list):
        rows = []
    details = []
    for index, rule in enumerate(rows):
        try:
            normalize(dict(spec, rules=[rule]))
            status = "supported"
        except (ValueError, OverflowError):
            kind = rule.get("type") if isinstance(rule, dict) else None
            status = "unsupported" if isinstance(kind, str) and kind not in CORE else "invalid"
        details.append({"index": index, "status": status})
    return {"total": len(rows), "supported": sum(r["status"] == "supported" for r in details),
            "rules": details}
