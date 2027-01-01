# Báo cáo thiết kế Lab 11: RESTful Order Service và OpenAPI

**Học phần:** INT1405 Hệ thống Phân tán. **Chương:** Lecture 11. **Sinh viên:** Trần Cao Nguyên, N23DCCN041, D23CQCN01-N. **Giảng viên:** Lê Hà Thanh.

## 1. Kiến trúc

```
HTTP request
    |
app.py      định tuyến, status code, _links, xử lý lỗi
    |-- auth.py     kiểm tra JWT, đặt g.user
    |-- orders.py   nghiệp vụ, máy trạng thái, kho lưu trong bộ nhớ
openapi.yaml  hợp đồng API, phục vụ tại /openapi.yaml và /docs
```

`orders.py` không biết gì về HTTP. Nó chỉ ném các lỗi nghiệp vụ (`ValidationError`, `NotFound`, `Forbidden`, `Conflict`), còn `app.py` đổi chúng thành 400, 404, 403, 409 ở một chỗ duy nhất.

## 2. Tài nguyên và HTTP verb

| Verb | Ý nghĩa | Safe | Idempotent |
|---|---|---|---|
| GET | Đọc đơn hoặc danh sách | Có | Có |
| POST `/orders` | Tạo đơn, trả 201 và `Location` | Không | Không |
| PUT `/orders/{id}` | Thay toàn bộ `items` | Không | Có |
| DELETE `/orders/{id}` | Xóa đơn, trả 204 | Không | Có |
| POST `/orders/{id}/pay` | Chuyển trạng thái | Không | Không |

Pay, Cancel, Ship là hành động có quy tắc nghiệp vụ, không phải sửa dữ liệu tùy ý. Vì vậy chúng là tài nguyên con nhận POST, thay vì để client PUT trường `status`. Gửi `status` trong body sẽ nhận 400.

DELETE lần hai trả 404. Việc này vẫn idempotent, vì idempotent nói về trạng thái trên server chứ không phải về status code.

## 3. Máy trạng thái và HATEOAS

```
CREATED --pay--> PAID --ship (chỉ staff)--> SHIPPED
   \--cancel--> CANCELLED
```

Bảng `TRANSITIONS` trong `orders.py` dùng cho hai việc: kiểm tra hành động và sinh `_links`. Nhờ dùng chung một bảng, link xuất hiện khi và chỉ khi hành động được phép ở trạng thái và vai trò đó.

| Trạng thái | `_links` cho customer | Thêm cho staff |
|---|---|---|
| CREATED | pay, cancel, update, delete | |
| PAID | | ship |
| SHIPPED | | |
| CANCELLED | delete | |

Mọi đơn đều có thêm `self` và `collection`. `demo.py` thanh toán và giao hàng bằng cách đọc `href` và `method` từ `_links`, không tự ghép URL. Với `_links`, dịch vụ đạt Richardson Level 3, cao hơn mức Level 2 mà đề yêu cầu.

## 4. Xác thực và phân quyền

- Token ký HS256, có `sub`, `role`, `iat`, `exp`, `iss`. Server không lưu phiên, đúng ràng buộc stateless của REST.
- Khi giải mã, thuật toán được cố định là HS256 để chặn kiểu tấn công đổi `alg` thành `none`.
- Khóa ký lấy từ biến môi trường `JWT_SECRET`. Nếu không có thì sinh ngẫu nhiên, không ghi cứng trong mã nguồn.
- 401 là chưa xác thực được, 403 là đã biết là ai nhưng không đủ quyền.
- Customer xem đơn của người khác nhận 404 thay vì 403, để không lộ rằng mã đơn đó tồn tại.
- Mật khẩu lưu dạng băm có salt.

## 5. Hợp đồng OpenAPI

`openapi.yaml` theo OpenAPI 3.0.3, mô tả mọi endpoint, schema và mã lỗi. Hai unittest giữ cho hợp đồng không lệch với mã nguồn: một test kiểm tra file hợp lệ và danh sách route khớp hai chiều với ứng dụng, một test đối chiếu phản hồi thật với schema.

## 6. Kết quả

`demo.py` chạy 19 kiểm tra qua HTTP thật, tất cả đạt, gồm đủ các mã 200, 201, 204, 400, 401, 403, 404, 409. Bộ unittest 9 test cũng đạt.

## 7. Hạn chế

- Đơn hàng lưu trong bộ nhớ, mất khi khởi động lại và không chạy được nhiều server song song. Bản dùng thật cần cơ sở dữ liệu.
- Token bị lộ vẫn dùng được tới khi hết hạn (1 giờ) vì không có danh sách thu hồi.
- Demo dùng HTTP trần. Khi triển khai phải có HTTPS vì Bearer token ai cầm cũng dùng được.
- Server tích hợp của Flask chỉ dành cho phát triển.
