"""Unit tests for the planner client. The Lambda client is a fake."""
import io
import json
import os
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import api_client


class FakeLambda:
    def __init__(self, status=200, body=None, function_error=None, raise_exc=None):
        self.status, self.body, self.function_error, self.raise_exc, self.calls = status, body or {}, function_error, raise_exc, []

    def invoke(self, **kwargs):
        self.calls.append(kwargs)
        if self.raise_exc:
            raise self.raise_exc
        payload = json.dumps({"statusCode": self.status, "body": json.dumps(self.body)}).encode()
        out = {"Payload": io.BytesIO(payload)}
        if self.function_error:
            out["FunctionError"] = self.function_error
        return out


class ClientTests(unittest.TestCase):
    def setUp(self):
        os.environ["PLANNER_FUNCTION_NAME"] = "planner-fn"

    def test_generate_plan_sends_token_and_tasks(self):
        fake = FakeLambda(body={"priority": ["a"]})
        out = api_client.generate_plan("do it", "tok", fake)
        self.assertEqual(out["priority"], ["a"])
        sent = json.loads(fake.calls[0]["Payload"])
        self.assertEqual(sent, {"action": "generate_plan", "oidcData": "tok", "tasks": "do it"})
        self.assertEqual(fake.calls[0]["FunctionName"], "planner-fn")

    def test_history_returns_plans(self):
        self.assertEqual(api_client.fetch_history("tok", FakeLambda(body={"plans": [{"planId": "1"}]})), [{"planId": "1"}])

    def test_error_status_surfaces_message(self):
        with self.assertRaises(api_client.ApiError) as ctx:
            api_client.generate_plan("x", "tok", FakeLambda(status=429, body={"error": "Daily limit"}))
        self.assertEqual(ctx.exception.status_code, 429)
        self.assertIn("Daily limit", str(ctx.exception))

    def test_function_error(self):
        with self.assertRaises(api_client.ApiError):
            api_client.generate_plan("x", "tok", FakeLambda(function_error="Unhandled"))

    def test_unreachable(self):
        with self.assertRaises(api_client.ApiError):
            api_client.fetch_history("tok", FakeLambda(raise_exc=RuntimeError("down")))

    def test_missing_function_name(self):
        os.environ["PLANNER_FUNCTION_NAME"] = ""
        with self.assertRaises(api_client.ApiError):
            api_client.fetch_history("tok", FakeLambda())

    def test_malformed_history(self):
        with self.assertRaises(api_client.ApiError):
            api_client.fetch_history("tok", FakeLambda(body={"plans": "nope"}))


if __name__ == "__main__":
    unittest.main()
