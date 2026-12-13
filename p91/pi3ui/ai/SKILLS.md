# Thư viện kỹ năng chẩn đoán trên Pi

Một kỹ năng dùng các số đo đã có để chọn một lời khuyên. Người dùng duyệt biểu thức trên TFT hoặc quản trị viên duyệt trong phiên cục bộ. Quản trị viên xác nhận hiệu quả sau khi đối chiếu với tình trạng thực tế. Pi chỉ dùng lại lời khuyên đã được xác nhận. Việc thử biểu thức không in giấy, mở camera, thay đổi mạng hay cài đặt gói.

## Ví dụ với máy in

```python
'Kiểm tra khay giấy.' if paper_out and count >= 2 else 'Kiểm tra đèn báo.'
```

Giả sử ứng dụng cung cấp `paper_out = 1` và `count = 3`. Sau khi duyệt chạy thử, người vận hành thấy “Kiểm tra khay giấy.” Nếu kiểm tra trên máy cho thấy hướng dẫn này đúng, người vận hành có thể xác nhận thành công. Lần sau, với cùng ứng dụng và nhóm triệu chứng, thư viện chỉ trả lại hướng dẫn đó khi các số đo vẫn dẫn đến cùng kết quả. Nhánh “Kiểm tra đèn báo.” chưa được xác nhận nên không được tự động dùng lại.

## Các bước duyệt và hoàn tác

| Thao tác của quản trị viên | Trạng thái và tác dụng |
| --- | --- |
| Xem đề xuất bằng `review(id)` | `proposed` hiển thị mã đầy đủ, ứng dụng, nhóm triệu chứng, tiêu đề, biểu thức chuẩn hóa và SHA-256. Kiểm tra cả hai nhánh. |
| Duyệt chạy thử bằng `approve` | Lưu bản sao trước khi thử. Nếu tính được lời khuyên, chuyển sang `pending` để chờ kiểm chứng. |
| Xác nhận bằng `verify` | Chọn thành công khi đã kiểm chứng trên thiết bị. Chỉ trạng thái `verified` mới được tra cứu lại. |
| Xác nhận thất bại | Chuyển sang `failed`, xóa kết quả và ghi nhớ phương pháp đã thử. Lỗi tính toán khi chạy thử cũng được ghi nhận. |
| Hoàn tác bằng `rollback` | Kiểm tra bản sao, khôi phục riêng bản ghi ban đầu, đánh dấu `rolled_back` và ngừng dùng kết quả. Vẫn giữ dấu vết phương pháp thất bại. |

Ba thao tác chạy thử, xác nhận và hoàn tác cần quyền riêng cho từng lần. Tham số `authorized=True` là tín hiệu từ lớp quản trị sau khi xác thực người vận hành. Thư viện Python tự nó không xác định được người đang thao tác. Dữ liệu từ mô hình không có quyền đặt cờ này.

Bản sao chỉ bảo vệ bản ghi trong thư viện. Nếu người vận hành tự thay giấy, rút cáp hay đổi thiết lập ngoài thư viện, thao tác hoàn tác không phục hồi những thay đổi đó. Nếu bản sao thiếu hoặc sai giá trị kiểm tra, thư viện dừng hoàn tác và giữ nguyên bản ghi hiện tại.

## Biểu thức được chấp nhận

- Dùng một dòng dưới dạng `'lời khuyên A' if điều_kiện else 'lời khuyên B'`. Tên biến thực tế dùng chữ thường ASCII, chữ số và dấu gạch dưới, bắt đầu bằng chữ. Có thể lồng điều kiện trong các nhánh kết quả.
- Điều kiện dùng tên chỉ số có trong dữ liệu, số, giá trị đúng hoặc sai, ngoặc, phép so sánh, `and`, `or`, `not` và các phép tính `+`, `-`, `*`, `/`, `//`, `%`. Trình thông dịch riêng chỉ đi qua các nút cú pháp đã kiểm tra.
- Không hỗ trợ vòng lặp, gọi hàm, nạp mô-đun, gán biến, truy cập thuộc tính, truy cập theo chỉ số, nội suy chuỗi hay lệnh hệ thống. Mọi nhánh đều phải hợp lệ trước khi nhận đề xuất.
- Tối đa 64 chỉ số dạng số hoặc đúng sai. Mỗi số và kết quả tính trung gian phải hữu hạn, có trị tuyệt đối tối đa 10¹². Biểu thức tối đa 1.200 byte UTF-8, 96 nút và 12 mức lồng tính từ nút gốc. Tiêu đề tối đa 112 byte và mỗi lời khuyên tối đa 256 byte.
- Thư viện đối chiếu SHA-256 của biểu thức sau khi chuẩn hóa cú pháp. Đổi khoảng trắng, kiểu dấu nháy, chữ hoa trong lời khuyên hoặc viết `2.0` thay cho `2` không tạo thành phương pháp mới. Biểu thức tương đương về toán học nhưng viết khác cấu trúc vẫn có thể có mã khác. Cần xem lại phương pháp trước khi duyệt.

## Lưu trữ và quyền riêng tư

Kho riêng của dịch vụ có quyền `0700`, các tệp có quyền `0600`. Tài khoản đang chạy phải sở hữu kho. Tệp `library.json` giữ tối đa 192 bản ghi, kể cả các lần thất bại và hoàn tác. Mỗi bản ghi được chạy thử có một tệp `<id>.bak` riêng. Việc cập nhật dùng khóa thư mục, ghi tệp tạm và thay thế nguyên tử. Khi đầy, kho từ chối đề xuất mới để giữ lịch sử.

Thư viện không lưu bộ số đo đầu vào. Lớp dịch vụ có thể giữ riêng các chỉ số đã lọc để quản trị viên xem và duyệt. Chỉ dùng mã ứng dụng, nhãn triệu chứng ngắn và dữ liệu chẩn đoán đã bỏ định danh. Không đưa tên riêng, địa chỉ mạng, mật khẩu, khóa, nhật ký thô hay nội dung tài liệu vào đề xuất. Bộ lọc chặn một số mẫu nhạy cảm thông dụng nhưng không thể nhận biết mọi bí mật trong văn bản.

## Kiểm thử ngoại tuyến

Từ thư mục `pi3ui`, chạy `python3 -B -m unittest discover -s ai -p test_skills.py`. Các ca kiểm thử dùng thư mục tạm và số đo giả lập.
