"""Prepare the official Truth 200 pack and a pinned Linux x86_64 grading runtime."""

import argparse
import gzip
from io import BytesIO
import json
from pathlib import Path
import platform
import random
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import zipfile


UPSTREAM = "https://github.com/yunjingyu/TruthBenchmark.git"
UPSTREAM_REV = "16de22460430601fcc7821d01cba828043f373a3"
HOST_PYTHON = (3, 13, 17)
LINUX_WHEELS = {
    "duckdb": ("1.4.3", "a2813f4635f4d6681cc3304020374c46aca82758c6740d7edbc237fe3aae2744"),
    "regex": ("2026.12.19", "a3d9ec5df552d452adc9a1357e0c6f622b9089a4eb5ae6ed1bad3053c985e6fd"),
    "wasmtime": ("51.0.0", "cb4a48bae3de3c0ca99a67e05debbe4bfe48bea7f25ac71ee42fb3fd681ef93c"),
}
HERE = Path(__file__).resolve().parent
DEFAULT = HERE.parent / "private" / "linux-truth200"
UPSTREAM_FILES = {
    "scripts": ("bootstrap.py", "prepare_grader.py", "lcb-index.json", "topics.json"),
    "grader": ("fetch_gpqa.py", "fetch_lcb.py", "worker.py", "wasi_runner.py", "isolate.py"),
}


def materialize_sources(work):
    checkout = work / "upstream"
    if not (checkout / ".git").is_dir():
        subprocess.run(["git", "clone", "--depth", "1", "--branch", "v1.3.3", UPSTREAM, str(checkout)], check=True)
    revision = subprocess.check_output(["git", "-C", str(checkout), "rev-parse", "HEAD"], text=True).strip()
    if revision != UPSTREAM_REV:
        raise ValueError("TruthBenchmark source revision does not match v1.3.3")
    source = work / "source"
    source.mkdir(exist_ok=True)
    for folder, names in UPSTREAM_FILES.items():
        for name in names:
            blob = subprocess.check_output(["git", "-C", str(checkout), "show", f"{UPSTREAM_REV}:{folder}/{name}"])
            (source / name).write_bytes(blob)
    notice = subprocess.check_output(["git", "-C", str(checkout), "show", f"{UPSTREAM_REV}:LICENSE"])
    (source / "TRUTHBENCHMARK-LICENSE.txt").write_bytes(notice)
    return source


def math_rows(work, runtime, bootstrap):
    # Only the Linux DuckDB wheel changes. The official assembler verifies the final pack bytes.
    parquet = work / "parquet"
    parquet.mkdir(exist_ok=True)
    runtime.DEST = parquet
    runtime.install_package(("duckdb", *LINUX_WHEELS["duckdb"]))
    sys.path.insert(0, str(parquet))
    import _duckdb

    out = []
    configuration = {"threads": "1", "enable_external_file_cache": "false", "autoinstall_known_extensions": "false"}
    with _duckdb.connect(":memory:", config=configuration) as db:
        for year, (repo, revision, sha) in bootstrap.AIME.items():
            bootstrap.report(1, repo)
            path = parquet / f"{year}.parquet"
            source = f"{bootstrap.BASE}{repo}/resolve/{revision}/data/train-00000-of-00001.parquet"
            bootstrap.save(path, runtime.download(source, sha))
            key = "problem_idx" if year == 2025 else "id"
            rows = db.execute(f"SELECT {key}, problem, answer FROM read_parquet(?)", [str(path)]).fetchall()
            if len(rows) != 30:
                raise ValueError("AIME row count mismatch")
            selected = range(30) if year == 2025 else sorted(random.Random(0).sample(range(30), 20))
            for i in selected:
                rid, problem, answer = rows[i]
                out.append({
                    "id": f"math-aime{year}-{rid if year == 2025 else i:02}", "category": "math",
                    "source": repo, "source_id": rid if year == 2025 else str(rid),
                    "prompt": problem + "\nPlease reason step by step, and put your final answer within \\boxed{}.",
                    "answer": str(int(answer)), "grader": "boxed-integer", "seeds": bootstrap.seeds(len(out)),
                })
    return out


def build_grader(dest, source, runtime):
    runtime.DEST = dest
    for name, version, sha in runtime.PACKAGES:
        print(runtime.install_package((name, *LINUX_WHEELS.get(name, (version, sha)))), flush=True)
    wasi = runtime.download(*runtime.WASI)
    with zipfile.ZipFile(BytesIO(wasi)) as archive:
        archive.extractall(dest / "wasi", members=["python.wasm", "LICENSE"])
    lib = dest / "wasi" / "lib"
    lib.mkdir()
    subprocess.run([sys.executable, "-I", "-B", "-c", runtime.BUILD_STDLIB, str(lib / "python313.zip")],
                   input=wasi, check=True)
    with zipfile.ZipFile(BytesIO(runtime.download(*runtime.PUNKT))) as archive:
        archive.extractall(dest / "nltk_data" / "tokenizers", members=[
            name for name in archive.namelist() if name.startswith("punkt_tab/english/") or name == "punkt_tab/README"
        ])
    for name in ("worker.py", "wasi_runner.py", "TRUTHBENCHMARK-LICENSE.txt"):
        shutil.copyfile(source / name, dest / name)
    shutil.copyfile(source / "isolate.py", dest / "isolate_upstream.py")
    shutil.copyfile(HERE / "linux_isolate.py", dest / "isolate.py")
    shutil.copyfile(HERE / "linux_entry.py", dest / "linux_entry.py")


def prepare(directory):
    if (sys.platform != "linux" or platform.machine() != "x86_64" or
            platform.python_implementation() != "CPython" or tuple(sys.version_info[:3]) != HOST_PYTHON):
        raise ValueError("Use Linux x86_64 with CPython 3.13.17; see docs/LINUX.md")
    grader = directory / "grader"
    if grader.exists():
        raise ValueError("A grader folder already exists; use that runtime or choose a different --truth-dir")
    work = directory / ".setup"
    work.mkdir(parents=True, exist_ok=True)
    source = materialize_sources(work)
    sys.path.insert(0, str(source))
    import bootstrap
    import prepare_grader as runtime

    bootstrap.math_rows = lambda place: math_rows(place, runtime, bootstrap)
    pack = bootstrap.assemble(work, None)
    with TemporaryDirectory(prefix="linux-grader-", dir=directory) as temporary:
        stage = Path(temporary) / "grader"
        stage.mkdir()
        build_grader(stage, source, runtime)
        # Keep an incomplete download from becoming a runnable runtime.
        bootstrap.save(directory / "truth200.json.gz", gzip.compress(pack, 5, mtime=0))
        manifest = {"python": str(Path(sys.executable).resolve()), "upstream": UPSTREAM_REV}
        (stage / "linux-runtime.json").write_text(json.dumps(manifest), encoding="utf-8")
        stage.rename(grader)
    print(directory)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--truth-dir", type=Path, default=DEFAULT)
    args = parser.parse_args()
    try:
        prepare(args.truth_dir.resolve())
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
