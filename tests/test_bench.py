import io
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


if __name__ == "__main__":
    unittest.main()
