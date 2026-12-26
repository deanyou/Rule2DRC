"""Replay pinned external GDS inputs without changing the source layouts."""

from pathlib import Path
import hashlib, json, os, sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gate.recognize import recognize
from gate.matching import replay
from gate.analog import AnalogWorker

inputs = {
    "ota": "c1299abe2938dd27010cc0ae027ee2a91f021c3fd64dbe7a7f1d9adc2c4bfdcb",
    "bgr": "311c0f14cdd85aa5255018c590cbe755e31fd1ac81e04895d6302fea2146aae9",
    "cmp": "d0429411c86339ceb51a4f4d8496d9a6830647cecaff7c6817b1b958f49f00c0",
}

if __name__ == "__main__":
    with AnalogWorker(os.environ["ANALOG_SOLVER"]) as worker:
        for name, digest in inputs.items():
            path = Path(sys.argv[1]) / (name + ".gds")
            if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                raise ValueError(name)
            report = recognize(path)
            summary = {
                k: len(v) if isinstance(v, list) else v for k, v in report.items()
            }
            results = []
            for group in report["centroids"] + report["pairs"]:
                try:
                    result = replay(report, group, 5, worker)
                    results.append(dict(group=group, score=result["score"]))
                except ValueError as exc:
                    results.append(dict(group=group, error=str(exc)))
            print(json.dumps(dict(name=name, summary=summary, results=results)))
