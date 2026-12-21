"""Run and replay Truth 200 with recorded inference settings."""

import argparse
import contextlib
import gzip
import hashlib
import json
import math
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit


HERE = Path(__file__).resolve().parent
TRUTH_SHA256 = "56a51aeed719710b329fe33ea38bea24123b96c787acb05517b3041f27077aa3"
TRUTH_CATEGORIES = {"math": "数理", "code": "コード", "reason": "科学", "ifeval": "指示遵守"}
DEFAULT_OPTIONS = {"temperature": 1, "top_p": 0.95, "max_tokens": 32768}
REQUIRED_PROFILE = ("quantization", "engine", "gpu", "thinking", "thinking_budget",
                    "context_tokens", "kv_cache", "drafting", "top_k", "server_parallel", "cache")
PROFILE_FIELDS = (*REQUIRED_PROFILE, "cpu", "ram", "extra")
REQUEST_FIELDS = {*DEFAULT_OPTIONS, "top_k", "reasoning_effort", "thinking_budget_tokens",
                  "reasoning_budget_tokens", "chat_template_kwargs"}
FINAL_VERDICTS = {"pass", "fail", "limit"}
RESULT_FIELDS = ("tokens", "seconds", "ttft", "firstText", "effectivePP", "effectiveTG", "enginePP", "engineTG")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


REQUEST_OPENER = urllib.request.build_opener(NoRedirect())


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def truth_directory(explicit):
    if explicit:
        return explicit.resolve()
    local = Path(os.environ.get("LOCALAPPDATA", Path.home()))
    for relative in ("io.bairedon.truthbench.public/Truth200-v1",
                     "TsugunamiLLMBench/Truth200-v1", "LocalLLM/Truth200-v1"):
        candidate = local / relative
        if (candidate / "truth200.json.gz").is_file():
            return candidate
    raise ValueError("Prepare Truth 200 in TruthBenchmark or supply --truth-dir; see README.md")


def truth_items(directory):
    with gzip.open(directory / "truth200.json.gz", "rb") as file:
        raw = file.read(256 * 1024 * 1024 + 1)
    if hashlib.sha256(raw).hexdigest() != TRUTH_SHA256:
        raise ValueError("Truth 200 checksum differs from the supported version")
    return json.loads(raw)["items"]


def public_questions(items):
    return [
        {"id": f"q{i:03}", "case": f"#{i}", "category": TRUTH_CATEGORIES[item["category"]],
         "seed": item["seeds"][0]}
        for i, item in enumerate(items, 1)
    ]


def result_set(questions, records, reference=False):
    return {
        "version": 1, "id": "truth200-reference" if reference else "truth200",
        "title": "Truth 200 · 参考実測" if reference else "Truth 200 · 計測結果",
        "suiteDigest": TRUTH_SHA256, "redacted": True, "questions": questions, "runs": records,
    }


def grade(directory, item, answer):
    result = subprocess.run(
        [str(directory / "python.exe"), "-I", "-u", "worker.py"], cwd=directory,
        input=(json.dumps({"item": item, "answer": answer}) + "\n").encode("utf-8"),
        capture_output=True, timeout=650, check=True,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )
    score = json.loads(result.stdout)
    if not isinstance(score.get("correct"), bool) or score.get("error"):
        raise ValueError("The official grader failed; recheck the local grading runtime")
    return "pass" if score["correct"] else "fail"


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def profile_from(path):
    profile = read_json(path)
    if not isinstance(profile, dict) or any(k not in PROFILE_FIELDS for k in profile):
        raise ValueError("Unexpected profile field; see profiles/example.json")
    for field in REQUIRED_PROFILE:
        value = profile.get(field)
        if not (isinstance(value, str) and value.strip() or number(value)):
            raise ValueError(f"Record {field} in the run profile")
    if type(profile["context_tokens"]) is not int or profile["context_tokens"] <= 0:
        raise ValueError("context_tokens must be a positive integer")
    if any(not isinstance(v, str) and not number(v) for v in profile.values()):
        raise ValueError("Profile values must be strings or numbers")
    return profile


def request_options(path):
    changes = read_json(path) if path else {}
    if not isinstance(changes, dict) or not changes.keys() <= REQUEST_FIELDS:
        raise ValueError("Use only the generation parameters documented in docs/PROTOCOL.md")
    for name, value in changes.items():
        if name == "chat_template_kwargs":
            if not isinstance(value, dict) or value.keys() != {"enable_thinking"} or type(value["enable_thinking"]) is not bool:
                raise ValueError("chat_template_kwargs accepts only enable_thinking")
        elif name == "reasoning_effort":
            if value not in ("none", "off", "minimal", "low", "medium", "high", "xhigh", "max"):
                raise ValueError("Invalid reasoning_effort")
        elif not number(value):
            raise ValueError(f"{name} must be a number")
    return {**DEFAULT_OPTIONS, **changes}


def ratio(value, duration):
    if isinstance(value, (int, float)) and duration and duration > 0:
        return value / duration
    return None


def engine_rate(timings, rate, count, milliseconds):
    value = timings.get(rate)
    if isinstance(value, (int, float)) and math.isfinite(value) and value > 0:
        return value
    duration = timings.get(milliseconds)
    if isinstance(duration, (int, float)) and math.isfinite(duration):
        return ratio(timings.get(count), duration / 1000)
    return None


def stream_chat(url, model, question, options, timeout):
    payload = {
        **options, "seed": question["seed"], "model": model,
        "messages": [{"role": "user", "content": question["prompt"]}],
        "stream": True, "stream_options": {"include_usage": True},
    }
    headers = {"Content-Type": "application/json", "Accept": "text/event-stream"}
    key = os.environ.get("LOCAL_LLM_BENCH_API_KEY")
    if key:
        headers["Authorization"] = f"Bearer {key}"
    request = urllib.request.Request(
        url + "/chat/completions", data=json.dumps(payload).encode(), headers=headers,
    )
    answer, timings, usage = [], {}, {}
    ttft = first_text = finish = None
    done = False
    start = time.perf_counter()
    with REQUEST_OPENER.open(request, timeout=timeout) as response:
        for line in response:
            if not line.startswith(b"data:"):
                continue
            data = line[5:].strip()
            if data == b"[DONE]":
                done = True
                break
            event = json.loads(data)
            if event.get("error"):
                raise ValueError("the inference server returned a streaming error")
            timings.update(event.get("timings") or {})
            usage.update(event.get("usage") or {})
            for choice in event.get("choices") or []:
                delta = choice.get("delta") or {}
                text = delta.get("content")
                if ttft is None and (text or delta.get("reasoning_content") or delta.get("reasoning") or delta.get("tool_calls")):
                    ttft = time.perf_counter() - start
                if isinstance(text, str) and text:
                    if first_text is None:
                        first_text = time.perf_counter() - start
                    answer.append(text)
                finish = choice.get("finish_reason") or finish
    if not done and not finish:
        raise ValueError("the stream ended without a completion marker")
    seconds = time.perf_counter() - start
    tokens = usage.get("completion_tokens")
    return {
        "answer": "".join(answer), "tokens": tokens, "seconds": seconds, "ttft": ttft,
        "firstText": first_text, "finishReason": finish,
        "effectivePP": ratio(usage.get("prompt_tokens"), ttft),
        "effectiveTG": ratio(tokens, seconds - ttft) if ttft is not None and tokens and tokens > 1 else None,
        "enginePP": engine_rate(timings, "prompt_per_second", "prompt_n", "prompt_ms"),
        "engineTG": engine_rate(timings, "predicted_per_second", "predicted_n", "predicted_ms"),
    }


@contextlib.contextmanager
def output_lock(output):
    # OS file locks are released when an interrupted runner exits.
    with output.with_suffix(output.suffix + ".lock").open("a+b") as lock:
        if os.name == "nt":
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def save(output, data):
    handle = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=output.parent, delete=False)
    temp = Path(handle.name)
    try:
        with handle:
            json.dump(data, handle, ensure_ascii=False, allow_nan=False)
            handle.write("\n")
        for attempt in range(3):
            try:
                temp.replace(output)
                break
            except PermissionError:
                if attempt == 2:
                    raise
                # On Windows the comparison server may be reading the previous checkpoint.
                time.sleep(0.05)
    finally:
        temp.unlink(missing_ok=True)



def run(args):
    url = args.base_url.rstrip("/")
    parsed = urlsplit(url)
    if (parsed.scheme not in {"http", "https"} or not parsed.hostname
            or parsed.username or parsed.password or parsed.query or parsed.fragment):
        raise ValueError("Provide the inference server URL including /v1")
    directory = truth_directory(args.truth_dir)
    items = truth_items(directory)
    questions = public_questions(items)
    grader = directory / "grader"
    if not (grader / "python.exe").is_file() or not (grader / "worker.py").is_file():
        raise ValueError("The Windows TruthBenchmark grading runtime is missing")
    profile = profile_from(args.profile)
    options = request_options(args.options)
    config = {"model": args.model, "options": options}
    run_record = {"name": args.label, "config": config, "profile": profile, "results": {}}
    data = result_set(questions, [run_record])
    end = len(questions) if args.end is None else args.end
    if not 1 <= args.start <= end <= len(questions):
        raise ValueError(f"Use a question range within 1–{len(questions)}")
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    with output_lock(output):
        if args.resume:
            previous = validate_results(read_json(output))
            old, = previous["runs"]
            if previous["questions"] != questions or any(old[k] != run_record[k] for k in ("name", "config", "profile")):
                raise ValueError("Saved benchmark uses different questions, settings, or model label")
            run_record["results"].update(old["results"])
        elif output.exists():
            raise ValueError("Result already exists; use --resume or choose another path")
        else:
            save(output, data)
        for i in range(args.start - 1, end):
            case = questions[i]
            if case["id"] in run_record["results"]:
                continue
            item = items[i]
            # Only this projection enters the inference client. The official item stays with the grader.
            question = {"prompt": item["prompt"], "seed": case["seed"]}
            result = stream_chat(url, args.model, question, options, args.timeout)
            verdict = "limit" if result["finishReason"] in {"length", "max_tokens"} else grade(grader, item, result["answer"])
            run_record["results"][case["id"]] = {
                "verdict": verdict, **{field: result.get(field) for field in RESULT_FIELDS},
            }
            save(output, data)
            print(f"{i + 1}/{len(questions)} {verdict}", flush=True)
    print(output)


def validate_results(data):
    if not isinstance(data, dict) or set(data) != {"version", "id", "title", "suiteDigest", "redacted", "questions", "runs"}:
        raise ValueError("Expected a TsugunamiLLMBench result file with no raw content")
    if data["version"] != 1 or data["redacted"] is not True or data["suiteDigest"] != TRUTH_SHA256:
        raise ValueError("Result uses a different question set")
    questions = data["questions"]
    categories = ["数理", "コード", "科学", "指示遵守"]
    if len(questions) != 200 or any(
        q != {"id": f"q{i:03}", "case": f"#{i}", "category": categories[(i - 1) // 50], "seed": q.get("seed")}
        or type(q.get("seed")) is not int for i, q in enumerate(questions, 1)
    ):
        raise ValueError("Result includes an invalid question index")
    ids = {q["id"] for q in questions}
    for record in data["runs"]:
        if set(record) != {"name", "config", "profile", "results"}:
            raise ValueError("Unexpected information in run record")
        config = record["config"]
        if set(config) != {"model", "options"} or not config["options"].keys() <= REQUEST_FIELDS:
            raise ValueError("Unexpected run settings")
        if not record["profile"].keys() <= set(PROFILE_FIELDS):
            raise ValueError("Unexpected profile fields")
        if not record["results"].keys() <= ids:
            raise ValueError("Unknown question in results")
        for result in record["results"].values():
            if (set(result) != {"verdict", *RESULT_FIELDS} or result["verdict"] not in FINAL_VERDICTS
                    or any(result[k] is not None and (not number(result[k]) or result[k] < 0) for k in RESULT_FIELDS)):
                raise ValueError("Results may contain only verdicts and numeric measurements")
    return data


def reference(args):
    items = truth_items(truth_directory(args.truth_dir))
    output = args.output or HERE / "private" / ("truth200-reference.json.gz" if args.question is None else f"q{args.question:03}.json")
    if args.question is not None and not 1 <= args.question <= len(items):
        raise ValueError("Use a question number from 1 to 200")
    output.parent.mkdir(parents=True, exist_ok=True)
    if args.question is None:
        payload = gzip.compress(json.dumps({"items": items}, ensure_ascii=False).encode("utf-8"), mtime=0)
    else:
        payload = (json.dumps(items[args.question - 1], ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if output.exists():
        if output.read_bytes() != payload:
            raise ValueError("Reference output already exists at that path")
    else:
        with output.open("xb") as handle:
            handle.write(payload)
    print(output)


def serve(args):
    example = validate_results(read_json(HERE / "examples" / "reference-results.json"))
    assets = {
        "/": ("text/html; charset=utf-8", "index.html"),
        "/app.js": ("text/javascript; charset=utf-8", "app.js"),
        "/style.css": ("text/css; charset=utf-8", "style.css"),
    }

    def load_data():
        discovered = sorted(args.results_dir.glob("*.json")) if args.results_dir else []
        paths = dict.fromkeys(path.resolve() for path in [*(args.results or []), *discovered])
        records = []
        for path in paths:
            data = validate_results(read_json(path))
            if data["questions"] != example["questions"]:
                raise ValueError("Saved runs use different question indexes")
            records.extend(data["runs"])
        imported = [result_set(example["questions"], records)] if records else []
        return json.dumps([*imported, example], ensure_ascii=False, allow_nan=False).encode("utf-8")

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            port = self.server.server_port
            if self.headers.get("Host") not in {f"127.0.0.1:{port}", f"localhost:{port}"}:
                self.send_error(403)
                return
            try:
                if self.path == "/api/data":
                    mime, content = "application/json; charset=utf-8", load_data()
                elif self.path in assets:
                    mime, name = assets[self.path]
                    content = (HERE / "web" / name).read_bytes()
                else:
                    self.send_error(404)
                    return
            except (OSError, ValueError, TypeError, KeyError) as exc:
                self.log_error("%s", exc)
                self.send_error(503, "Could not read benchmark results")
                return
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

    load_data()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        print(f"http://127.0.0.1:{server.server_port}", flush=True)
        server.serve_forever()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    viewer = commands.add_parser("serve", help="Open the comparison and example runs")
    viewer.add_argument("--port", type=int, default=8793)
    viewer.add_argument("--results", type=Path, nargs="+")
    viewer.add_argument("--results-dir", type=Path)
    runner = commands.add_parser("run", help="Benchmark one configuration on Truth 200")
    runner.add_argument("--base-url", required=True)
    runner.add_argument("--model", required=True)
    runner.add_argument("--label", required=True)
    runner.add_argument("--profile", required=True, type=Path)
    runner.add_argument("--output", required=True, type=Path)
    runner.add_argument("--options", type=Path)
    runner.add_argument("--truth-dir", type=Path)
    runner.add_argument("--start", type=int, default=1)
    runner.add_argument("--end", type=int)
    runner.add_argument("--timeout", type=float, default=600)
    runner.add_argument("--resume", action="store_true")
    reference_parser = commands.add_parser("reference", help="Write official questions and grading data for local use")
    reference_parser.add_argument("--truth-dir", type=Path)
    reference_parser.add_argument("--question", type=int)
    reference_parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        {"serve": serve, "run": run, "reference": reference}[args.mode](args)
    except (OSError, KeyError, ValueError, TypeError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"{exc}\n")
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
