"""Tầng nghiệp vụ: đơn hàng, máy trạng thái và kho lưu trong bộ nhớ. Không biết gì về HTTP.

    CREATED --pay--> PAID --ship--> SHIPPED
       \\--cancel--> CANCELLED
"""
import json
import threading
from pathlib import Path

# hành động -> (trạng thái yêu cầu, trạng thái mới, vai trò được phép)
TRANSITIONS = {
    "pay": ("CREATED", "PAID", {"customer", "staff"}),
    "cancel": ("CREATED", "CANCELLED", {"customer", "staff"}),
    "ship": ("PAID", "SHIPPED", {"staff"}),
}
EDITABLE = {"CREATED"}                      # trạng thái cho phép PUT
DELETABLE = {"CREATED", "CANCELLED"}        # trạng thái cho phép DELETE


class ValidationError(Exception):
    """Dữ liệu gửi lên sai -> 400"""


class NotFound(Exception):
    """Không có đơn, hoặc đơn của người khác -> 404"""


class Forbidden(Exception):
    """Vai trò không được làm hành động này -> 403"""


class Conflict(Exception):
    """Trạng thái hiện tại không cho phép -> 409"""


def validate_items(body):
    if not isinstance(body, dict):
        raise ValidationError("Body phải là một JSON object")
    unknown = set(body) - {"items"}
    if unknown:
        raise ValidationError(f"Trường không được phép: {', '.join(sorted(unknown))}")
    items = body.get("items")
    if not isinstance(items, list) or not items:
        raise ValidationError("'items' phải là danh sách không rỗng")
    result = []
    for i, item in enumerate(items):
        if not isinstance(item, dict) or set(item) != {"sku", "quantity", "unit_price"}:
            raise ValidationError(f"items[{i}] phải có đúng 3 trường sku, quantity, unit_price")
        sku, quantity, price = item["sku"], item["quantity"], item["unit_price"]
        if not isinstance(sku, str) or not sku.strip():
            raise ValidationError(f"items[{i}].sku phải là chuỗi không rỗng")
        if type(quantity) is not int or quantity < 1:   # type() để loại cả True/False
            raise ValidationError(f"items[{i}].quantity phải là số nguyên >= 1")
        if type(price) is not int or price < 0:
            raise ValidationError(f"items[{i}].unit_price phải là số nguyên (VND) >= 0")
        result.append({"sku": sku.strip(), "quantity": quantity, "unit_price": price})
    return result


class OrderStore:
    def __init__(self, seed_path=None):
        self.lock = threading.RLock()       # Flask xử lý nhiều request song song
        self.orders = {}
        if seed_path:
            for order in json.loads(Path(seed_path).read_text(encoding="utf-8")):
                self.orders[order["id"]] = order
        self.next_id = max(self.orders, default=100) + 1

    def _find(self, order_id, user):
        order = self.orders.get(order_id)
        # Đơn của người khác cũng báo 404 để không lộ rằng mã đơn đó tồn tại
        if order is None or (user["role"] != "staff" and order["customer"] != user["name"]):
            raise NotFound(f"Không tìm thấy đơn hàng {order_id}")
        return order

    def list(self, user, status=None):
        with self.lock:
            return [dict(o) for o in self.orders.values()
                    if (user["role"] == "staff" or o["customer"] == user["name"])
                    and (status is None or o["status"] == status)]

    def get(self, order_id, user):
        with self.lock:
            return dict(self._find(order_id, user))

    def create(self, body, user):
        items = validate_items(body)
        with self.lock:
            order = {"id": self.next_id, "customer": user["name"], "status": "CREATED", "items": items}
            self.orders[self.next_id] = order
            self.next_id += 1
            return dict(order)

    def replace(self, order_id, body, user):
        with self.lock:
            order = self._find(order_id, user)
            items = validate_items(body)
            if order["status"] not in EDITABLE:
                raise Conflict(f"Cannot modify {order['status'].lower()} order.")
            order["items"] = items
            return dict(order)

    def delete(self, order_id, user):
        with self.lock:
            order = self._find(order_id, user)
            if order["status"] not in DELETABLE:
                raise Conflict(f"Cannot delete {order['status'].lower()} order.")
            del self.orders[order_id]

    def transition(self, order_id, action, user):
        required, target, roles = TRANSITIONS[action]
        with self.lock:
            order = self._find(order_id, user)
            if user["role"] not in roles:
                raise Forbidden(f"Vai trò '{user['role']}' không được phép {action}")
            if order["status"] != required:
                raise Conflict(f"Cannot {action} {order['status'].lower()} order.")
            order["status"] = target
            return dict(order)


def available_actions(order, user):
    """Những hành động hợp lệ lúc này, dùng để sinh HATEOAS _links."""
    actions = [name for name, (required, _, roles) in TRANSITIONS.items()
               if order["status"] == required and user["role"] in roles]
    if order["status"] in EDITABLE:
        actions.append("update")
    if order["status"] in DELETABLE:
        actions.append("delete")
    return actions
