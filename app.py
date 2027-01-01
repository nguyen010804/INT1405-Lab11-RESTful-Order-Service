"""RESTful Order Management Service (Richardson Level 3).

    python app.py [--port 5000]
"""
import argparse
import logging
import sys
from pathlib import Path

from flask import Flask, Response, g, jsonify, request, send_file
from werkzeug.exceptions import HTTPException
from werkzeug.http import HTTP_STATUS_CODES

from auth import Unauthorized, default_secret, issue_token, load_users, require_jwt
from orders import (TRANSITIONS, Conflict, Forbidden, NotFound, OrderStore, ValidationError,
                    available_actions)

BASE = Path(__file__).parent
API = "/api/v1"
STATUSES = ("CREATED", "PAID", "SHIPPED", "CANCELLED")

SWAGGER_PAGE = """<!doctype html><html lang="vi"><head><meta charset="utf-8">
<title>Order Service API</title>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui.css"></head>
<body><div id="ui"></div>
<script src="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui-bundle.js"></script>
<script>SwaggerUIBundle({url: "/openapi.yaml", dom_id: "#ui"})</script></body></html>"""


def present(order):
    """Biểu diễn đơn hàng cho client: dữ liệu + tổng tiền + các bước đi tiếp hợp lệ."""
    href = f"{API}/orders/{order['id']}"
    links = {"self": {"href": href, "method": "GET"},
             "collection": {"href": f"{API}/orders", "method": "GET"}}
    for action in available_actions(order, g.user):
        if action in TRANSITIONS:
            links[action] = {"href": f"{href}/{action}", "method": "POST"}
        else:
            links[action] = {"href": href, "method": {"update": "PUT", "delete": "DELETE"}[action]}
    total = sum(i["quantity"] * i["unit_price"] for i in order["items"])
    return {**order, "total": total, "_links": links}


def json_body():
    """Đọc JSON; sai Content-Type hay sai cú pháp đều là lỗi 400 của client."""
    body = request.get_json(silent=True)
    if body is None:
        raise ValidationError("Body phải là JSON hợp lệ (Content-Type: application/json)")
    return body


def create_app(**overrides):
    app = Flask(__name__)
    app.json.ensure_ascii = False
    app.json.sort_keys = False
    app.config.update(JWT_SECRET=default_secret(), TOKEN_LIFETIME=3600,
                      USERS=load_users(BASE / "data" / "users.json"),
                      SEED=BASE / "data" / "orders.json", TRACE=True)
    app.config.update(overrides)
    store = OrderStore(app.config["SEED"])

    # ---------- xác thực ----------
    @app.post(f"{API}/auth/token")
    def create_token():
        body = json_body()
        if not isinstance(body, dict) or not {"username", "password"} <= set(body):
            raise ValidationError("Cần có username và password")
        token, lifetime = issue_token(body["username"], body["password"])
        g.note = "JWT issued."
        response = jsonify(access_token=token, token_type="Bearer", expires_in=lifetime)
        response.headers["Cache-Control"] = "no-store"
        return response

    # ---------- đơn hàng ----------
    @app.get(f"{API}/orders")
    @require_jwt
    def list_orders():
        status = request.args.get("status")
        if status is not None and status not in STATUSES:
            raise ValidationError(f"status phải là một trong {', '.join(STATUSES)}")
        orders = [present(o) for o in store.list(g.user, status)]
        g.note = f"{len(orders)} orders returned."
        return jsonify(count=len(orders), orders=orders, _links={
            "self": {"href": f"{API}/orders", "method": "GET"},
            "create": {"href": f"{API}/orders", "method": "POST"}})

    @app.post(f"{API}/orders")
    @require_jwt
    def create_order():
        order = store.create(json_body(), g.user)
        g.note = f"Order {order['id']} created."
        return jsonify(present(order)), 201, {"Location": f"{API}/orders/{order['id']}"}

    @app.get(f"{API}/orders/<int:order_id>")
    @require_jwt
    def get_order(order_id):
        order = store.get(order_id, g.user)
        g.note = "Payload + HATEOAS _links returned."
        return jsonify(present(order))

    @app.put(f"{API}/orders/<int:order_id>")
    @require_jwt
    def replace_order(order_id):
        order = store.replace(order_id, json_body(), g.user)
        g.note = "Order items replaced."
        return jsonify(present(order))

    @app.delete(f"{API}/orders/<int:order_id>")
    @require_jwt
    def delete_order(order_id):
        store.delete(order_id, g.user)
        g.note = "Order deleted."
        return "", 204

    def transition_view(action):
        @require_jwt
        def view(order_id):
            order = store.transition(order_id, action, g.user)
            g.note = f"JWT Validated | State Updated to {order['status']}."
            return jsonify(present(order))
        return view

    for action in TRANSITIONS:
        app.add_url_rule(f"{API}/orders/<int:order_id>/{action}", f"{action}_order",
                         transition_view(action), methods=["POST"])

    # ---------- tài liệu ----------
    @app.get("/openapi.yaml")
    def openapi_spec():
        return send_file(BASE / "openapi.yaml", mimetype="application/yaml")

    @app.get("/docs")
    def swagger_ui():
        return SWAGGER_PAGE

    # ---------- lỗi: luôn trả JSON cùng một khuôn ----------
    def fail(status, code, message, headers=None):
        g.note = message
        return jsonify(error={"code": code, "message": message}), status, headers or {}

    for error_type, status, code in ((ValidationError, 400, "BAD_REQUEST"),
                                     (Forbidden, 403, "FORBIDDEN"), (NotFound, 404, "NOT_FOUND"),
                                     (Conflict, 409, "CONFLICT")):
        app.register_error_handler(
            error_type, lambda e, status=status, code=code: fail(status, code, str(e)))

    @app.errorhandler(Unauthorized)
    def unauthorized(error):
        return fail(401, "UNAUTHORIZED", str(error), {"WWW-Authenticate": "Bearer"})

    @app.errorhandler(HTTPException)
    def http_error(error):                  # 404 sai URL, 405 sai method, 500...
        headers = {k: v for k, v in error.get_headers() if k == "Allow"}
        return fail(error.code, error.name.upper().replace(" ", "_"), error.description, headers)

    @app.after_request
    def trace(response: Response):
        if app.config["TRACE"]:
            status = f"{response.status_code} {HTTP_STATUS_CODES[response.status_code]}"
            print(f"[HTTP {request.method} {request.path}] -> {status} | {g.get('note', '')}",
                  flush=True)
        return response

    return app


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Order Management Service")
    parser.add_argument("--port", type=int, default=5000)
    args = parser.parse_args()
    logging.getLogger("werkzeug").setLevel(logging.ERROR)   # đã có trace riêng
    print(f"Order Service: http://127.0.0.1:{args.port}{API}/orders | "
          f"Swagger UI: http://127.0.0.1:{args.port}/docs", flush=True)
    create_app().run(host="127.0.0.1", port=args.port, threaded=True)
