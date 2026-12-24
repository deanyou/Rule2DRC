"""Strict batch comparison with the floorplan-core bridge."""
import subprocess

from .joint import violations


def compare(binary, bounds, scenes):
    rows = []
    expected = []
    for boxes in scenes:
        failed = violations(bounds, boxes)
        for rule, ids in bounds:
            coords = [n for i in ids for n in boxes[i]]
            rows.append(" ".join(map(str, [rule["type"], rule.get("minimum_dbu", 0), *coords])))
            expected.append("0" if (rule["index"], *ids) in failed else "1")
    if not rows:
        raise ValueError("empty comparison")
    if isinstance(binary, Worker):
        binary.verify(rows, expected)
        return len(rows)
    proc = subprocess.run([binary], input="\n".join(rows)+"\n", capture_output=True,
                          check=True, text=True, timeout=30)
    if proc.stdout.splitlines() != expected:
        raise RuntimeError("floorplan-core disagreement or incomplete response")
    return len(rows)


class Worker:
    """One owner, sequential requests. A broken stream cannot be reused."""
    def __init__(self, binary, timeout=30):
        from concurrent.futures import ThreadPoolExecutor
        self.proc = subprocess.Popen([binary, "--worker"], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, bufsize=-1)
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.timeout = timeout
        self.closed = False

    def _request(self, rows):
        self.proc.stdin.write(("\n".join(rows)+f"\n@{len(rows)}\n").encode())
        self.proc.stdin.flush()
        return self.proc.stdout.readline(len(rows)+2)

    def verify(self, rows, expected):
        if self.closed:
            raise RuntimeError("closed geometry worker")
        try:
            reply = self.pool.submit(self._request, rows).result(self.timeout)
            if reply != ("".join(expected)+"\n").encode():
                raise RuntimeError("native divergence or truncated frame")
        except BaseException:
            self.close()
            raise

    def close(self):
        if not self.closed:
            self.closed = True
            self.proc.kill()
            self.proc.wait()
            self.pool.shutdown()
            try:
                self.proc.stdin.close()
            except BrokenPipeError:
                pass
            finally:
                self.proc.stdout.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
