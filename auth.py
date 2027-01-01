"""Xác thực JWT Bearer (HS256). Server không lưu phiên: mọi thông tin nằm trong token."""
import json
import os
import secrets
import time
from functools import wraps
from pathlib import Path

import jwt
from flask import current_app, g, request
from werkzeug.security import check_password_hash, generate_password_hash

ISSUER = "int1405-order-service"
_DUMMY_HASH = generate_password_hash("không ai dùng mật khẩu này")


class Unauthorized(Exception):
    pass


def load_users(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))["users"]


def default_secret():
    """Lấy từ biến môi trường; không có thì sinh ngẫu nhiên (token cũ hết giá trị khi khởi động lại)."""
    return os.environ.get("JWT_SECRET") or secrets.token_hex(32)


def issue_token(username, password):
    users = current_app.config["USERS"]
    user = users.get(username) if isinstance(username, str) else None
    # Vẫn băm khi không có user để thời gian phản hồi không tiết lộ tên nào tồn tại
    valid = check_password_hash(user["password_hash"] if user else _DUMMY_HASH, str(password))
    if not user or not valid:
        raise Unauthorized("Sai tên đăng nhập hoặc mật khẩu")
    now, lifetime = int(time.time()), current_app.config["TOKEN_LIFETIME"]
    token = jwt.encode({"iss": ISSUER, "sub": username, "role": user["role"],
                        "iat": now, "exp": now + lifetime},
                       current_app.config["JWT_SECRET"], algorithm="HS256")
    return token, lifetime


def require_jwt(view):
    """Bộ lọc xác thực: chạy trước mọi endpoint của đơn hàng."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        scheme, _, token = request.headers.get("Authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            raise Unauthorized("Thiếu header Authorization: Bearer <token>")
        try:
            claims = jwt.decode(token.strip(), current_app.config["JWT_SECRET"],
                                algorithms=["HS256"], issuer=ISSUER,     # cố định thuật toán, chặn alg=none
                                options={"require": ["exp", "sub", "role"]})
        except jwt.ExpiredSignatureError:
            raise Unauthorized("Token đã hết hạn") from None
        except jwt.InvalidTokenError:
            raise Unauthorized("Token không hợp lệ") from None
        g.user = {"name": claims["sub"], "role": claims["role"]}
        return view(*args, **kwargs)
    return wrapper
