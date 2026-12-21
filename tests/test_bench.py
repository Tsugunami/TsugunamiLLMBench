import io
from copy import deepcopy
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import bench


class BenchTests(unittest.TestCase):
    def test_stream_only_sends_one_question(self):
        event = {"choices": [{"delta": {"content": "example"}, "finish_reason": "stop"}]}
        stream = io.BytesIO(f"data: {json.dumps(event)}\n\ndata: [DONE]\n\n".encode())
        case = {"prompt": "question", "seed": 1000, "answer": "secret", "tests": ["secret"]}
        with patch.object(bench.REQUEST_OPENER, "open", return_value=stream) as open_url:
            answer = bench.stream_chat("http://localhost:1/v1", "model", case, bench.DEFAULT_OPTIONS, 5)
        request = open_url.call_args.args[0]
        payload = json.loads(request.data)
        self.assertEqual(payload["messages"], [{"role": "user", "content": "question"}])
        self.assertEqual(payload["seed"], 1000)
        self.assertNotIn("secret", json.dumps(payload))
        self.assertEqual(answer["answer"], "example")

    def test_request_settings_cannot_add_messages_or_tools(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "options.json"
            for options in ({"messages": []}, {"tools": []}, {"chat_template_kwargs": {"reference_answer": 1}}):
                with self.subTest(options=options):
                    path.write_text(json.dumps(options), encoding="utf-8")
                    with self.assertRaises(ValueError):
                        bench.request_options(path)

    def test_reference_stays_with_grader_and_out_of_checkpoints(self):
        item = {"category": "math", "seeds": [1000], "prompt": "question text", "answer": "gold reference"}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            grader = root / "grader"
            grader.mkdir()
            (grader / "python.exe").touch()
            (grader / "worker.py").touch()
            args = SimpleNamespace(
                base_url="http://localhost:1/v1", model="m", label="test", profile=root / "profile.json",
                options=None, truth_dir=root, output=root / "run.json", start=1, end=1, timeout=5, resume=False,
            )
            profile = {"quantization": "test"}
            row = {"answer": "generated response", "finishReason": "stop", "seconds": 1}
            with (patch.object(bench, "truth_items", return_value=[item]),
                  patch.object(bench, "grader_directory", return_value=grader),
                  patch.object(bench, "profile_from", return_value=profile),
                  patch.object(bench, "stream_chat", return_value=row) as infer,
                  patch.object(bench, "grade", return_value="pass") as grade,
                  patch("sys.stdout", new=io.StringIO())):
                bench.run(args)
            sent = infer.call_args.args[2]
            self.assertEqual(sent, {"prompt": "question text", "seed": 1000})
            grade.assert_called_once_with(grader, item, "generated response")
            result = args.output.read_text(encoding="utf-8")
            for text in ("question text", "gold reference", "generated response"):
                self.assertNotIn(text, result)
            self.assertEqual(json.loads(result)["runs"][0]["results"]["q001"]["verdict"], "pass")

    def test_reference_examples_have_only_complete_redacted_runs(self):
        dataset = bench.validate_results(bench.read_json(bench.HERE / "examples" / "reference-results.json"))
        self.assertEqual(len(dataset["runs"]), 9)
        for run in dataset["runs"]:
            self.assertEqual(len(run["results"]), 200)
            self.assertTrue(run["profile"]["quantization"])
        dataset["questions"][0]["prompt"] = "private question"
        with self.assertRaises(ValueError):
            bench.validate_results(dataset)

    def test_result_folder_recovers_good_files_and_rejects_collisions(self):
        example = bench.read_json(bench.HERE / "examples" / "reference-results.json")
        full = deepcopy(example["runs"][0])
        partial = {**full, "results": dict(list(full["results"].items())[:2])}
        conflict = {**full, "profile": {**full["profile"], "thinking": "different config"}}
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "a-invalid.json").write_text("{", encoding="utf-8")
            for name, run in [("b-partial", partial), ("c-full", full), ("d-conflict", conflict)]:
                bench.save(folder / f"{name}.json", bench.result_set(example["questions"], [run]))
            loaded = bench.load_datasets(example, [], folder)
        self.assertEqual(loaded["datasets"][0]["runs"], [full])
        self.assertEqual(loaded["datasets"][1], example)
        self.assertEqual(len(loaded["warnings"]), 2)
        self.assertIn("a-invalid.json", loaded["warnings"][0])
        self.assertIn("d-conflict.json", loaded["warnings"][1])

    def test_old_run_conversion_removes_question_and_generated_answer(self):
        example = bench.read_json(bench.HERE / "examples" / "reference-results.json")
        categories = ("math", "code", "reason", "ifeval")
        items = [
            {"id": f"old-{i}", "category": categories[i // 50], "seeds": [q["seed"]], "prompt": "Reference prompt"}
            for i, q in enumerate(example["questions"])
        ]
        old = {
            "id": "truth200",
            "questions": [{"id": item["id"], "seed": item["seeds"][0], "prompt": item["prompt"]} for item in items],
            "runs": [{"name": "old run", "config": example["runs"][0]["config"],
                      "results": {"old-0": {"verdict": "pass", "seconds": 2, "answer": "Private response"}}}],
        }
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            args = SimpleNamespace(truth_dir=folder, input=folder / "old.json", profile=folder / "profile.json",
                                   label="converted run", output=folder / "new.json")
            bench.save(args.input, old)
            bench.save(args.profile, {**example["runs"][0]["profile"], "top_k": "未記録"})
            with (patch.object(bench, "truth_items", return_value=items),
                  patch("sys.stdout", new=io.StringIO())):
                bench.convert_local(args)
            text = args.output.read_text(encoding="utf-8")
        self.assertNotIn("Reference prompt", text)
        self.assertNotIn("Private response", text)
        self.assertEqual(bench.validate_results(json.loads(text))["runs"][0]["results"]["q001"]["seconds"], 2)


if __name__ == "__main__":
    unittest.main()
