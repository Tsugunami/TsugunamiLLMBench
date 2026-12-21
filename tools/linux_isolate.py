"""Linux launcher for TruthBenchmark's unchanged WASI guest and exchange limits."""

import os
from pathlib import Path
import subprocess
import sys

from isolate_upstream import Isolate as UpstreamIsolate


class Isolate(UpstreamIsolate):
    def run(self, source, stdin, timeout):
        if self.proc is None:
            folder = Path(__file__).resolve().parent
            self.proc = subprocess.Popen(
                [sys.executable, "-I", "-B", "-u", str(folder / "linux_entry.py"), "wasi", str(os.getpid())],
                cwd=folder, env={}, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
            try:
                if self.exchange({"init": True}, 90).get("ready") is not True:
                    raise RuntimeError("WASI initialization timed out")
            except BaseException:
                self.stop()
                raise
        return self.exchange({"source": source, "stdin": stdin}, timeout)
