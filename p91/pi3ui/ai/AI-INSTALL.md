# Cài dịch vụ AI của Pi 3B+ V08

Trình cài chỉ dùng cho bo Pi 3B+ và hệ điều hành armhf đã xác định trong gói. Dịch vụ `pi3ai` chạy bằng tài khoản hệ thống riêng, không có phiên đăng nhập. Cài dịch vụ và cập nhật giao diện TFT là hai thao tác độc lập. Các lệnh bên dưới không khởi động lại Pi, không đổi cài đặt mạng và không khởi động lại TFT.

## Xem kế hoạch và cài lần đầu

Trong thư mục `pi3ui` đã xác minh, thay giá trị `PIN` bằng 64 ký tự SHA-256 của chính tệp `SHA256SUMS` ghi trong hướng dẫn đi kèm bản phát hành. Hãy xác minh gói trước khi chạy bất kỳ tệp nào với quyền quản trị. Giữ nguyên bản gói đã xác minh để có thể hoàn tác.

```sh
PIN='THAY_BANG_SHA256_CUA_SHA256SUMS'
sudo /usr/bin/python3 -I -B ai/install.py plan --manifest-sha256 "$PIN"
```

Chỉ chạy bước tiếp theo khi thấy `PLAN OK`. Nếu báo có dịch vụ hoặc tệp cùng tên, giữ nguyên hiện trạng và kiểm tra nguồn gốc. Trình cài không thực hiện nâng cấp đè lên dịch vụ đang có.

```sh
sudo /usr/bin/python3 -I -B ai/install.py apply --manifest-sha256 "$PIN"
```

Trình cài kiểm tra các tệp AI và quyền truy cập, tạo tài khoản `pi3ai`, cài bốn tệp Python trong `/opt/pi3ai` và cài `/etc/systemd/system/pi3ai.service`. Sau khi bật dịch vụ, nó kiểm tra trạng thái hoạt động, tệp `/run/pi3ai/state` và socket cục bộ `/run/pi3ai/control.sock`. Nếu khởi động thất bại, trình cài thử gỡ phần vừa cài và dừng khi gặp nội dung không khớp.

## Nạp khóa OpenAI

Nếu quy trình triển khai đã nạp khóa tự động qua `provision`, bỏ qua bước nhập tay. Quy trình tự động chỉ nhận một tệp riêng tư qua đầu vào chuẩn, quyền `0600`, chủ sở hữu là root hoặc người gọi sudo và không có liên kết cứng bổ sung. Nó giữ nguyên khóa đã trùng và từ chối thay khóa khác. Không truyền khóa qua tham số dòng lệnh, biến môi trường, tin nhắn, lịch sử lệnh hoặc nhật ký.

Khi cần nhập thủ công hoặc thay khóa, dùng phiên quản trị tương tác có TTY. Ký tự được ẩn. Nếu đã có khóa, phải xác nhận thay bằng cách nhập `THAY` trước khi nhập khóa mới hai lần.

```sh
sudo /usr/bin/python3 -I -B ai/install.py set-key --manifest-sha256 "$PIN"
```

Sau **một trong hai cách nạp khóa**, khởi động lại riêng dịch vụ AI để màn hình nhận trạng thái mới. Thực hiện lúc dịch vụ đang rảnh.

```sh
sudo systemctl restart pi3ai.service
sudo systemctl is-active pi3ai.service
sudo systemctl is-enabled pi3ai.service
```

Kết quả mong đợi là `active` và `enabled`. Khóa được giữ ở `/etc/pi3ai/openai.key` với chủ sở hữu `root:pi3ai` và quyền `0640`. Việc cài, nạp khóa và khởi động lại không gửi yêu cầu tới API. Dùng menu AI để tải danh sách GPT khi cần xác nhận quyền truy cập. Xem [thông tin kết nối GPT](PROVIDER.md) và [cách duyệt kỹ năng](SKILLS.md).

## Dùng trợ lý trong ứng dụng

**Chọn Ngoại tuyến trong menu AI trước khi mở trợ lý nếu muốn giữ dữ liệu trên Pi.** Dịch vụ ghi nhớ lựa chọn này qua các lần khởi động. Khi có khóa đọc được và chưa có lựa chọn đã lưu, dịch vụ chọn mặc định `gpt-4.1-mini`. Tài khoản phải có quyền dùng model đã chọn.

Khi người dùng mở trợ lý trong một ứng dụng, Pi bắt đầu chẩn đoán ngay. Nếu đang chọn GPT và khóa dùng được, lần mở này có thể phát sinh phí. Mỗi thao tác chẩn đoán, kiểm tra, giải thích, lập kế hoạch sửa hoặc kiểm tra thêm gửi tối đa một yêu cầu GPT. Các gợi ý tiếp theo chỉ xuất hiện để người dùng chọn. Trợ lý không tự gửi thêm yêu cầu theo gợi ý. Menu AI độc lập vẫn có bước xác nhận trước khi chẩn đoán.

Pi chỉ gửi loại ứng dụng, trạng thái, thao tác đã chọn và các chỉ số số học được phép. Ví dụ, trên màn hình nhập mật khẩu Wi-Fi, Pi biết loại ô nhập đang mở và không nhận nội dung hoặc độ dài mật khẩu. Các phép đo bổ sung có thể gồm nhiệt độ, dung lượng trống hoặc tình trạng đường truyền trên Pi. Dịch vụ không chuyển ảnh màn hình, tên tệp, mã ghép, địa chỉ IP, địa chỉ MAC hay nội dung người dùng nhập cho GPT.

Khi thiếu khóa hoặc không nhận được phản hồi hợp lệ, trợ lý sử dụng lời khuyên và số đo cục bộ. Đổi lựa chọn hoặc đóng trợ lý sẽ hủy lượt đang chờ. Kết quả đến trễ bị bỏ qua. Yêu cầu GPT đã gửi có thể vẫn được xử lý và tính phí.

### Đọc và duyệt quy tắc

Một lời giải thích chỉ đọc không cần phê duyệt. Nếu có quy tắc đề xuất, hãy đọc đầy đủ tiêu đề, điều kiện và cả hai lời khuyên trước khi chấp thuận trên TFT. Quy tắc chưa duyệt chỉ được giữ tạm. Quyền chấp thuận hết hạn sau 5 phút và bị hủy khi đổi lượt, đóng trợ lý hoặc khởi động lại dịch vụ. Việc chấp thuận chỉ cho phép Pi tính thử một lời khuyên từ chỉ số của lượt đó. Nó không cấp quyền chạy lệnh hay tự sửa máy.

Sau khi chấp thuận, ghi lại mã 32 ký tự trên màn hình. Quản trị viên có thể xem lại biểu thức, số đo và kết quả bằng lệnh dưới đây. Thay giá trị mẫu bằng mã thật.

```sh
ID='MA_32_KY_TU_TREN_TFT'
sudo -u pi3ai /usr/bin/python3 -I -B /opt/pi3ai/service.py review "$ID"
```

Nếu trạng thái là `pending`, đối chiếu với tình trạng thực tế của thiết bị. Chỉ chạy lệnh dưới khi lời khuyên đã được kiểm chứng đúng. Nếu đã kiểm chứng là sai, thay `pass` bằng `fail`. Nếu chưa đủ bằng chứng, để nguyên `pending`. Quy tắc tính toán thất bại được đánh dấu `failed` ngay.

```sh
sudo -u pi3ai /usr/bin/python3 -I -B /opt/pi3ai/service.py pass "$ID" --confirm
```

Chỉ lời khuyên đã xác nhận đúng mới được dùng lại. Xem [cách kiểm chứng và hoàn tác](SKILLS.md) để biết giới hạn của thư viện.

## Gỡ riêng dịch vụ AI

Dùng lại đúng gói và đúng mã SHA-256 ban đầu. Lệnh này dừng và vô hiệu hóa dịch vụ, gỡ các tệp Python cùng tệp dịch vụ khi nội dung còn khớp. Nếu có tệp lạ hoặc nội dung đã thay đổi, dừng để kiểm tra trước khi quyết định cách xử lý.

```sh
sudo /usr/bin/python3 -I -B ai/install.py rollback --manifest-sha256 "$PIN"
```

Tài khoản `pi3ai`, khóa, biên nhận trong `/etc/pi3ai` và dữ liệu kỹ năng trong `/var/lib/pi3ai` được giữ lại. Có thể dùng lại `plan` rồi `apply` với đúng bản phát hành này. Hoàn tác một kỹ năng riêng được thực hiện trong công cụ duyệt kỹ năng, không cần gỡ dịch vụ.

## Kiểm thử ngoại tuyến

Từ thư mục `pi3ui`, chạy `python3 -B -m unittest discover -s ai` để kiểm tra bộ cài, kết nối, quy tắc, trợ lý và thao tác hủy. Các bài thử dùng thư mục tạm và dữ liệu giả lập, không cần khóa thật và không thay đổi dịch vụ trên Pi.
