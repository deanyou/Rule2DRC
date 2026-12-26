"""Pair the original decode and snapshot paths on identical verified repairs."""

import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gate import load_yaml
from gate.native import Worker
from gate.window import Window
from gate.automatic import automatic, export_verified
from scripts.mixed import nets


def benchmark(root, worker):
    import klayout.db as k

    spec = load_yaml(
        Path(__file__).resolve().parents[1] / "examples/sky130_repair.yaml"
    )
    samples = [[], []]
    with TemporaryDirectory() as folder:
        inp = Path(folder) / "in.gds"
        out = Path(folder) / "out.gds"
        for name in ("buf", "nand2"):
            ly = k.Layout()
            ly.read(str(root / name / f"sky130_fd_sc_hd__{name}_1.gds"))
            for shape in list(ly.top_cell().shapes(ly.layer(67, 44)).each()):
                if shape.bbox().bottom == 2635:
                    shape.transform(k.Trans(0, 135))
            ly.write(str(inp))
            w = Window(inp, spec, [-1000, -1000, 100000, 5000],snapshot=True)
            result = automatic(w, worker, steps=1, cap=4)
            if result["status"] != "accepted":
                raise ValueError(result)
            data = w._source
            for n in range(100):
                reports = []
                for mode in (n % 2, 1 - n % 2):
                    if mode:
                        w._source = data
                    else:
                        vars(w).pop("_source", None)
                    start = perf_counter_ns()
                    fresh = export_verified(inp, out, spec, w, result["moves"], worker)
                    samples[mode].append((perf_counter_ns() - start) / 1e6)
                    reports.append(nets(fresh))
                    out.unlink()
                if reports[0] != reports[1]:
                    raise ValueError("network mismatch")
    for label, values in zip(["decode", "snapshot"], samples):
        values.sort()
        print(label, values[99], values[197], values[-1])


if __name__ == "__main__":
    with Worker(os.environ["RECT_CHECK"]) as worker:
        benchmark(Path(os.environ["SKY130_CELLS"]), worker)
