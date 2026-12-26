from pathlib import Path

import yaml

UNIT = "um"
from rule_ir import CORE as SUPPORTED_TYPES, normalize, positive

REQUIRED_FIELDS = {
    "width_min": ("layer", "threshold"),
    "spacing_self": ("layer", "threshold"),
    "enclosed": ("layer", "other_layer", "threshold"),
    "separation": ("layer", "other_layer", "threshold"),
    "no_overlap": ("layer", "other_layer"),
}


def load_yaml(path):
    with open(path, "r", encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def spec_owner(spec):
    if not isinstance(spec, dict):
        return "spec"
    for key in ("id", "title"):
        value = spec.get(key)
        if value:
            return str(value)
    return "spec"


def threshold_of(rule):
    value = rule.get("threshold")
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def threshold_unit(rule):
    unit = rule.get("unit")
    if unit is None:
        return UNIT
    return str(unit)


def rule_object_name(rule, index, used):
    category = rule.get("category")
    base = "rule." + (str(category) if category else f"{rule.get('type', 'rule')}_{index}")
    name = base
    counter = 2
    while name in used:
        name = f"{base}.{counter}"
        counter += 1
    used.add(name)
    return name


def _threshold_field(rule, fallback):
    return f"t_rule_{rule['_index']}"


def _node(owner, name, kind, fields, bounds, conditions, meta):
    node = {
        "name": name,
        "owner": owner,
        "kind": kind,
        "scale": UNIT,
        "fields": fields,
        "bounds": bounds,
        "conditions": conditions,
    }
    node.update(meta)
    return node


def _rule_meta(rule, rtype, layer, other, threshold, unit):
    return {
        "rule_type": rtype,
        "layer": layer,
        "other_layer": other,
        "threshold": threshold,
        "threshold_unit": unit,
        "category": rule.get("category"),
        "text": rule.get("text"),
    }


def _width_min_node(rule, owner, name, unit):
    layer = rule["layer"]
    threshold = threshold_of(rule)
    tname = _threshold_field(rule, f"{layer}_{name}")
    width = "w_" + layer
    fields = {width: unit, tname: unit}
    bounds = {width: [0.0, None], tname: [threshold, threshold]}
    conditions = [
        f"{width} >= {tname}",
        f"{tname} > 0",
        f"{width} > 0",
    ]
    return _node(owner, name, "rule", fields, bounds, conditions,
                 _rule_meta(rule, "width_min", layer, None, threshold, unit))


def _spacing_self_node(rule, owner, name, unit):
    layer = rule["layer"]
    threshold = threshold_of(rule)
    tname = _threshold_field(rule, f"{layer}_{name}")
    space = "s_" + layer
    fields = {space: unit, tname: unit}
    bounds = {space: [0.0, None], tname: [threshold, threshold]}
    conditions = [
        f"{space} >= {tname}",
        f"{tname} > 0",
        f"{space} > 0",
    ]
    return _node(owner, name, "rule", fields, bounds, conditions,
                 _rule_meta(rule, "spacing_self", layer, None, threshold, unit))


def _enclosed_node(rule, owner, name, unit):
    inner = rule["layer"]
    outer = rule["other_layer"]
    threshold = threshold_of(rule)
    tname = _threshold_field(rule, f"{inner}_{outer}_{name}")
    w_inner = "w_" + inner
    w_outer = "w_" + outer
    e_x = f"e_x_{inner}_{outer}"
    e_y = f"e_y_{inner}_{outer}"
    fields = {w_inner: unit, w_outer: unit, e_x: unit, e_y: unit, tname: unit}
    bounds = {
        w_inner: [0.0, None],
        w_outer: [0.0, None],
        e_x: [0.0, None],
        e_y: [0.0, None],
        tname: [threshold, threshold],
    }
    conditions = [
        f"{e_x} >= {tname}",
        f"{e_y} >= {tname}",
        f"{w_outer} >= {w_inner} + 2*{e_x}",
        f"{w_outer} >= {w_inner} + 2*{e_y}",
        f"{tname} > 0",
        f"{w_inner} > 0",
        f"{w_outer} > 0",
    ]
    meta = _rule_meta(rule, "enclosed", inner, outer, threshold, unit)
    meta["enclosure_axes"] = ["x", "y"]
    return _node(owner, name, "rule", fields, bounds, conditions, meta)


def _separation_node(rule, owner, name, unit):
    layer = rule["layer"]
    other = rule["other_layer"]
    threshold = threshold_of(rule)
    tname = _threshold_field(rule, f"{layer}_{other}_{name}")
    sep = f"sep_{layer}_{other}"
    fields = {sep: unit, tname: unit}
    bounds = {sep: [0.0, None], tname: [threshold, threshold]}
    conditions = [
        f"{sep} >= {tname}",
        f"{tname} > 0",
        f"{sep} > 0",
    ]
    return _node(owner, name, "rule", fields, bounds, conditions,
                 _rule_meta(rule, "separation", layer, other, threshold, unit))


def _no_overlap_node(rule, owner, name, unit):
    layer = rule["layer"]
    other = rule["other_layer"]
    overlap = f"ov_{layer}_{other}"
    fields = {overlap: unit}
    bounds = {overlap: [0.0, 0.0]}
    conditions = [
        f"{overlap} <= 0",
        f"{overlap} >= 0",
    ]
    return _node(owner, name, "rule", fields, bounds, conditions,
                 _rule_meta(rule, "no_overlap", layer, other, None, unit))


def _unsupported_node(rule, owner, name, unit, reason):
    raw = rule.get("expression")
    if raw is None:
        raw = rule.get("expr")
    if raw is None:
        raw = rule.get("text")
    meta = _rule_meta(rule, str(rule.get("type")), rule.get("layer"), rule.get("other_layer"),
                      threshold_of(rule), unit)
    meta["unsupported"] = True
    meta["raw_expression"] = str(raw)
    meta["unsupported_reason"] = reason
    return _node(owner, name, "unsupported", {}, {}, [], meta)


def _missing_fields(rule, rtype):
    required = REQUIRED_FIELDS.get(rtype)
    if required is None:
        return []
    missing = [key for key in required if rule.get(key) is None]
    if "threshold" in required and "threshold" not in missing and threshold_of(rule) is None:
        missing.append("threshold")
    return missing


def _design_controls_node(scenario, owner):
    pitch = scenario.get("pitch_budgets") or {}
    outer = scenario.get("outer_width_budgets") or {}
    fields = {}
    bounds = {}
    conditions = []
    for layer in sorted(pitch):
        name = "pitch_" + layer
        value = float(pitch[layer])
        fields[name] = UNIT
        bounds[name] = [0.0, value]
        conditions.append(f"{name} > 0")
        conditions.append(f"w_{layer} + s_{layer} <= {name}")
    for layer in sorted(outer):
        name = "ow_" + layer
        value = float(outer[layer])
        fields[name] = UNIT
        bounds[name] = [0.0, value]
        conditions.append(f"{name} > 0")
        conditions.append(f"w_{layer} <= {name}")
    meta = {
        "rule_type": "design_controls",
        "layer": None,
        "other_layer": None,
        "threshold": None,
        "threshold_unit": UNIT,
        "category": "SCENARIO_BUDGET",
        "text": scenario.get("note"),
        "kind_note": "scenario assumptions, not foundry rules",
        "scenario_in_effect": bool(pitch or outer),
        "pitch_budgets": {k: float(v) for k, v in pitch.items()},
        "outer_width_budgets": {k: float(v) for k, v in outer.items()},
    }
    return _node(owner, "design_controls", "design_controls", fields, bounds, conditions, meta)


def build_interfaces(spec, scenario=None):
    spec = normalize(spec)
    owner = spec_owner(spec)
    if scenario is None:
        scenario = {}
    if not isinstance(scenario, dict):
        raise ValueError("invalid scenario")
    for key in ("pitch_budgets", "outer_width_budgets"):
        budgets = scenario.get(key, {})
        if not isinstance(budgets, dict):
            raise ValueError(f"invalid {key}")
        for layer, value in budgets.items():
            if layer not in spec["layers"]:
                raise ValueError(f"unknown budget layer {layer}")
            positive(value, key)
    nodes = {}
    used = set()
    for index, rule in enumerate(spec.get("rules") or []):
        rtype = rule.get("type")
        rule = dict(rule, _index=index)
        name = rule_object_name(rule, index, used)
        unit = threshold_unit(rule)
        missing = _missing_fields(rule, rtype)
        if rtype not in SUPPORTED_TYPES:
            node = _unsupported_node(
                rule, owner, name, unit,
                f"rule type {rtype} has no declared interface semantics; no meaning was invented",
            )
        elif missing:
            node = _unsupported_node(
                rule, owner, name, unit,
                "rule lacks the fields an interface needs: " + ", ".join(missing),
            )
        elif rtype == "width_min":
            node = _width_min_node(rule, owner, name, unit)
        elif rtype == "spacing_self":
            node = _spacing_self_node(rule, owner, name, unit)
        elif rtype == "enclosed":
            node = _enclosed_node(rule, owner, name, unit)
        elif rtype == "separation":
            node = _separation_node(rule, owner, name, unit)
        else:
            node = _no_overlap_node(rule, owner, name, unit)
        nodes[f"{owner}:{name}"] = node
    nodes[f"{owner}:design_controls"] = _design_controls_node(scenario, owner)
    return {
        "grid_nm": spec["grid_nm"],
        "spec": owner,
        "title": spec.get("title"),
        "scenario": {
            "kind": scenario.get("kind", "scenario_assumptions"),
            "note": scenario.get("note"),
            "in_effect": bool(scenario.get("pitch_budgets") or scenario.get("outer_width_budgets")),
            "pitch_budgets": {k: float(v) for k, v in (scenario.get("pitch_budgets") or {}).items()},
            "outer_width_budgets": {k: float(v) for k, v in (scenario.get("outer_width_budgets") or {}).items()},
        },
        "nodes": nodes,
    }


def default_scenario_path(spec_path):
    path = Path(spec_path)
    return path.parent / (path.stem + ".scenario.yaml")
