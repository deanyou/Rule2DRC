import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
SPEC2DRC = ROOT / "scripts" / "spec2drc.py"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
EXAMPLES = ROOT / "examples"


def build_env():
    env = dict(os.environ)
    parts = []
    z3_path = os.environ.get("GATE_Z3_PATH")
    if z3_path:
        parts.append(os.path.expanduser(z3_path))
    if env.get("PYTHONPATH"):
        parts.append(env["PYTHONPATH"])
    if parts:
        env["PYTHONPATH"] = os.pathsep.join(parts)
    return env


def run_spec(args, cwd=ROOT):
    return subprocess.run(
        [sys.executable, str(SPEC2DRC)] + [str(a) for a in args],
        cwd=str(cwd),
        env=build_env(),
        capture_output=True,
        text=True,
    )


def combined(proc):
    return (proc.stdout or "") + (proc.stderr or "")


def load_spec(path):
    with open(path, "r", encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def dump_spec(spec, path):
    with open(path, "w", encoding="utf-8") as handle:
        yaml.safe_dump(spec, handle, sort_keys=False)


def set_width_min(spec, value):
    for rule in spec.get("rules") or []:
        if rule.get("type") == "width_min":
            rule["threshold"] = value
    return spec


CASES = []


def case(fn):
    CASES.append(fn)
    return fn


@case
def sky130_matches_baseline(tmp):
    out = tmp / "sky130.drc"
    proc = run_spec([EXAMPLES / "sky130_m1_rules.yaml", "-o", out])
    check(proc.returncode == 0, f"exit code was {proc.returncode}", proc)
    check(out.is_file(), "output file was not written", proc)
    check(
        out.read_bytes() == (FIXTURES / "sky130_m1_rules.drc").read_bytes(),
        "generated sky130 DRC differs from tests/fixtures/sky130_m1_rules.drc",
        proc,
    )
    check("A_unit_dimensions" in combined(proc), "gate summary missing check A", proc)


@case
def analog_matches_baseline(tmp):
    out = tmp / "analog.drc"
    proc = run_spec([EXAMPLES / "analog_comprehensive_spec.yaml", "-o", out])
    check(proc.returncode == 0, f"exit code was {proc.returncode}", proc)
    check(out.is_file(), "output file was not written", proc)
    check(
        out.read_bytes() == (FIXTURES / "analog_comprehensive_spec.drc").read_bytes(),
        "generated analog DRC differs from tests/fixtures/analog_comprehensive_spec.drc",
        proc,
    )


@case
def inflated_spec_is_blocked(tmp):
    spec = set_width_min(load_spec(EXAMPLES / "sky130_m1_rules.yaml"), 0.35)
    spec_path = tmp / "inflated.yaml"
    dump_spec(spec, spec_path)
    shutil.copy(EXAMPLES / "sky130_m1_rules.scenario.yaml", tmp / "inflated.scenario.yaml")
    out = tmp / "inflated.drc"
    out.write_text("stale output that must not survive a blocked run\n")
    proc = run_spec([spec_path, "-o", out])
    check(proc.returncode == 2, f"exit code was {proc.returncode}, expected 2", proc)
    check(not out.exists(), "stale output file survived the blocked run", proc)
    check("M1_MIN_WIDTH" in combined(proc), "message does not name M1_MIN_WIDTH", proc)
    check("BLOCKED" in combined(proc), "message does not say the gate blocked", proc)


@case
def zero_threshold_is_blocked_by_check_b(tmp):
    spec = set_width_min(load_spec(EXAMPLES / "sky130_m1_rules.yaml"), 0.0)
    spec_path = tmp / "zero.yaml"
    dump_spec(spec, spec_path)
    out = tmp / "zero.drc"
    proc = run_spec([spec_path, "-o", out])
    check(proc.returncode == 2, f"exit code was {proc.returncode}, expected 2", proc)
    check("B_rule_domain" in combined(proc), "check B did not report the failure", proc)
    check(not out.exists(), "output file was written for a blocked run", proc)


@case
def no_gate_generates(tmp):
    spec = set_width_min(load_spec(EXAMPLES / "sky130_m1_rules.yaml"), 0.35)
    spec_path = tmp / "inflated_nogate.yaml"
    dump_spec(spec, spec_path)
    shutil.copy(EXAMPLES / "sky130_m1_rules.scenario.yaml", tmp / "inflated_nogate.scenario.yaml")
    out = tmp / "nogate.drc"
    proc = run_spec([spec_path, "-o", out, "--no-gate"])
    check(proc.returncode == 0, f"exit code was {proc.returncode}, expected 0", proc)
    check(out.is_file(), "output file was not written with --no-gate", proc)
    check("0.35" in out.read_text(encoding="utf-8"), "generated DRC does not use the inflated threshold", proc)
    check("skipped" in combined(proc), "message does not say the gate was skipped", proc)


@case
def gate_only_writes_nothing(tmp):
    out = tmp / "gateonly.drc"
    proc = run_spec([EXAMPLES / "sky130_m1_rules.yaml", "-o", out, "--gate-only"])
    check(proc.returncode == 0, f"exit code was {proc.returncode}, expected 0", proc)
    check(not out.exists(), "--gate-only wrote an output file", proc)
    check("PASS" in combined(proc), "gate summary does not report a pass", proc)


@case
def missing_z3_fails_closed(tmp):
    env = build_env()
    env.pop("PYTHONPATH", None)
    env.pop("GATE_Z3_PATH", None)
    probe = subprocess.run([sys.executable, "-c", "import z3"], env=env, capture_output=True, text=True)
    if probe.returncode == 0:
        print("     (skipped: z3 is importable in a clean environment)")
        return
    proc = subprocess.run(
        [sys.executable, str(SPEC2DRC), str(EXAMPLES / "sky130_m1_rules.yaml")],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
    )
    check(proc.returncode == 3, f"exit code was {proc.returncode}, expected 3", proc)
    check("z3" in combined(proc), "message does not mention z3", proc)


def check(condition, message, proc=None):
    if not condition:
        raise AssertionError(message + ("\n--- process output ---\n" + combined(proc) if proc else ""))


def main():
    failures = []
    with tempfile.TemporaryDirectory(prefix="rule2drc-gate-") as workdir:
        tmp = Path(workdir)
        for fn in CASES:
            try:
                fn(tmp)
                print(f"PASS {fn.__name__}")
            except Exception as exc:
                failures.append((fn.__name__, str(exc)))
                print(f"FAIL {fn.__name__}: {exc}")
    if failures:
        print("")
        print(f"{len(failures)} of {len(CASES)} cases failed")
        return 1
    print("")
    print(f"all {len(CASES)} cases passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
