"""Chạy:  python -m unittest discover -s tests -v
Hai test OpenAPI cần:  pip install -r requirements-dev.txt  (thiếu thì tự bỏ qua)."""
import re
import sys
import time
import unittest
from pathlib import Path

import jwt

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import create_app
from auth import ISSUER

try:
    import yaml
    from openapi_spec_validator import validate
except ImportError:
    yaml = None

ITEM = {"sku": "A", "quantity": 2, "unit_price": 100}
SECRET = "khoa-bi-mat-chi-dung-trong-test-0123456789"


class ApiTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TRACE=False, JWT_SECRET=SECRET)
        self.http = self.app.test_client()

    def token(self, sub="alice", role="customer", exp=60, secret=SECRET, alg="HS256"):
        return jwt.encode({"iss": ISSUER, "sub": sub, "role": role, "exp": time.time() + exp}, secret, alg)

    def call(self, method, path, status, token=None, **kwargs):
        headers = {"Authorization": f"Bearer {token or self.token()}"}
        r = self.http.open("/api/v1/orders" + path, method=method, headers=headers, **kwargs)
        self.assertEqual(r.status_code, status, r.get_data(as_text=True))
        return r

    def test_login(self):
        ok = self.http.post("/api/v1/auth/token", json={"username": "alice", "password": "alice123"})
        self.call("GET", "", 200, ok.json["access_token"])
        for body, status in [({"username": "alice", "password": "x"}, 401), ({"username": "z", "password": "x"}, 401),
                             ({"username": ["a"], "password": 1}, 401), ({}, 400), ([], 400)]:
            self.assertEqual(self.http.post("/api/v1/auth/token", json=body).status_code, status)

    def test_bad_tokens(self):
        r = self.http.get("/api/v1/orders")
        self.assertEqual((r.status_code, r.headers["WWW-Authenticate"]), (401, "Bearer"))
        for bad in ("rác", self.token(exp=-1), self.token(secret="x" * 40), self.token(secret=None, alg="none")):
            self.call("GET", "", 401, bad.encode("utf-8").decode("latin-1"))

    def test_create_read_replace_delete(self):
        r = self.call("POST", "", 201, json={"items": [ITEM]})
        path = "/" + r.headers["Location"].rsplit("/", 1)[1]
        self.assertEqual(r.json["total"], 200)
        self.assertEqual(self.call("GET", path, 200).json, r.json)
        for _ in range(2):                              # PUT idempotent
            self.assertEqual(self.call("PUT", path, 200, json={"items": [{**ITEM, "quantity": 5}]}).json["total"], 500)
        self.call("DELETE", path, 204)
        self.call("DELETE", path, 404)

    def test_bad_input(self):
        bad = [{}, [], {"items": []}, {"items": "x"}, {"items": [1]}, {"items": [{"sku": "A"}]},
               {"items": [ITEM], "status": "PAID"}, *[{"items": [{**ITEM, **change}]} for change in (
                   {"quantity": 0}, {"quantity": True}, {"quantity": 1.5}, {"unit_price": -1}, {"sku": " "})]]
        for body in bad:
            self.call("POST", "", 400, json=body)
        self.call("POST", "", 400, data="{hỏng", content_type="application/json")
        self.call("GET", "?status=XYZ", 400)

    def test_state_machine_and_links(self):
        def names(token=None):
            return set(self.call("GET", "/102", 200, token).json["_links"]) - {"self", "collection"}
        staff = self.token("staff", "staff")
        self.assertEqual(names(), {"pay", "cancel", "update", "delete"})
        self.call("POST", "/102/ship", 409, staff)
        self.assertEqual(self.call("POST", "/102/pay", 200).json["status"], "PAID")
        self.assertEqual((names(), names(staff)), (set(), {"ship"}))
        for method, path in [("POST", "/pay"), ("POST", "/cancel"), ("DELETE", "")]:
            self.call(method, "/102" + path, 409)
        self.call("PUT", "/102", 409, json={"items": [ITEM]})
        self.call("POST", "/102/ship", 403)
        self.assertEqual(self.call("POST", "/102/ship", 200, staff).json["status"], "SHIPPED")
        self.assertEqual(names(staff), set())

    def test_customers_are_isolated(self):
        self.assertEqual({o["customer"] for o in self.call("GET", "", 200).json["orders"]}, {"alice"})
        for method, path in [("GET", ""), ("DELETE", ""), ("POST", "/pay"), ("POST", "/ship")]:
            self.call(method, "/103" + path, 404)
        self.assertEqual(self.call("GET", "", 200, self.token("staff", "staff")).json["count"], 3)

    def test_errors_are_json(self):
        self.assertEqual(self.http.get("/khong-co").json["error"]["code"], "NOT_FOUND")
        r = self.call("PATCH", "/102", 405)
        self.assertIn("PUT", r.headers["Allow"])

    @unittest.skipUnless(yaml, "thiếu requirements-dev.txt")
    def test_openapi_is_valid_and_matches_code(self):
        spec = yaml.safe_load(self.http.get("/openapi.yaml").data)
        validate(spec)
        self.assertTrue(spec["openapi"].startswith("3.0"))
        documented = {(p, m.upper()) for p, ops in spec["paths"].items() for m in ops if m != "parameters"}
        actual = {(re.sub(r"<int:(\w+)>", r"{\1}", r.rule), m) for r in self.app.url_map.iter_rules()
                  if r.rule.startswith("/api/") for m in r.methods - {"HEAD", "OPTIONS"}}
        self.assertEqual(documented, actual)

    @unittest.skipUnless(yaml, "thiếu requirements-dev.txt")
    def test_responses_match_schema(self):
        from openapi_schema_validator import OAS30Validator
        spec = yaml.safe_load(self.http.get("/openapi.yaml").data)
        def check(name, data):
            OAS30Validator({"$ref": f"#/components/schemas/{name}", "components": spec["components"]}).validate(data)
        check("OrderList", self.call("GET", "", 200).json)
        check("Order", self.call("GET", "/102", 200).json)
        check("Error", self.call("GET", "/999", 404).json)


if __name__ == "__main__":
    unittest.main()
