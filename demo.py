"""Tự bật server ở cổng 5050, chạy một chuỗi request thật qua HTTP và kiểm tra status code.

    python demo.py [--log logs/trace.txt]
"""
import argparse
import json
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

PORT = 5050
BASE = f"http://127.0.0.1:{PORT}"
ORDERS = "/api/v1/orders"
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

parser = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
parser.add_argument("--log", help="ghi trace ra file")
log_path = parser.parse_args().log
log_file = open(log_path, "w", encoding="utf-8") if log_path else None
passed = failed = 0


def say(text):
    print(text, flush=True)
    if log_file:
        log_file.write(text + "\n")


def http(method, path, token=None, body=None):
    request = urllib.request.Request(BASE + path, method=method)
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    if body is not None:
        request.add_header("Content-Type", "application/json")
        request.data = json.dumps(body).encode()
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            raw, status = response.read(), response.status
    except urllib.error.HTTPError as error:
        raw, status = error.read(), error.code
    return status, json.loads(raw) if raw else None


def check(what, expected, method, path, token=None, body=None):
    global passed, failed
    status, data = http(method, path, token, body)
    time.sleep(0.03)                        # để dòng trace của server in ra trước
    good = status == expected
    passed, failed = passed + good, failed + (not good)
    say(f"   {'PASS' if good else 'FAIL'} {what}: mong đợi {expected}, nhận {status}")
    return data


def links(order):
    say(f"   _links ở trạng thái {order['status']}: {', '.join(order['_links'])}")


server = subprocess.Popen([sys.executable, str(Path(__file__).parent / "app.py"), "--port", str(PORT)],
                          stdout=subprocess.PIPE, text=True, encoding="utf-8")
threading.Thread(target=lambda: [say("SERVER " + line.rstrip()) for line in server.stdout],
                 daemon=True).start()
try:
    for _ in range(100):
        try:
            socket.create_connection(("127.0.0.1", PORT), timeout=1).close()
            break                           # server đã sẵn sàng nhận kết nối
        except OSError:
            time.sleep(0.1)
    else:
        raise SystemExit("Server không khởi động được")

    say("\n=== 1. JWT ===")
    check("không có token", 401, "GET", ORDERS)
    check("token giả", 401, "GET", ORDERS, "abc.def.ghi")
    check("sai mật khẩu", 401, "POST", "/api/v1/auth/token", None, {"username": "alice", "password": "x"})
    alice = check("đăng nhập alice", 200, "POST", "/api/v1/auth/token", None,
                  {"username": "alice", "password": "alice123"})["access_token"]
    staff = check("đăng nhập staff", 200, "POST", "/api/v1/auth/token", None,
                  {"username": "staff", "password": "staff123"})["access_token"]

    say("\n=== 2. CRUD và status code ===")
    check("xem đơn 102", 200, "GET", f"{ORDERS}/102", alice)
    check("đơn không tồn tại", 404, "GET", f"{ORDERS}/999", alice)
    check("đơn của bob", 404, "GET", f"{ORDERS}/103", alice)
    item = {"sku": "CB-9", "quantity": 3, "unit_price": 40000}
    new = check("tạo đơn", 201, "POST", ORDERS, alice, {"items": [item]})
    check("số lượng âm", 400, "POST", ORDERS, alice, {"items": [{**item, "quantity": -1}]})
    check("sửa đơn vừa tạo", 200, "PUT", f"{ORDERS}/{new['id']}", alice, {"items": [{**item, "quantity": 5}]})
    check("xóa đơn vừa tạo", 204, "DELETE", f"{ORDERS}/{new['id']}", alice)

    say("\n=== 3. HATEOAS: client đi theo _links, không tự ghép URL ===")
    order = check("xem đơn 102", 200, "GET", f"{ORDERS}/102", alice)
    links(order)
    pay = order["_links"]["pay"]
    order = check("theo link 'pay'", 200, pay["method"], pay["href"], alice)
    links(order)
    check("trả tiền lần hai", 409, pay["method"], pay["href"], alice)
    check("xóa đơn đã trả tiền", 409, "DELETE", f"{ORDERS}/102", alice)
    check("alice tự giao hàng", 403, "POST", f"{ORDERS}/102/ship", alice)
    order = check("staff xem đơn 102", 200, "GET", f"{ORDERS}/102", staff)
    links(order)
    ship = order["_links"]["ship"]
    order = check("theo link 'ship'", 200, ship["method"], ship["href"], staff)
    links(order)

    say(f"\n=== TỔNG KẾT: {passed}/{passed + failed} kiểm tra đạt ===")
finally:
    server.terminate()
    server.wait()
raise SystemExit(1 if failed else 0)
