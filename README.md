# Lab 11: RESTful Order Management Service & OpenAPI

## A. Thông tin chung

| Mục | Nội dung |
|---|---|
| Trường | Khoa Công nghệ Thông tin 2, Học viện Công nghệ Bưu chính Viễn thông - Phân viện Thành phố Hồ Chí Minh |
| Học phần | INT1405 Hệ thống Phân tán |
| Giảng viên | Lê Hà Thanh |
| Mã sinh viên | N23DCCN041 |
| Họ tên | Trần Cao Nguyên |
| Lớp | D23CQCN01-N |
| Email trường | n23dccn041@student.ptithcm.edu.vn |

## B. Thông tin bài tập

**Bài tập thuộc chương:** Lecture 11 - Web Services and SOA

### Đề bài như đã giao

**Practical Programming Lab: RESTful Web Service & OpenAPI Simulator**

Lab Assignment Overview

- Assignment Title: RESTful Order Management Service & OpenAPI Contract Simulator.
- Language: Python (Flask/FastAPI), Java (Spring Boot), or Go (Gin).
- Core Objective: Build a Richardson Level 2+ RESTful Web Service with OpenAPI 3.0 documentation.

Required Technical Features

1. Implement resource URIs (`/api/v1/orders`) mapping standard HTTP verbs (GET, POST, PUT, DELETE).
2. Enforce HTTP status codes (200 OK, 201 Created, 400 Bad Request, 404 Not Found, 409 Conflict).
3. Implement JWT-based Bearer Token authentication filter.
4. Include HATEOAS `_links` in response payloads for order state transitions (Pay, Cancel, Ship).
5. Export valid OpenAPI 3.0 YAML specification file.

Grading Rubric: RESTful Resource Design & HTTP Verb Semantics 35%, HATEOAS Hypermedia Links & State Transitions 25%, JWT Authentication Filter & Error Handling 25%, OpenAPI 3.0 Contract Specification & Documentation 15%.

### Đối chiếu yêu cầu với bài làm

| Yêu cầu | Thực hiện ở |
|---|---|
| URI và HTTP verb | `app.py` |
| Status code | `app.py` (bộ xử lý lỗi), `orders.py` (các lớp lỗi) |
| Bộ lọc JWT Bearer | `auth.py`, `require_jwt()` |
| `_links` cho Pay, Cancel, Ship | `orders.py`, `TRANSITIONS` và `available_actions()`; `app.py`, `present()` |
| OpenAPI 3.0 | [`openapi.yaml`](openapi.yaml), xem bằng Swagger UI tại `/docs` |
| Báo cáo thiết kế | [`docs/DESIGN_REPORT.pdf`](docs/DESIGN_REPORT.pdf) |

### Cài đặt

Cần Python 3.10 trở lên. Trên Linux/macOS thay `python` bằng `python3`.

```bash
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate      # Linux/macOS
pip install -r requirements.txt
```

### Chạy chương trình

```bash
python app.py                       # server tại http://127.0.0.1:5000
python demo.py                      # tự bật server ở cổng 5050 và chạy 19 kiểm tra qua HTTP
python demo.py --log logs/trace.txt # đồng thời ghi trace ra file
```

Khi server đang chạy, mở http://127.0.0.1:5000/docs để dùng Swagger UI (cần Internet để tải giao diện). Gọi `POST /api/v1/auth/token`, chép `access_token`, bấm **Authorize** rồi dán vào.

Tài khoản mẫu:

| Tên | Mật khẩu | Vai trò | Quyền |
|---|---|---|---|
| alice | alice123 | customer | Đơn của mình (101, 102) |
| bob | bob123 | customer | Đơn của mình (103) |
| staff | staff123 | staff | Mọi đơn, được giao hàng |

### Các endpoint

| Method | URI | Thành công | Lỗi riêng |
|---|---|---|---|
| POST | `/api/v1/auth/token` | 200 | 400, 401 |
| GET | `/api/v1/orders?status=` | 200 | 400 |
| POST | `/api/v1/orders` | 201 + `Location` | 400 |
| GET | `/api/v1/orders/{id}` | 200 | 404 |
| PUT | `/api/v1/orders/{id}` | 200 | 400, 404, 409 |
| DELETE | `/api/v1/orders/{id}` | 204 | 404, 409 |
| POST | `/api/v1/orders/{id}/pay` | 200 | 404, 409 |
| POST | `/api/v1/orders/{id}/cancel` | 200 | 404, 409 |
| POST | `/api/v1/orders/{id}/ship` | 200 | 403, 404, 409 |

Mọi endpoint đơn hàng trả 401 nếu thiếu token hoặc token sai. Dữ liệu mẫu: [`data/orders.json`](data/orders.json). Đơn hàng lưu trong bộ nhớ nên trở về dữ liệu mẫu khi khởi động lại. Trace mẫu: [`logs/sample_trace.txt`](logs/sample_trace.txt).

### Kiểm thử tự động

```bash
pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

9 test, trong đó hai test xác nhận `openapi.yaml` hợp lệ theo chuẩn OpenAPI 3.0 và khớp với các route và phản hồi thật.

### Ảnh chụp màn hình chương trình đã chạy

**demo.py: JWT, CRUD và status code**

![demo.py: JWT, CRUD và status code](screenshots/01-demo-jwt-crud.png)

**demo.py: HATEOAS và dòng tổng kết**

![demo.py: HATEOAS và dòng tổng kết](screenshots/02-demo-hateoas.png)

**Swagger UI tại /docs**

![Swagger UI tại /docs](screenshots/03-swagger-ui.png)

**Kết quả GET /api/v1/orders/102 có _links**

![Kết quả GET /api/v1/orders/102 có _links](screenshots/04-swagger-order.png)

**Kết quả unittest**

![Kết quả unittest](screenshots/05-unittest.png)
