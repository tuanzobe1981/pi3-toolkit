# Cấu hình GPT API trên Pi

V08 kết nối trực tiếp đến OpenAI qua HTTPS. Chỉ cần một tệp khóa API để dùng GPT. Sau khi cài khóa, tải danh sách model trong menu AI và chọn model GPT hỗ trợ chẩn đoán bằng văn bản.

## Đặt khóa trên Pi

Quản trị viên tạo các mục sau cho dịch vụ chạy bằng tài khoản `pi3ai`.

| Đường dẫn | Chủ sở hữu | Quyền |
| --- | --- | --- |
| Thư mục `/etc/pi3ai` | `root:pi3ai` | `0750` |
| Tệp `/etc/pi3ai/openai.key` | `root:pi3ai` | `0640` |

Tệp khóa chứa một dòng mã truy cập OpenAI dạng ASCII, không có dấu ngoặc kép và không thêm tiền tố `Bearer`. Tạo tệp với quyền phù hợp trước khi nhập khóa. Dùng trình soạn thảo của quản trị viên trên Pi. Giữ khóa ngoài lịch sử lệnh, ảnh màn hình, nhật ký và gói cập nhật. Chỉ cấp quyền thành viên nhóm `pi3ai` cho tài khoản dịch vụ cần đọc khóa.

Dịch vụ đọc tệp trước mỗi yêu cầu. Trình kết nối từ chối liên kết tượng trưng, tệp có liên kết cứng bổ sung, tệp khóa sai chủ sở hữu hoặc sai quyền và thư mục cho phép nhóm hay người khác ghi. Hàm `provider.key_ready()` kiểm tra cục bộ quyền đọc và định dạng. Muốn kiểm tra quyền truy cập API, tải danh sách model từ menu. Khóa có thể đọc được vẫn có thể hết hạn, thiếu quyền hoặc hết hạn mức.

## Chọn model và nhận chẩn đoán

- `Client('openai').models()` gửi một yêu cầu `GET https://api.openai.com/v1/models` và chờ tối đa 12 giây. Trình kết nối nhận tối đa 2.048 tên GPT. Menu trên Pi lưu tối đa 256 tên.
- `provider.allowed_model(s)` lọc theo tên các dòng GPT đa dụng cho văn bản và các bản có ngày phát hành. Bộ lọc áp dụng cả lúc tải danh sách và lúc gửi yêu cầu. Các model chuyên ảnh, âm thanh, phiên âm, thời gian thực và nhúng văn bản không xuất hiện. Tên hợp lệ chưa bảo đảm model hỗ trợ mọi tham số hoặc tài khoản có quyền sử dụng.
- `Client('openai').ask(model, instructions, payload)` gửi một yêu cầu `POST https://api.openai.com/v1/responses` và chờ tối đa 35 giây. AI Core có thể hỏi thêm khi cần chỉ số khác. Mỗi lượt có thể phát sinh phí.
- Dữ liệu gửi gồm tên model, hướng dẫn và nội dung JSON mà AI Core cung cấp. Chỉ gửi các chỉ số đã chọn. Giữ mật khẩu, ảnh, nội dung tệp và nhật ký thô ngoài dữ liệu chẩn đoán.
- Mỗi yêu cầu đặt `store=false`, `stream=false` và giới hạn 1.024 token đầu ra. Chính sách lưu dữ liệu của OpenAI vẫn áp dụng. Giới hạn thân yêu cầu 32 KiB, phản hồi 512 KiB và văn bản trả về 16 KiB UTF-8.
- Trình kết nối kiểm tra chứng chỉ TLS, bỏ qua proxy từ môi trường và từ chối chuyển hướng. Trình kết nối chỉ trả văn bản, không thực thi nội dung nhận được. Khi hết thời gian, máy chủ có thể đã nhận yêu cầu. Trình kết nối không tự gửi lại.

## Hủy yêu cầu

AI Core có thể truyền một `threading.Event` riêng cho từng tác vụ qua `Client('openai', cancel=event)`. Khi gọi `event.set()`, trình kết nối dừng chờ danh sách model hoặc câu trả lời, ngắt kết nối đang mở và bỏ qua kết quả đến muộn. Trong lúc chờ, trình kết nối kiểm tra tín hiệu hủy mỗi 50 mili giây. Nếu hệ thống còn đang phân giải tên miền, tác vụ cũ sẽ dừng trước khi gửi yêu cầu HTTP. Với yêu cầu đã gửi, máy chủ có thể tiếp tục xử lý và tính phí.

## Xử lý lỗi

`ProviderError.code` chỉ trả mã ngắn để giao diện xử lý. Trình kết nối bỏ qua nội dung lỗi từ máy chủ.

| Mã | Việc cần kiểm tra |
| --- | --- |
| `config`, `key` | Tên `openai`, đường dẫn, nội dung, chủ sở hữu và quyền của tệp khóa |
| `auth`, `ratelimit` | Quyền truy cập hoặc giới hạn sử dụng của tài khoản |
| `timeout`, `network` | Kết nối Internet, đồng hồ trên Pi, chứng chỉ và trạng thái dịch vụ |
| `canceled` | Tác vụ đã hủy. Chỉ bắt đầu lượt mới khi người dùng yêu cầu. |
| `model`, `payload` | Tên model GPT, kiểu dữ liệu và kích thước nội dung gửi |
| `upstream`, `response` | Khả năng tương thích của model và phản hồi đầy đủ dạng JSON |

Từ thư mục `pi3ui`, chạy `python3 -B -m unittest discover -s ai -p test_provider.py` để kiểm tra bằng dữ liệu giả lập. Bài kiểm tra này không dùng khóa thật và không gửi yêu cầu đến OpenAI.

Tham khảo tài liệu chính thức về [các dòng GPT](https://developers.openai.com/api/docs/models), [danh sách model](https://developers.openai.com/api/reference/resources/models/methods/list/) và [Responses API](https://developers.openai.com/api/reference/resources/responses/methods/create/).
