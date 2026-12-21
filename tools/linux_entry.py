"""Launch the pinned TruthBenchmark worker or WASI runner on Linux."""

import ctypes
import os
from pathlib import Path
import resource
import signal
import sys


def restrict_child(parent):
    libc = ctypes.CDLL(None, use_errno=True)
    libc.prctl.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
    for option, value in ((1, signal.SIGKILL), (38, 1)):  # PR_SET_PDEATHSIG, PR_SET_NO_NEW_PRIVS
        if libc.prctl(option, value, 0, 0, 0) != 0:
            raise OSError(ctypes.get_errno(), "Could not apply Linux grader process limits")
    if os.getppid() != parent:
        raise SystemExit("Grading parent already exited")
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    # Limit writable process memory without limiting Wasmtime's sparse virtual reservations.
    cap = 2 * 1024**3
    _, hard = resource.getrlimit(resource.RLIMIT_DATA)
    limit = cap if hard == resource.RLIM_INFINITY else min(cap, hard)
    resource.setrlimit(resource.RLIMIT_DATA, (limit, limit))


if __name__ == "__main__":
    if tuple(sys.version_info[:3]) != (3, 13, 17):
        raise SystemExit("The Linux Truth 200 runtime requires CPython 3.13.17")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    if sys.argv[1:] == ["worker"]:
        import worker
        worker.main()
    elif len(sys.argv) == 3 and sys.argv[1] == "wasi":
        restrict_child(int(sys.argv[2]))
        import wasi_runner
        wasi_runner.main()
    else:
        raise SystemExit("Unknown grading entry point")
