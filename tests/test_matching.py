import os
import unittest
from gate.matching import replay, project
from gate.recognize import match
from gate.analog import AnalogWorker, solve


class Matching(unittest.TestCase):
    def setUp(self):
        devices = [
            ("nw", 2, 2, gate, [10, gate + 20], x, 0)
            for gate, x in zip([1, 2, 2, 1], [0, 8, 16, 24])
        ]
        devices.extend([("nw", 2, 2, 3, [3, 10], x, 0) for x in [-8, 32]])
        pairs, cc = match(devices)
        self.report = dict(devices=devices, pairs=pairs, centroids=cc)
        self.assertEqual(len(cc), 1)
        self.group = cc[0]

    def test_projection(self):
        self.assertEqual(replay(self.report, self.group, 1)["score"], (1, 1, 1))
        with self.assertRaises(ValueError):
            project(self.report, {}, 1)

    @unittest.skipUnless(os.getenv("ANALOG_SOLVER"), "build solver")
    def test_stream(self):
        with AnalogWorker(os.environ["ANALOG_SOLVER"]) as worker:
            pid = worker.proc.pid
            for _ in range(3):
                scene = project(self.report, self.group, 1)
                self.assertEqual(solve(scene, worker)["status"], "clean")
                scene["rules"].append(
                    dict(
                        type="tap",
                        ids=["0"],
                        net="bad",
                        layer="channel",
                        point=[0, 0],
                        max_distance=1,
                    )
                )
                self.assertEqual(solve(scene, worker)["status"], "unsat")
                replay(self.report, self.group, 1, worker)
                self.assertEqual(worker.proc.pid, pid)
        with self.assertRaises(RuntimeError):
            solve(scene, worker)
