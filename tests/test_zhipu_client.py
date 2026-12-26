"""模拟智谱 HTTP 响应，验证请求和本地评测的衔接。"""

from contextlib import redirect_stderr, redirect_stdout
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from assess_submission import main
from backend.model_feedback.zhipu_client import (
    API_KEY_ENV,
    CHAT_COMPLETIONS_URL,
    MAX_OUTPUT_TOKENS,
    MODEL,
    ModelRequestError,
    request_grade,
)
from backend.storage.sqlite_store import get_assessment


ROOT = Path(__file__).resolve().parents[1]
COUNTER = ROOT / "exercises" / "counter"
FAKE_KEY = "test-key.never-sent"
HTTP_CALL = "backend.model_feedback.zhipu_client.urlopen"
ALTERNATE_MODEL = "glm-4-flash-250414"


def _http_reply(content: str, *, finish_reason: str = "stop") -> BytesIO:
    return BytesIO(json.dumps({
        "choices": [{"finish_reason": finish_reason, "message": {"content": content}}],
        "usage": {"prompt_tokens": 620, "completion_tokens": 180, "total_tokens": 800},
    }, ensure_ascii=False).encode("utf-8"))


class ZhipuClientTests(unittest.TestCase):
    def test_sends_one_bounded_request_and_reads_json_code_block(self):
        body = '{"items": []}'
        with patch(HTTP_CALL, return_value=_http_reply(f"```json\n{body}\n```")) as open_url:
            reply = request_grade("请返回 JSON。", api_key=FAKE_KEY)

        open_url.assert_called_once()
        request = open_url.call_args.args[0]
        self.assertEqual(request.full_url, CHAT_COMPLETIONS_URL)
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.get_header("Authorization"), f"Bearer {FAKE_KEY}")
        self.assertEqual(json.loads(request.data), {
            "model": MODEL,
            "messages": [{"role": "user", "content": "请返回 JSON。"}],
            "stream": False,
            "max_tokens": MAX_OUTPUT_TOKENS,
        })
        self.assertEqual(reply.content, body)
        self.assertEqual(reply.usage["total_tokens"], 800)

    def test_timeout_does_not_retry(self):
        with patch(HTTP_CALL, side_effect=TimeoutError) as open_url:
            with self.assertRaisesRegex(ModelRequestError, "超时"):
                request_grade("JSON", api_key=FAKE_KEY)
        open_url.assert_called_once()

    def test_http_business_code_is_reported_without_echoing_response_body(self):
        for code, hint in (("1113", "欠费"), ("1302", "速率限制"), ("1305", "模型当前繁忙")):
            with self.subTest(code=code):
                body = BytesIO(json.dumps({
                    "error": {"code": code, "message": "provider response must not be echoed"}
                }).encode("utf-8"))
                error = HTTPError(CHAT_COMPLETIONS_URL, 429, "request rejected", {}, body)
                with patch(HTTP_CALL, side_effect=error) as open_url:
                    with self.assertRaises(ModelRequestError) as raised:
                        request_grade("JSON", api_key=FAKE_KEY)
                open_url.assert_called_once()
                message = str(raised.exception)
                self.assertIn(f"HTTP 429，业务码 {code}", message)
                self.assertIn(hint, message)
                self.assertNotIn("provider response", message)

    def test_non_json_error_body_uses_only_http_status(self):
        body = BytesIO(b"<html>not an API error document</html>")
        error = HTTPError(CHAT_COMPLETIONS_URL, 429, "request rejected", {}, body)
        with patch(HTTP_CALL, side_effect=error) as open_url:
            with self.assertRaisesRegex(ModelRequestError, r"HTTP 429）$"):
                request_grade("JSON", api_key=FAKE_KEY)
        open_url.assert_called_once()

    def test_truncated_reply_is_rejected(self):
        with patch(HTTP_CALL, return_value=_http_reply("{", finish_reason="length")) as open_url:
            with self.assertRaisesRegex(ModelRequestError, "长度限制"):
                request_grade("JSON", api_key=FAKE_KEY)
        open_url.assert_called_once()

    def test_empty_or_malformed_key_does_not_contact_api(self):
        with patch(HTTP_CALL) as open_url:
            for key in (" ", "first\nsecond"):
                with self.subTest(key=key):
                    with self.assertRaisesRegex(ModelRequestError, API_KEY_ENV):
                        request_grade("JSON", api_key=key)
            open_url.assert_not_called()

    def test_paid_model_is_rejected_before_api_call(self):
        with patch(HTTP_CALL) as open_url:
            with self.assertRaisesRegex(ModelRequestError, "免费模型"):
                request_grade("JSON", api_key=FAKE_KEY, model="glm-4.7-flashx")
        open_url.assert_not_called()


class OnlineAssessmentTests(unittest.TestCase):
    def run_assessment(
        self, submission: Path, *, api_key: str = FAKE_KEY, model: str | None = None, database: Path | None = None,
    ):
        args = ["assess_submission.py", "--problem", str(COUNTER / "problem.json"), str(submission), "--call-model"]
        if model is not None:
            args.extend(["--model", model])
        if database is not None:
            args.extend(["--database", str(database)])
        stdout, stderr = StringIO(), StringIO()
        with (
            patch.object(sys, "argv", args),
            patch.dict(os.environ, {API_KEY_ENV: api_key}),
            redirect_stdout(stdout),
            redirect_stderr(stderr),
        ):
            try:
                main()
            except SystemExit as error:
                return error.code, stdout.getvalue(), stderr.getvalue()
        return 0, stdout.getvalue(), stderr.getvalue()

    def test_actual_simulation_reaches_one_mock_request_and_validates_reply(self):
        scores = {"initial_reset": 15, "increment": 15, "async_reset": 0, "count_to_max": 20, "wraparound": 20}
        items = [
            {"case_id": key, "evidence_case_id": key, "score": score, "reason": "模拟的判分说明。"}
            for key, score in scores.items()
        ]
        source_file = COUNTER / "sync_reset.v"
        source_lines = source_file.read_text(encoding="utf-8").splitlines()
        line = next(number for number, text in enumerate(source_lines, start=1) if "always @" in text)
        next(item for item in items if item["case_id"] == "async_reset")["location"] = {
            "line_start": line, "line_end": line, "suggestion": "在触发条件中加入复位上升沿。"
        }
        directory = self.enterContext(TemporaryDirectory())
        database = Path(directory) / "assessments.sqlite3"
        with patch(HTTP_CALL, return_value=_http_reply(json.dumps({"items": items}))) as open_url:
            code, output, errors = self.run_assessment(source_file, database=database)
        self.assertEqual(code, 0, errors)
        open_url.assert_called_once()
        prompt = json.loads(open_url.call_args.args[0].data)["messages"][0]["content"]
        self.assertIn('"case_id": "async_reset"', prompt)
        self.assertIn('"time_ns": 18', prompt)
        data = json.loads(output)
        saved = get_assessment(database, data.pop("submission_id"))
        self.assertEqual(saved["assessment"], data)
        self.assertEqual(data["score"], 70)
        self.assertEqual(data["model_feedback"]["model"], MODEL)
        self.assertEqual(data["model_feedback"]["status"], "validated")
        self.assertEqual(data["model_feedback"]["suggestion"]["suggested_score"], 70)
        self.assertEqual(data["model_feedback"]["usage"]["total_tokens"], 800)
        async_item = next(
            item for item in data["model_feedback"]["suggestion"]["items"] if item["case_id"] == "async_reset"
        )
        self.assertEqual(async_item["location"]["line_start"], line)
        self.assertEqual(async_item["location"]["excerpt"], source_lines[line - 1])
        self.assertIsNone(async_item["location_warning"])

    def test_bad_model_response_retains_local_grade_and_usage(self):
        with patch(HTTP_CALL, return_value=_http_reply('{"items": []}')) as open_url:
            code, output, errors = self.run_assessment(COUNTER / "sync_reset.v")
        self.assertEqual(code, 0, errors)
        open_url.assert_called_once()
        data = json.loads(output)
        self.assertEqual(data["score"], 70)
        self.assertEqual(data["model_feedback"]["status"], "invalid_response")
        self.assertIsNone(data["model_feedback"]["suggestion"])
        self.assertEqual(data["model_feedback"]["usage"]["total_tokens"], 800)

    def test_api_limit_retains_local_grade_without_retry(self):
        body = BytesIO(b'{"error":{"code":"1305"}}')
        error = HTTPError(CHAT_COMPLETIONS_URL, 429, "rate limited", {}, body)
        directory = self.enterContext(TemporaryDirectory())
        database = Path(directory) / "assessments.sqlite3"
        with patch(HTTP_CALL, side_effect=error) as open_url:
            code, output, errors = self.run_assessment(COUNTER / "sync_reset.v", database=database)
        self.assertEqual(code, 0, errors)
        open_url.assert_called_once()
        data = json.loads(output)
        saved = get_assessment(database, data.pop("submission_id"))
        self.assertEqual(saved["assessment"], data)
        self.assertEqual(data["score"], 70)
        self.assertEqual(data["model_feedback"]["status"], "service_error")
        self.assertIn("HTTP 429，业务码 1305", data["model_feedback"]["diagnostics"])

    def test_compile_error_does_not_contact_api(self):
        with patch(HTTP_CALL) as open_url:
            code, output, errors = self.run_assessment(ROOT / "exercises" / "mux2" / "correct.v")
        self.assertEqual(code, 0, errors)
        open_url.assert_not_called()
        data = json.loads(output)
        self.assertEqual(data["status"], "compile_error")
        self.assertEqual(data["model_feedback"]["status"], "skipped")
        self.assertIsNone(data["model_feedback"]["suggestion"])

    def test_explicit_free_model_is_sent_and_reported_without_using_default(self):
        body = BytesIO(b'{"error":{"code":"1305"}}')
        error = HTTPError(CHAT_COMPLETIONS_URL, 429, "rate limited", {}, body)
        with patch(HTTP_CALL, side_effect=error) as open_url:
            code, output, errors = self.run_assessment(
                COUNTER / "sync_reset.v", model=ALTERNATE_MODEL
            )
        self.assertEqual(code, 0, errors)
        open_url.assert_called_once()
        self.assertEqual(json.loads(open_url.call_args.args[0].data)["model"], ALTERNATE_MODEL)
        self.assertEqual(json.loads(output)["model_feedback"]["model"], ALTERNATE_MODEL)

    def test_cli_rejects_paid_model_before_grading_or_request(self):
        with patch(HTTP_CALL) as open_url, patch("assess_submission.grade_submission") as grade:
            code, output, errors = self.run_assessment(COUNTER / "sync_reset.v", model="glm-4.7-flashx")
        self.assertEqual(code, 2)
        self.assertEqual(output, "")
        self.assertIn("--model", errors)
        grade.assert_not_called()
        open_url.assert_not_called()

    def test_missing_key_exits_before_grading_or_calling_api(self):
        with patch(HTTP_CALL) as open_url, patch("assess_submission.grade_submission") as grade:
            code, output, errors = self.run_assessment(COUNTER / "sync_reset.v", api_key="")
        self.assertEqual(code, 2)
        self.assertEqual(output, "")
        self.assertIn(API_KEY_ENV, errors)
        grade.assert_not_called()
        open_url.assert_not_called()
