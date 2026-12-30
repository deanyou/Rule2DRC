import ast
from fractions import Fraction

import z3

from .interfaces import UNIT

CHECK_A = "A_unit_dimensions"
CHECK_B = "B_rule_domain"
CHECK_C = "C_joint_composition"
CHECK_D = "D_derived_bounds"

CHECK_ORDER = (CHECK_A, CHECK_B, CHECK_C, CHECK_D)

D_BUDGET_FAILURE_KINDS = ("pitch_budget_exceeded", "outer_budget_exceeded")


def required_conditions(node):
    rtype = node.get("rule_type")
    layer = node.get("layer")
    other = node.get("other_layer")
    tname = _threshold_name(node)
    if rtype == "width_min":
        width = "w_" + layer
        return [f"{width} >= {tname}", f"{tname} > 0", f"{width} > 0"]
    if rtype == "spacing_self":
        space = "s_" + layer
        return [f"{space} >= {tname}", f"{tname} > 0", f"{space} > 0"]
    if rtype == "enclosed":
        e_x = f"e_x_{layer}_{other}"
        e_y = f"e_y_{layer}_{other}"
        w_inner = "w_" + layer
        w_outer = "w_" + other
        return [
            f"{e_x} >= {tname}",
            f"{e_y} >= {tname}",
            f"{w_outer} >= {w_inner} + 2*{e_x}",
            f"{w_outer} >= {w_inner} + 2*{e_y}",
            f"{tname} > 0",
            f"{w_inner} > 0",
            f"{w_outer} > 0",
        ]
    if rtype == "separation":
        sep = f"sep_{layer}_{other}"
        return [f"{sep} >= {tname}", f"{tname} > 0", f"{sep} > 0"]
    if rtype == "no_overlap":
        overlap = f"ov_{layer}_{other}"
        return [f"{overlap} <= 0", f"{overlap} >= 0"]
    return []


def _threshold_name(node):
    for field in node.get("fields", {}):
        if field.startswith("t_"):
            return field
    category = node.get("category")
    if category:
        return "t_" + str(category)
    return "t_unknown"


def build_env(interfaces):
    env = {}
    for node in interfaces["nodes"].values():
        for field in node.get("fields", {}):
            if field not in env:
                env[field] = z3.Int(field) * z3.RealVal(str(interfaces["grid_nm"])) / 1000
    return env


def _to_z3(node, env):
    if isinstance(node, ast.Expression):
        return _to_z3(node.body, env)
    if isinstance(node, ast.Name):
        if node.id not in env:
            raise KeyError(node.id)
        return env[node.id]
    if isinstance(node, ast.Constant):
        return z3.RealVal(str(node.value))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -_to_z3(node.operand, env)
    if isinstance(node, ast.BinOp):
        left = _to_z3(node.left, env)
        right = _to_z3(node.right, env)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            return left / right
    if isinstance(node, ast.Compare):
        if len(node.ops) != 1:
            raise ValueError("chained comparison is not supported")
        left = _to_z3(node.left, env)
        right = _to_z3(node.comparators[0], env)
        op = node.ops[0]
        if isinstance(op, ast.GtE):
            return left >= right
        if isinstance(op, ast.LtE):
            return left <= right
        if isinstance(op, ast.Gt):
            return left > right
        if isinstance(op, ast.Lt):
            return left < right
        if isinstance(op, ast.Eq):
            return left == right
    raise ValueError(f"unsupported expression node {ast.dump(node)}")


def parse_condition(text, env):
    return _to_z3(ast.parse(text, mode="eval"), env)


def bounds_assertions(node, env):
    out = []
    for field, span in (node.get("bounds") or {}).items():
        if field not in env:
            continue
        if span is None:
            continue
        low, high = span[0], span[1]
        if low is not None:
            out.append(env[field] >= z3.RealVal(str(low)))
        if high is not None:
            out.append(env[field] <= z3.RealVal(str(high)))
    return out


def condition_assertions(node, env):
    out = []
    for text in node.get("conditions") or []:
        out.append(parse_condition(text, env))
    return out


def _rule_nodes(interfaces):
    return [n for n in interfaces["nodes"].values() if n.get("kind") == "rule"]


def _controls_node(interfaces):
    for node in interfaces["nodes"].values():
        if node.get("kind") == "design_controls":
            return node
    return None


def check_a_units(interfaces):
    failures = []
    for key, node in interfaces["nodes"].items():
        for field, unit in (node.get("fields") or {}).items():
            if unit != UNIT:
                failures.append({
                    "node": key,
                    "field": field,
                    "unit": unit,
                    "expected": UNIT,
                    "reason": "dimension mismatch: field unit is not um",
                })
    return {"name": CHECK_A, "passed": not failures, "failures": failures}


def check_b_domain(interfaces):
    env = build_env(interfaces)
    failures = []
    unsupported = []
    for key, node in interfaces["nodes"].items():
        if node.get("kind") == "design_controls":
            continue
        if node.get("unsupported"):
            unsupported.append({
                "node": key,
                "rule_type": node.get("rule_type"),
                "raw_expression": node.get("raw_expression"),
                "reason": node.get("unsupported_reason"),
            })
            continue
        needed = required_conditions(node)
        present = [c.strip() for c in (node.get("conditions") or [])]
        missing = [c for c in needed if c not in present]
        extra = [c for c in present if c not in needed]
        if missing:
            failures.append({
                "node": key,
                "category": node.get("category"),
                "rule_type": node.get("rule_type"),
                "reason": "required condition set for this rule type is incomplete",
                "missing_conditions": missing,
                "extra_conditions": extra,
            })
            continue
        solver = z3.Solver()
        solver.add(bounds_assertions(node, env))
        solver.add(condition_assertions(node, env))
        if solver.check() != z3.sat:
            failures.append({
                "node": key,
                "category": node.get("category"),
                "rule_type": node.get("rule_type"),
                "reason": "rule conditions alone are unsatisfiable",
                "conditions": present,
            })
    return {
        "name": CHECK_B,
        "passed": not failures,
        "failures": failures,
        "unsupported": unsupported,
    }


def _composition_attachments(interfaces):
    controls = _controls_node(interfaces) or {}
    if not controls.get("scenario_in_effect"):
        return []
    failures = []
    rules = _rule_nodes(interfaces)
    widths = {n["layer"] for n in rules if n.get("rule_type") == "width_min"}
    spacings = {n["layer"] for n in rules if n.get("rule_type") == "spacing_self"}
    enclosures = [n for n in rules if n.get("rule_type") == "enclosed"]
    pitch = controls.get("pitch_budgets") or {}
    outer = controls.get("outer_width_budgets") or {}
    for layer in sorted(pitch):
        if layer not in widths or layer not in spacings:
            failures.append({
                "kind": "pitch_budget_orphan",
                "layer": layer,
                "reason": "pitch budget needs both a width_min rule and a spacing_self rule on the layer",
                "has_width_min": layer in widths,
                "has_spacing_self": layer in spacings,
            })
    hosts = {n["other_layer"] for n in enclosures}
    for layer in sorted(outer):
        if layer not in hosts:
            failures.append({
                "kind": "outer_budget_orphan",
                "layer": layer,
                "reason": "outer-width budget has no enclosure rule that uses this layer as the host",
            })
    for node in enclosures:
        if node["other_layer"] not in outer:
            failures.append({
                "kind": "host_without_budget",
                "node": f"{node['owner']}:{node['name']}",
                "category": node.get("category"),
                "layer": node.get("layer"),
                "other_layer": node.get("other_layer"),
                "reason": "enclosure host layer has no outer-width budget in the scenario file",
            })
    return failures


def _necessary_groups(groups):
    necessary = []
    for group in groups:
        solver = z3.Solver()
        for other in groups:
            if other["key"] == group["key"]:
                continue
            for assertion in other["assertions"]:
                solver.add(assertion)
        if solver.check() == z3.sat:
            necessary.append(group)
    return necessary


def check_c_joint(interfaces):
    env = build_env(interfaces)
    solver = z3.Solver()
    labels = []
    unknown = []
    groups = []
    for key, node in interfaces["nodes"].items():
        label = f"{node.get('kind')}:{node.get('name')}"
        if node.get("kind") == "design_controls":
            label = f"scenario:{node.get('owner')}"
        assertions = list(bounds_assertions(node, env))
        for text in node.get("conditions") or []:
            try:
                assertions.append(parse_condition(text, env))
            except (KeyError, ValueError, SyntaxError) as exc:
                unknown.append({"node": key, "condition": text, "error": str(exc)})
                continue
        if not assertions:
            continue
        active = z3.Bool("act_" + key.replace(":", "_").replace(".", "_"))
        solver.add(z3.Implies(active, z3.And(*assertions)))
        solver.assert_and_track(active, label)
        labels.append(label)
        groups.append({"key": key, "label": label, "category": node.get("category"), "assertions": assertions})
    status = solver.check()
    result = {
        "name": CHECK_C,
        "status": "sat" if status == z3.sat else ("unsat" if status == z3.unsat else "unknown"),
        "passed": status == z3.sat,
        "assertion_labels": labels,
        "unknown_conditions": unknown,
        "conflicting_categories": [],
        "unsat_core": [],
        "attachment_failures": [],
        "failures": [],
    }
    if status == z3.unsat:
        core = [str(item) for item in solver.unsat_core()]
        result["unsat_core"] = core
        label_to_category = {}
        for node in interfaces["nodes"].values():
            label_to_category[f"{node.get('kind')}:{node.get('name')}"] = node.get("category")
            label_to_category[f"scenario:{node.get('owner')}"] = "SCENARIO_BUDGET"
        categories = []
        for item in core:
            categories.append(label_to_category.get(item, item))
        necessary = _necessary_groups(groups)
        result["necessary_groups"] = [
            {"node": item["key"], "label": item["label"], "category": item["category"]} for item in necessary
        ]
        for item in necessary:
            categories.append(item["category"] or item["label"])
        result["conflicting_categories"] = sorted(set(categories))
        result["passed"] = False
        result["failures"].append({
            "kind": "joint_unsat",
            "reason": "rules and scenario budgets cannot be satisfied together",
            "conflicting_categories": result["conflicting_categories"],
        })
    attachments = _composition_attachments(interfaces)
    result["attachment_failures"] = attachments
    result["failures"].extend(attachments)
    for item in unknown:
        result["failures"].append({
            "kind": "unknown_condition",
            "node": item["node"],
            "condition": item["condition"],
            "reason": "condition references a field that no node declares",
        })
    if attachments or unknown:
        result["passed"] = False
    return result


def _numeric_value(model, expression):
    value = model.eval(expression, model_completion=True)
    try:
        return float(z3.simplify(value).as_fraction())
    except Exception:
        try:
            return float(value)
        except Exception:
            return None


def _minimize(env, constraints, objective):
    optimizer = z3.Optimize()
    for assertion in constraints:
        optimizer.add(assertion)
    optimizer.minimize(objective)
    if optimizer.check() != z3.sat:
        return None, None
    model = optimizer.model()
    return model, _numeric_value(model, objective)


def _exact(value):
    return Fraction(str(value))


def _below_is_unsat(env, constraints, objective, bound):
    solver = z3.Solver()
    for assertion in constraints:
        solver.add(assertion)
    solver.add(objective < z3.RealVal(str(bound)))
    return solver.check() == z3.unsat


def check_d_bounds(interfaces):
    env = build_env(interfaces)
    rules = _rule_nodes(interfaces)
    constraints = []
    for node in interfaces["nodes"].values():
        constraints.extend(bounds_assertions(node, env))
        for text in node.get("conditions") or []:
            try:
                constraints.append(parse_condition(text, env))
            except (KeyError, ValueError, SyntaxError):
                continue
    failures = []
    derived = {"min_pitch": {}, "min_outer_width": {}}
    widths = {n["layer"]: n for n in rules if n.get("rule_type") == "width_min"}
    spacings = {n["layer"]: n for n in rules if n.get("rule_type") == "spacing_self"}
    controls = _controls_node(interfaces) or {}
    pitch_budget = controls.get("pitch_budgets") or {}
    outer_budget = controls.get("outer_width_budgets") or {}
    for layer in sorted(set(widths) & set(spacings)):
        width_node = widths[layer]
        spacing_node = spacings[layer]
        w_min = width_node.get("threshold")
        s_min = spacing_node.get("threshold")
        expected_exact = _exact(w_min) + _exact(s_min)
        expected = float(expected_exact)
        entry = {
            "layer": layer,
            "width_min": float(w_min),
            "spacing_min": float(s_min),
            "expected": round(expected, 9),
            "budget": pitch_budget.get(layer),
            "numeric": True,
        }
        objective = env["w_" + layer] + env["s_" + layer]
        model, value = _minimize(env, constraints, objective)
        if model is None:
            entry["feasible"] = False
            entry["min_pitch"] = None
            failures.append({
                "kind": "pitch_infeasible",
                "layer": layer,
                "reason": "no feasible width and spacing pair satisfies the joint composition",
            })
        else:
            entry["feasible"] = True
            entry["min_pitch"] = round(value, 9)
            entry["verified"] = bool(_below_is_unsat(env, constraints, objective, expected_exact))
            if not entry["verified"]:
                failures.append({
                    "kind": "pitch_bound_unverified",
                    "layer": layer,
                    "reason": "z3 did not prove that a smaller pitch than width_min + spacing_min is infeasible",
                })
            if abs(value - expected) > 1e-9:
                failures.append({
                    "kind": "pitch_bound_mismatch",
                    "layer": layer,
                    "min_pitch": round(value, 9),
                    "expected": round(expected, 9),
                })
        if layer in pitch_budget:
            budget = float(pitch_budget[layer])
            entry["budget"] = budget
            entry["within_budget"] = entry["min_pitch"] is not None and entry["min_pitch"] <= budget + 1e-9
            if not entry["within_budget"]:
                failures.append({
                    "kind": "pitch_budget_exceeded",
                    "layer": layer,
                    "min_pitch": entry["min_pitch"],
                    "budget": budget,
                    "reason": "minimum feasible pitch does not fit the scenario pitch budget",
                })
        derived["min_pitch"][layer] = entry
    for node in rules:
        if node.get("rule_type") != "enclosed":
            continue
        inner = node["layer"]
        outer = node["other_layer"]
        threshold = float(node["threshold"])
        present = [c.strip() for c in (node.get("conditions") or [])]
        needed = required_conditions(node)
        e_x = f"e_x_{inner}_{outer}"
        e_y = f"e_y_{inner}_{outer}"
        axes = {}
        for axis, e_name in (("x", e_x), ("y", e_y)):
            guard = f"{e_name} >= {_threshold_name(node)}"
            constrained = guard in present
            axes[axis] = constrained
            if not constrained:
                failures.append({
                    "kind": "enclosure_axis_unconstrained",
                    "node": f"{node['owner']}:{node['name']}",
                    "category": node.get("category"),
                    "axis": axis,
                    "reason": "enclosure is not constrained on this axis, so the derived outer width is unbounded there",
                })
        inner_width = widths.get(inner)
        entry = {
            "inner": inner,
            "outer": outer,
            "threshold": threshold,
            "axes_constrained": [axis for axis in ("x", "y") if axes[axis]],
            "axes": {},
        }
        for axis, e_name, constrained in (("x", e_x, axes["x"]), ("y", e_y, axes["y"])):
            axis_entry = {"constrained": constrained}
            if inner_width is None:
                axis_entry["value"] = None
                axis_entry["form"] = f"w_{inner} + 2*{e_name}"
                axis_entry["numeric"] = False
                axis_entry["reason"] = "inner layer has no width_min rule, so the outer width stays symbolic"
            elif not constrained:
                axis_entry["value"] = None
                axis_entry["form"] = f"w_{inner} + 2*{e_name} (unbounded on this axis)"
                axis_entry["numeric"] = False
                axis_entry["reason"] = "axis constraint is missing, so no number can be derived"
            else:
                expected_exact = _exact(inner_width["threshold"]) + 2 * _exact(node["threshold"])
                expected = float(expected_exact)
                objective = env["w_" + outer]
                model, value = _minimize(env, constraints, objective)
                axis_entry["expected"] = round(expected, 9)
                if model is None:
                    axis_entry["value"] = None
                    axis_entry["numeric"] = False
                    axis_entry["reason"] = "no feasible outer width under the joint composition"
                    failures.append({
                        "kind": "outer_width_infeasible",
                        "inner": inner,
                        "outer": outer,
                        "axis": axis,
                        "reason": "no feasible outer width under the joint composition",
                    })
                else:
                    axis_entry["value"] = round(value, 9)
                    axis_entry["numeric"] = True
                    axis_entry["verified"] = bool(_below_is_unsat(env, constraints, objective, expected_exact))
                    if not axis_entry["verified"]:
                        failures.append({
                            "kind": "outer_bound_unverified",
                            "inner": inner,
                            "outer": outer,
                            "axis": axis,
                            "reason": "z3 did not prove that a smaller outer width is infeasible",
                        })
                    if abs(value - expected) > 1e-9:
                        failures.append({
                            "kind": "outer_bound_mismatch",
                            "inner": inner,
                            "outer": outer,
                            "axis": axis,
                            "value": round(value, 9),
                            "expected": round(expected, 9),
                        })
            if axis == "x" and axis_entry.get("value") is not None:
                if outer in outer_budget:
                    budget = float(outer_budget[outer])
                    axis_entry["budget"] = budget
                    axis_entry["within_budget"] = axis_entry["value"] <= budget + 1e-9
                    if not axis_entry["within_budget"]:
                        failures.append({
                            "kind": "outer_budget_exceeded",
                            "inner": inner,
                            "outer": outer,
                            "min_outer_width": axis_entry["value"],
                            "budget": budget,
                            "reason": "minimum feasible outer width does not fit the scenario outer-width budget",
                        })
            entry["axes"][axis] = axis_entry
        entry["missing_conditions"] = [c for c in needed if c not in present]
        derived["min_outer_width"][f"{inner}_in_{outer}"] = entry
    return {"name": CHECK_D, "passed": not failures, "failures": failures, "derived": derived}


def screen(interfaces):
    checks = {
        CHECK_A: check_a_units(interfaces),
        CHECK_B: check_b_domain(interfaces),
        CHECK_C: check_c_joint(interfaces),
        CHECK_D: check_d_bounds(interfaces),
    }
    passed = all(item["passed"] for item in checks.values())
    return {
        "spec": interfaces["spec"],
        "title": interfaces.get("title"),
        "scenario": interfaces.get("scenario"),
        "passed": passed,
        "checks": checks,
    }


def failing_checks(screen_result):
    return [name for name, item in screen_result["checks"].items() if not item["passed"]]
