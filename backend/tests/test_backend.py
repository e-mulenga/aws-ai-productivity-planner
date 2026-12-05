"""Unit tests for the Lambda backend. No AWS access: clients are fakes."""
import base64
import json
import os
import pathlib
import sys
import time
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

import identity
import lambda_function as lf
from bedrock import BedrockClient, BedrockError
from guardrail import Guardrail, GuardrailBlocked, GuardrailError
from models import PlanResult, ValidationError, parse_plan_payload
from repository import PlanRepository, RepositoryError
from utils import extract_json_object

PLAN_JSON = json.dumps({"priority": ["Ship deploy"], "schedule": ["09:00 deploy"], "focus_tip": "Timebox the deploy.",
                        "motivation": "Deploy first, then the rest is easy."})
SIGNER = "arn:aws:elasticloadbalancing:af-south-1:ACCOUNT:loadbalancer/app/x/abc"


def _keypair():
    key = ec.generate_private_key(ec.SECP256R1())
    priv = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    pub = key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    return priv, pub.decode()


class FakeBedrock:
    def __init__(self, text=PLAN_JSON, error=None):
        self.text, self.error, self.calls = text, error, []

    def converse(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return {"output": {"message": {"content": [{"reasoningContent": {}}, {"text": self.text}]}}}


class FakeTable:
    def __init__(self, count=0, items=None, fail=False):
        self.puts, self.queries, self.count, self.items, self.fail = [], [], count, items or [], fail

    def put_item(self, Item):
        if self.fail:
            raise RuntimeError("boom")
        self.puts.append(Item)

    def query(self, **kwargs):
        if self.fail:
            raise RuntimeError("boom")
        self.queries.append(kwargs)
        if kwargs.get("Select") == "COUNT":
            return {"Count": self.count}
        return {"Items": self.items}


class FakeGuardrailClient:
    def __init__(self, actions=None, error=None):
        self.actions, self.error, self.calls = list(actions or ["NONE"]), error, []

    def apply_guardrail(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return {"action": self.actions.pop(0) if len(self.actions) > 1 else self.actions[0]}


class ModelTests(unittest.TestCase):
    def test_parse_valid(self):
        p = parse_plan_payload(json.loads(PLAN_JSON))
        self.assertEqual(p.priority, ["Ship deploy"])

    def test_parse_rejects_empty_priority(self):
        with self.assertRaises(ValidationError):
            parse_plan_payload({"priority": [], "schedule": ["x"], "focus_tip": "t", "motivation": "m"})

    def test_extract_json_from_fence(self):
        self.assertEqual(extract_json_object('```json\n{"a": 1}\n```'), {"a": 1})

    def test_extract_json_rejects_text(self):
        with self.assertRaises(ValueError):
            extract_json_object("no json here")


class BedrockTests(unittest.TestCase):
    def test_generates_plan_and_skips_reasoning_blocks(self):
        fake = FakeBedrock()
        plan = BedrockClient("eu.amazon.nova-2-lite-v1:0", "eu-west-1", fake).generate_plan("do things")
        self.assertEqual(plan.focus_tip, "Timebox the deploy.")
        self.assertEqual(fake.calls[0]["modelId"], "eu.amazon.nova-2-lite-v1:0")
        self.assertIn("<brain_dump>", fake.calls[0]["messages"][0]["content"][0]["text"])

    def test_invoke_failure_is_wrapped(self):
        with self.assertRaises(BedrockError):
            BedrockClient("m", "r", FakeBedrock(error=RuntimeError("x"))).generate_plan("t")

    def test_invalid_payload_is_wrapped(self):
        with self.assertRaises(BedrockError):
            BedrockClient("m", "r", FakeBedrock(text="not json")).generate_plan("t")


class GuardrailTests(unittest.TestCase):
    def test_disabled_does_nothing(self):
        Guardrail("", "", "").check("INPUT", "x")

    def test_intervention_blocks(self):
        g = Guardrail("gr", "1", "af-south-1", FakeGuardrailClient(["GUARDRAIL_INTERVENED"]))
        with self.assertRaises(GuardrailBlocked):
            g.check("INPUT", "x")

    def test_error_fails_closed(self):
        g = Guardrail("gr", "1", "af-south-1", FakeGuardrailClient(error=RuntimeError("x")))
        with self.assertRaises(GuardrailError):
            g.check("OUTPUT", "x")


class RepositoryTests(unittest.TestCase):
    def setUp(self):
        os.environ["TABLE_NAME"] = "t"

    def test_save_sets_ttl_and_user_key(self):
        t = FakeTable()
        repo = PlanRepository("t", t)
        plan = repo.save_plan("user-1", "tasks", PlanResult(["a"], ["b"], "c", "d"))
        item = t.puts[0]
        self.assertEqual(item["userId"], "user-1")
        self.assertTrue(item["sk"].endswith(plan.plan_id))
        self.assertGreater(item["expiresAt"], int(time.time()))

    def test_history_queries_only_the_user_newest_first(self):
        t = FakeTable()
        PlanRepository("t", t).list_recent_plans("user-1")
        q = t.queries[0]
        self.assertEqual(q["ExpressionAttributeValues"], {":u": "user-1"})
        self.assertFalse(q["ScanIndexForward"])

    def test_failure_is_wrapped(self):
        with self.assertRaises(RepositoryError):
            PlanRepository("t", FakeTable(fail=True)).save_plan("u1x", "t", PlanResult(["a"], ["b"], "c", "d"))


class IdentityTests(unittest.TestCase):
    def setUp(self):
        identity._KEY_CACHE.clear()
        self.priv, self.pub = _keypair()

    def token(self, **over):
        claims = {"sub": "user-123", "exp": int(time.time()) + 60}
        claims.update(over.pop("claims", {}))
        headers = {"kid": "abcdefgh-1234", "signer": SIGNER}
        headers.update(over)
        return jwt.encode(claims, self.priv, algorithm="ES256", headers=headers)

    def verify(self, token, signer=SIGNER):
        return identity.verify_alb_identity(token, expected_signer=signer, region="af-south-1",
                                            key_url_template="https://k/{region}/{kid}", fetch=lambda url: self.pub)

    def test_valid_token(self):
        self.assertEqual(self.verify(self.token()), "user-123")

    def test_wrong_signer_rejected(self):
        with self.assertRaises(identity.IdentityError):
            self.verify(self.token(signer="arn:other"))

    def test_expired_rejected(self):
        with self.assertRaises(identity.IdentityError):
            self.verify(self.token(claims={"exp": int(time.time()) - 10}))

    def test_forged_signature_rejected(self):
        other_priv, _ = _keypair()
        forged = jwt.encode({"sub": "user-123", "exp": int(time.time()) + 60}, other_priv, algorithm="ES256",
                            headers={"kid": "abcdefgh-1234", "signer": SIGNER})
        with self.assertRaises(identity.IdentityError):
            self.verify(forged)

    def test_non_es256_rejected(self):
        hs = jwt.encode({"sub": "user-123", "exp": int(time.time()) + 60}, "secret" * 8, algorithm="HS256",
                        headers={"kid": "abcdefgh-1234", "signer": SIGNER})
        with self.assertRaises(identity.IdentityError):
            self.verify(hs)

    def test_kid_cannot_inject_a_url(self):
        with self.assertRaises(identity.IdentityError):
            self.verify(self.token(kid="../../evil"))

    def test_empty_expected_signer_rejected(self):
        with self.assertRaises(identity.IdentityError):
            self.verify(self.token(), signer="")

    def test_http_event_user(self):
        event = {"requestContext": {"authorizer": {"jwt": {"claims": {"sub": "user-9"}}}}}
        self.assertEqual(identity.user_from_http_event(event), "user-9")

    def test_http_event_without_sub(self):
        with self.assertRaises(identity.IdentityError):
            identity.user_from_http_event({"requestContext": {}})


class HandlerTests(unittest.TestCase):
    def setUp(self):
        self.table = FakeTable()
        lf._repo = PlanRepository("t", self.table)
        lf._bedrock = BedrockClient("m", "r", FakeBedrock())
        lf._guardrail = Guardrail("", "", "")
        os.environ.pop("DAILY_PLAN_LIMIT", None)
        os.environ["AUTH_MODE"] = "jwt"
        self.addCleanup(os.environ.pop, "AUTH_MODE", None)

    def http_event(self, route, body=None):
        return {"routeKey": route, "body": json.dumps(body) if body is not None else None,
                "requestContext": {"authorizer": {"jwt": {"claims": {"sub": "user-1"}}}}}

    def test_generate_plan_http(self):
        r = lf.lambda_handler(self.http_event("POST /generate-plan", {"tasks": "ship"}), None)
        self.assertEqual(r["statusCode"], 200)
        self.assertEqual(self.table.puts[0]["userId"], "user-1")

    def test_empty_tasks_400(self):
        self.assertEqual(lf.lambda_handler(self.http_event("POST /generate-plan", {"tasks": " "}), None)["statusCode"], 400)

    def test_too_long_400(self):
        os.environ["MAX_TASKS_CHARS"] = "5"
        try:
            self.assertEqual(lf.lambda_handler(self.http_event("POST /generate-plan", {"tasks": "x" * 6}), None)["statusCode"], 400)
        finally:
            os.environ.pop("MAX_TASKS_CHARS")

    def test_daily_limit_429(self):
        self.table.count = 25
        self.assertEqual(lf.lambda_handler(self.http_event("POST /generate-plan", {"tasks": "ship"}), None)["statusCode"], 429)
        self.assertEqual(self.table.puts, [])

    def test_guardrail_block_422(self):
        lf._guardrail = Guardrail("gr", "1", "r", FakeGuardrailClient(["GUARDRAIL_INTERVENED"]))
        self.assertEqual(lf.lambda_handler(self.http_event("POST /generate-plan", {"tasks": "ship"}), None)["statusCode"], 422)

    def test_guardrail_error_503(self):
        lf._guardrail = Guardrail("gr", "1", "r", FakeGuardrailClient(error=RuntimeError("x")))
        self.assertEqual(lf.lambda_handler(self.http_event("POST /generate-plan", {"tasks": "ship"}), None)["statusCode"], 503)

    def test_bedrock_failure_502(self):
        lf._bedrock = BedrockClient("m", "r", FakeBedrock(error=RuntimeError("x")))
        self.assertEqual(lf.lambda_handler(self.http_event("POST /generate-plan", {"tasks": "ship"}), None)["statusCode"], 502)

    def test_persist_failure_returns_plan_with_warning(self):
        self.table.fail = False
        orig = self.table.put_item
        self.table.put_item = lambda Item: (_ for _ in ()).throw(RuntimeError("x"))
        r = lf.lambda_handler(self.http_event("POST /generate-plan", {"tasks": "ship"}), None)
        self.table.put_item = orig
        self.assertEqual(r["statusCode"], 200)
        self.assertIn("warning", json.loads(r["body"]))

    def test_history_is_scoped_to_caller(self):
        r = lf.lambda_handler(self.http_event("GET /history"), None)
        self.assertEqual(r["statusCode"], 200)
        self.assertEqual(self.table.queries[0]["ExpressionAttributeValues"], {":u": "user-1"})

    def test_unknown_route_404(self):
        self.assertEqual(lf.lambda_handler(self.http_event("DELETE /x"), None)["statusCode"], 404)

    def test_unsupported_event_400(self):
        self.assertEqual(lf.lambda_handler({"hello": 1}, None)["statusCode"], 400)

    def test_missing_identity_401(self):
        self.assertEqual(lf.lambda_handler({"routeKey": "GET /history", "requestContext": {}}, None)["statusCode"], 401)

    def test_alb_mode_refuses_api_gateway_shaped_events(self):
        """A caller with invoke rights must not be able to name a user by faking authorizer claims."""
        os.environ["AUTH_MODE"] = "alb"
        r = lf.lambda_handler(self.http_event("POST /generate-plan", {"tasks": "ship"}), None)
        self.assertEqual(r["statusCode"], 400)
        self.assertEqual(self.table.puts, [])

    def test_jwt_mode_refuses_direct_events(self):
        r = lf.lambda_handler({"action": "history", "oidcData": "anything"}, None)
        self.assertEqual(r["statusCode"], 400)

    def test_unset_mode_fails_closed(self):
        os.environ.pop("AUTH_MODE")
        self.assertEqual(lf.lambda_handler(self.http_event("GET /history"), None)["statusCode"], 400)

    def test_direct_invoke_without_valid_token_401(self):
        os.environ["AUTH_MODE"] = "alb"
        os.environ["ALB_ARN"] = SIGNER
        os.environ["ALB_REGION"] = "af-south-1"
        try:
            r = lf.lambda_handler({"action": "history", "oidcData": "garbage"}, None)
        finally:
            os.environ.pop("ALB_ARN")
            os.environ.pop("ALB_REGION")
        self.assertEqual(r["statusCode"], 401)

    def test_direct_invoke_with_valid_token(self):
        identity._KEY_CACHE.clear()
        priv, pub = _keypair()
        identity._KEY_CACHE["abcdefgh-1234"] = pub
        token = jwt.encode({"sub": "user-77", "exp": int(time.time()) + 60}, priv, algorithm="ES256",
                           headers={"kid": "abcdefgh-1234", "signer": SIGNER})
        os.environ["AUTH_MODE"] = "alb"
        os.environ["ALB_ARN"] = SIGNER
        os.environ["ALB_REGION"] = "af-south-1"
        try:
            r = lf.lambda_handler({"action": "generate_plan", "oidcData": token, "tasks": "ship"}, None)
        finally:
            os.environ.pop("ALB_ARN")
            os.environ.pop("ALB_REGION")
        self.assertEqual(r["statusCode"], 200)
        self.assertEqual(self.table.puts[0]["userId"], "user-77")


if __name__ == "__main__":
    unittest.main()
