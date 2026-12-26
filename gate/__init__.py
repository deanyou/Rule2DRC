from .interfaces import (
    SUPPORTED_TYPES,
    UNIT,
    build_interfaces,
    default_scenario_path,
    load_yaml,
    spec_owner,
)
from .screen import (
    CHECK_A,
    CHECK_B,
    CHECK_C,
    CHECK_D,
    CHECK_ORDER,
    D_BUDGET_FAILURE_KINDS,
    check_a_units,
    check_b_domain,
    check_c_joint,
    check_d_bounds,
    failing_checks,
    screen,
)

__all__ = [
    "CHECK_A",
    "CHECK_B",
    "CHECK_C",
    "CHECK_D",
    "CHECK_ORDER",
    "D_BUDGET_FAILURE_KINDS",
    "SUPPORTED_TYPES",
    "UNIT",
    "build_interfaces",
    "default_scenario_path",
    "describe_failure",
    "failing_checks",
    "format_block",
    "format_summary",
    "load_yaml",
    "run_gate",
    "screen",
    "spec_owner",
]


def _fmt(value):
    if value is None:
        return "-"
    if isinstance(value, float):
        return f"{value:g}"
    return str(value)


def describe_failure(check_name, failure):
    kind = failure.get("kind")
    node = failure.get("node")
    category = failure.get("category")
    if check_name == CHECK_A:
        return (f"field {failure.get('field')} of {node} has unit {failure.get('unit')!r}, "
                f"expected {failure.get('expected')!r}")
    if check_name == CHECK_B:
        missing = failure.get("missing_conditions")
        if missing:
            return (f"rule {category or node} ({failure.get('rule_type')}) lacks required conditions: "
                    + ", ".join(missing))
        return (f"rule {category or node} ({failure.get('rule_type')}) has unsatisfiable conditions on its own")
    if check_name == CHECK_C:
        if kind == "joint_unsat":
            categories = failure.get("conflicting_categories") or []
            text = "rules and scenario budgets cannot be satisfied together"
            if categories:
                text += " (conflicting categories: " + ", ".join(categories) + ")"
            return text
        if kind == "unknown_condition":
            return f"{node} condition {failure.get('condition')!r} references a field no node declares"
        if kind == "pitch_budget_orphan":
            return (f"pitch budget for layer {failure.get('layer')} has no matching width_min and "
                    f"spacing_self pair")
        if kind == "outer_budget_orphan":
            return f"outer-width budget for layer {failure.get('layer')} has no enclosure rule using it as host"
        if kind == "host_without_budget":
            return (f"enclosure {category or node} uses host layer {failure.get('other_layer')} "
                    f"which has no outer-width budget in the scenario")
        return failure.get("reason") or "joint composition check failed"
    if check_name == CHECK_D:
        if kind == "pitch_infeasible":
            return f"no feasible width and spacing pair on layer {failure.get('layer')}"
        if kind == "pitch_bound_unverified":
            return f"z3 did not prove the minimum pitch on layer {failure.get('layer')} is tight"
        if kind == "pitch_bound_mismatch":
            return (f"derived min pitch {_fmt(failure.get('min_pitch'))} um on layer {failure.get('layer')} "
                    f"differs from width_min + spacing_min = {_fmt(failure.get('expected'))} um")
        if kind == "pitch_budget_exceeded":
            if failure.get("min_pitch") is None:
                return (f"no feasible pitch fits the scenario pitch budget {_fmt(failure.get('budget'))} um "
                        f"on layer {failure.get('layer')}")
            return (f"minimum pitch {_fmt(failure.get('min_pitch'))} um on layer {failure.get('layer')} "
                    f"exceeds the scenario pitch budget {_fmt(failure.get('budget'))} um")
        if kind == "enclosure_axis_unconstrained":
            return (f"enclosure {category or node} is unconstrained on axis {failure.get('axis')}, "
                    f"the derived outer width is unbounded there")
        if kind == "outer_width_infeasible":
            return (f"no feasible outer width for {failure.get('inner')} in {failure.get('outer')} "
                    f"on axis {failure.get('axis')}")
        if kind == "outer_bound_unverified":
            return (f"z3 did not prove the minimum outer width for {failure.get('inner')} in "
                    f"{failure.get('outer')} is tight")
        if kind == "outer_bound_mismatch":
            return (f"derived min outer width {_fmt(failure.get('value'))} um for {failure.get('inner')} in "
                    f"{failure.get('outer')} differs from the expected {_fmt(failure.get('expected'))} um")
        if kind == "outer_budget_exceeded":
            if failure.get("min_outer_width") is None:
                return (f"no feasible outer width fits the scenario budget {_fmt(failure.get('budget'))} um "
                        f"for {failure.get('inner')} in {failure.get('outer')}")
            return (f"minimum outer width {_fmt(failure.get('min_outer_width'))} um for {failure.get('inner')} "
                    f"in {failure.get('outer')} exceeds the scenario budget {_fmt(failure.get('budget'))} um")
        return failure.get("reason") or "derived bound check failed"
    return failure.get("reason") or "check failed"


def run_gate(spec, scenario=None):
    interfaces = build_interfaces(spec, scenario)
    screened = screen(interfaces)
    checks = screened["checks"]
    d_failures = checks[CHECK_D].get("failures") or []
    d_budget_failures = [f for f in d_failures if f.get("kind") in D_BUDGET_FAILURE_KINDS]
    blocking_map = {
        CHECK_A: not checks[CHECK_A]["passed"],
        CHECK_B: not checks[CHECK_B]["passed"],
        CHECK_C: not checks[CHECK_C]["passed"],
        CHECK_D: bool(d_budget_failures),
    }
    out_checks = {}
    for name in CHECK_ORDER:
        item = dict(checks[name])
        item["blocking"] = blocking_map[name]
        item["reasons"] = [describe_failure(name, f) for f in (item.get("failures") or [])]
        out_checks[name] = item
    blocking_checks = [name for name in CHECK_ORDER if blocking_map[name]]
    informational_checks = [name for name in CHECK_ORDER
                            if not out_checks[name]["passed"] and not blocking_map[name]]
    conflicting = list(checks[CHECK_C].get("conflicting_categories") or [])
    reasons = []
    for name in CHECK_ORDER:
        for reason in out_checks[name]["reasons"]:
            reasons.append(f"{name}: {reason}")
    return {
        "spec": screened["spec"],
        "title": screened.get("title"),
        "scenario": screened.get("scenario"),
        "scenario_in_effect": bool((screened.get("scenario") or {}).get("in_effect")),
        "passed": screened["passed"],
        "blocked": bool(blocking_checks),
        "blocking_checks": blocking_checks,
        "informational_checks": informational_checks,
        "conflicting_categories": conflicting,
        "derived": checks[CHECK_D]["derived"],
        "checks": out_checks,
        "reasons": reasons,
        "unsupported_rules": checks[CHECK_B].get("unsupported") or [],
    }


def format_summary(result):
    lines = []
    for name in CHECK_ORDER:
        item = result["checks"][name]
        if item["passed"]:
            state = "PASS"
        elif item["blocking"]:
            state = "FAIL"
        else:
            state = "INFO"
        extra = ""
        if name == CHECK_C:
            extra = f" status={item.get('status')}"
        lines.append(f"  {name:<20} {state}{extra}")
    derived = result.get("derived") or {}
    for layer, entry in (derived.get("min_pitch") or {}).items():
        pitch = entry.get("min_pitch")
        pitch_text = f"{_fmt(pitch)} um" if pitch is not None else "infeasible"
        lines.append(
            f"  derived min_pitch[{layer}] = {pitch_text} "
            f"(width_min {_fmt(entry.get('width_min'))} + spacing_min {_fmt(entry.get('spacing_min'))}, "
            f"budget {_fmt(entry.get('budget'))}, within_budget={entry.get('within_budget')})"
        )
    for pair, entry in (derived.get("min_outer_width") or {}).items():
        for axis in ("x", "y"):
            axis_entry = (entry.get("axes") or {}).get(axis)
            if axis_entry is None:
                continue
            if axis_entry.get("numeric"):
                lines.append(
                    f"  derived min_outer_width[{pair}][{axis}] = {_fmt(axis_entry.get('value'))} um "
                    f"(budget {_fmt(axis_entry.get('budget'))}, within_budget={axis_entry.get('within_budget')})"
                )
            else:
                lines.append(f"  derived min_outer_width[{pair}][{axis}] = symbolic {axis_entry.get('form')}")
    return lines


def format_block(result):
    lines = []
    blocking = result.get("blocking_checks") or []
    lines.append("gate: BLOCKED by " + ", ".join(blocking))
    lines.append("gate: failing checks: " + ", ".join(blocking))
    for name in blocking:
        for reason in result["checks"][name]["reasons"]:
            lines.append(f"gate:   {name}: {reason}")
    conflicting = result.get("conflicting_categories") or []
    if conflicting:
        lines.append("gate: conflicting categories: " + ", ".join(conflicting))
    else:
        lines.append("gate: conflicting categories: none reported")
    informational = result.get("informational_checks") or []
    if informational:
        lines.append("gate: informational only (not blocking): " + ", ".join(informational))
    return lines
