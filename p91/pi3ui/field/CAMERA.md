# Xem camera IP trên Pi 3B+

Chọn đúng hãng, xác nhận địa chỉ IPv4 của camera được phép kiểm tra, nhập tài khoản có quyền xem và chạm **Xem qua LAN**. Pi dùng cổng **eth0** cho ba lựa chọn hãng. Chuẩn bị nguồn riêng phù hợp cho camera. Cấp nguồn PoE qua bộ cấp hoặc switch PoE phù hợp nếu camera dùng PoE.

| Lựa chọn | IPv4 gợi ý | Đường dẫn ảnh JPEG |
| --- | --- | --- |
| Hikvision | 192.168.1.64 | /ISAPI/Streaming/channels/101/picture |
| Dahua | 192.168.1.108 | /cgi-bin/snapshot.cgi?channel=1 |
| AXIS | 192.168.0.90 | /axis-cgi/jpg/image.cgi |

Địa chỉ gợi ý có thể đã thay đổi. Với AXIS, 192.168.0.90 chỉ áp dụng cho AXIS OS 11.11 trở về trước khi thiếu DHCP. Trên phiên bản mới hơn, xác nhận địa chỉ thực tế đã cấp. Xem [hướng dẫn địa chỉ IP của AXIS](https://help.axis.com/en-us/access-your-device).

- Các mẫu hãng dùng HTTP cổng 80, xác thực Digest. Dùng trên mạng nội bộ tin cậy. Digest không mã hóa nội dung ảnh. Camera cần hỗ trợ và đã bật quyền đọc ảnh JPEG tại đường dẫn tương ứng. Một số mẫu hoặc firmware dùng đường dẫn, kênh hoặc kiểu xác thực khác.
- Tài khoản phiên nhập trên màn hình không được lưu vào hồ sơ. Tên đăng nhập dài 1–32 ký tự, gồm chữ Latin không dấu, số, dấu chấm, gạch nối, gạch dưới hoặc @. Mật khẩu dài 1–64 ký tự ASCII in được. Không gửi mật khẩu qua tham số chương trình hay nhật ký.
- Nếu báo sai lớp mạng, kiểm tra cáp, nguồn và địa chỉ IP. Cần địa chỉ eth0 cùng mạng trực tiếp với camera. Mô-đun xem không tự sửa mạng, không chuyển sang Wi-Fi và không dò camera khác. Nút **Nối thẳng** có bước xác nhận riêng cho thao tác cấu hình địa chỉ tạm nếu thiết bị hỗ trợ.
- Mỗi lần chọn chỉ mở một địa chỉ. Khi sai tài khoản hoặc mất kết nối, phiên dừng, xóa ảnh tạm và báo lỗi. Khi thoát, Pi hủy kết nối và bộ giải mã. Pi không truy vấn địa chỉ khác để thử đăng nhập.
- Màn hình dùng ảnh chụp JPEG liên tiếp, tối đa 4 ảnh/giây. Tốc độ phụ thuộc camera, mạng, thời gian giải mã và TFT. Giới hạn 4 MiB và 12.582.912 điểm ảnh mỗi ảnh. FFmpeg chạy cục bộ, một tiến trình mỗi phiên, nhận từng JPEG qua ống dữ liệu và tạo khung RGB565LE 320×180. Không thu âm hoặc ghi hình. Khung gần nhất tồn tại tạm tại /run/pi3field/frame với quyền 0600.

## Hồ sơ có sẵn

Tùy chọn này dành cho camera được cấu hình trước trên mạng cục bộ. Để trống khi chỉ dùng các nút hãng. Quản trị viên có thể tạo /etc/pi3field/cameras.json bằng trình soạn thảo trên Pi. Tệp UTF-8, tối đa 32 KiB, root:pi3field, quyền 0640, thư mục cha do root quản lý. Không đưa tệp có thông tin xác thực vào bản bàn giao. Ví dụ sau chỉ minh họa cấu trúc.

```json
{
  "cameras": [
    {
      "name": "Cổng 1",
      "url": "https://192.168.1.40/ISAPI/Streaming/channels/101/picture",
      "auth": "digest",
      "username": "viewer",
      "password": "REPLACE_ON_PI"
    }
  ]
}
```

Cho phép tối đa 24 hồ sơ, mỗi tên dài tối đa 16 ký tự. Chỉ nhận IPv4 riêng thuộc RFC 1918 nối trực tiếp qua LAN hoặc Wi-Fi. Dùng URL nhất định, không chuyển hướng, không chèn thông tin xác thực vào URL. Có thể đặt cổng cụ thể. Tham số truy vấn chỉ nhận channel, subtype, stream, id hoặc resolution với giá trị số hoặc cỡ ảnh như 640x360. Hỗ trợ Digest, Basic qua HTTPS có chứng chỉ hợp lệ cho IP, hoặc none cho ảnh công khai trong mạng riêng. Dùng HTTPS khi có thể. Tài khoản trong hồ sơ tĩnh tồn tại trên Pi dưới dạng văn bản nên chỉ cấp quyền xem.

## Kiểm thử

Từ thư mục pi3ui, chạy `(cd field && python3 -B -m unittest test_camera)`. Các bài thử dùng phản hồi mô phỏng, socket giả lập và bộ giải mã FFmpeg thật với ảnh màu tổng hợp. Cần kiểm tra thêm camera, đăng nhập, tốc độ và mất cáp trên Pi thật.
