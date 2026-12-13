# Pi Connect 09.1 · Màn hình TFT và điện thoại

## Ghép điện thoại tại Pi

1. Trên TFT, chọn **Ứng dụng → Sau → Sau → Pi Connect**. Thẻ giữa trang 3 mở **Trung tâm kết nối**.
2. Trên Android, chọn **LAN** hoặc **Wi-Fi** cùng mạng với Pi. Nếu cần, nhập IPv4 của cổng cùng mạng. Chỉ dùng TLS cổng 9443 trong mạng tin cậy. **Wi-Fi / mã QR** mở phần thiết lập Wi-Fi cũ. Xem [chế độ công trình](NETWORK.md) nếu cần điểm phát riêng.
3. Chạm **Ghép điện thoại** trên TFT rồi gửi yêu cầu từ Android trong vòng **120 giây**. Đối chiếu tên, phương thức, địa chỉ và đủ 16 ký tự dấu vân tay màu vàng trên hai màn hình. Nếu không khớp, chọn **Từ chối**.
4. Mặc định **Chỉ xem** cho phép đọc trạng thái giới hạn và tác vụ của điện thoại. Chọn **Điều khiển** nếu cần xem hình camera, quản lý tệp hoặc thao tác trên TFT. Bật cả **Ghi nhớ** và **Tự kết nối** để giữ quyền qua lần khởi động sau. Phiên tạm hết hạn sau khoảng 90 giây không liên lạc.
5. Chọn **Chấp nhận**, nhập mã 8 chữ số trên điện thoại. Bốn lần nhập sai sẽ đóng lượt ghép. Dùng **Đã ghép → tên máy → Thu hồi** để hủy quyền tại Pi. Ghép lại để đổi quyền.

Với **USB Android**, cắm riêng một điện thoại đã mở khóa bằng cáp dữ liệu. Bấm **Bật chế độ phụ kiện** trên TFT, cấp quyền USB trên Android rồi chọn **USB AOA** để ghép. Thao tác này có thể ngắt truyền tệp hoặc mạng USB. Nếu máy thiếu AOA, thử **USB IP** qua chia sẻ kết nối USB.

## Hai màn hình

- Trên trang chính, chạm biểu tượng điện thoại để mở trung tâm, biểu tượng USB để xem thiết bị và driver, biểu tượng máy in để mở ứng dụng in. Biểu tượng điện thoại màu vàng báo có yêu cầu ghép.
- Trên Android, **Camera IP** và **Tệp** dùng dịch vụ riêng nên TFT có thể hiển thị việc khác. **Màn hình Pi** hiển thị bản sao 480 × 320. Chạm ảnh để thao tác trên chính giao diện TFT. Nút **Điền nội dung** chỉ dùng được với một số trường thường như IP, cổng, phép tính và ô văn bản web.
- Pi ưu tiên thao tác tại máy và có thể từ chối lệnh khi đang bận. Ghép đôi, mã QR, mật khẩu, Terminal, Thư mục mạng và lớp AI trên TFT bị khóa khi xem từ xa. Hãy đóng trang riêng tư tại Pi rồi thử lại. Màn hình chỉ tự ngủ khi ở trang chính và không trong lượt nhận dạng. Nếu đang ngủ, mở ứng dụng từ **Công cụ** hoặc đánh thức tại Pi.

## Tìm camera trên cáp riêng

Nối một camera đã cấp nguồn phù hợp trực tiếp với cổng LAN tích hợp. Tránh switch, router và dải mạng trùng. Khi ở trang chính, Pi quan sát thông báo của thiết bị mới cắm. Để bắt đầu thủ công, chọn **Camera IP → Tìm IP · LAN → Chỉ nối camera · Bắt đầu**. Cửa sổ **60 giây** tính cả thời gian chờ cắm dây.

| Dấu trên biểu tượng camera | Ý nghĩa |
|---|---|
| … | Pi đang chờ thông báo trên dây LAN. |
| ? | Đã thấy địa chỉ nhưng chưa xác định được loại thiết bị. |
| V | Đã nhận thông báo video ONVIF. Cần kiểm tra đúng camera. |
| Chấm xanh ngọc | Khớp hồ sơ camera đã lưu. Chạm để mở Camera IP với địa chỉ gợi ý. |

Camera im lặng có thể không hiện IP. Thử quan sát lúc camera khởi động, đối chiếu nhãn, hồ sơ hoặc danh sách DHCP. Pi không tự đổi IP camera. Nếu xác nhận đúng địa chỉ riêng và Ethernet trống, Android cho phép **Đặt IP tạm trên Pi** trên eth0 tối đa 10 phút. Chọn **Bỏ IP tạm** khi xong.

Trên Android, chọn hãng, luồng và tài khoản có quyền xem. Pi nhận JPEG qua Digest từ Hikvision, Dahua hoặc Axis, tối đa 4 ảnh/giây cho một điện thoại. Ưu tiên HTTPS khi chứng chỉ phù hợp với IP. Luồng phụ tùy model. Kiểm tra kích thước thực hiển thị, dùng lưới, phóng ảnh và lưu **Ảnh trước** hoặc **Ảnh sau**. Sau 30 giây không lấy ảnh hoặc khi mất tín hiệu kéo dài, mở lại phiên. Chưa có RTSP, WebRTC, PTZ hoặc chỉnh thông số quang học.

## Vận hành khi không dùng TFT

Dịch vụ `pi-connect.service` chạy độc lập. Trước khi tháo màn hình, hãy ghép điện thoại với cả ba tùy chọn **Ghi nhớ**, **Tự kết nối**, **Điều khiển**, kiểm tra kết nối lại và giữ đường quản trị dự phòng. Lần ghép đầu cần xác nhận tại TFT. Mất quyền hoặc gặp trang bị khóa có thể cần nối lại màn hình.

Sau khi kiểm tra xong 09.1, để duy trì giao diện ảo, quản trị viên tạo tệp tạm `/run/systemd/system/pi3ui.service.d/90-pi-connect-headless.conf` với nội dung sau. Giữ nguyên cấu hình hiệu chuẩn và tệp phụ thuộc đèn nền hiện có.

```ini
[Service]
Environment=PI_CONNECT_HEADLESS=1
```

Khi Pi rảnh, chạy các lệnh sau.

```sh
sudo -n -- /usr/bin/systemctl daemon-reload
sudo -n -- /usr/bin/systemctl restart pi3ui.service
systemctl is-active pi3ui.service pi-connect.service
```

Giao diện ảo bỏ qua SPI, cảm ứng và điều chỉnh đèn. Đối số `--headless` tương đương biến trên. Không thêm `--raw` vì chế độ chẩn đoán vô hiệu hóa liên kết điện thoại. Để trở lại TFT, gỡ riêng tệp tạm vừa tạo rồi chạy lại các lệnh trên. Tệp trong `/run` cũng mất khi khởi động lại Pi. Cần kiểm thử trên bo thật.

## Cài đặt và khôi phục cho người triển khai

Chạy từ thư mục gói đã xác minh trên đúng Pi 3 B+ Trixie armhf đang chạy bản 08.3 đã ghim. Ưu tiên trình triển khai đi kèm. Không cài lặp. Với bước thủ công sau kiểm thử và biên dịch, gán `MANIFEST_SHA256` và `UI_SHA256` lần lượt bằng mã SHA-256 đã kiểm tra của `SHA256SUMS` và `pi3ui/bin/pi-ui-native`.

```sh
sudo -n -- /usr/bin/python3 -I -B install.py plan --manifest "$MANIFEST_SHA256" --ui "$UI_SHA256"
```

Chỉ tiếp tục sau **PLAN 09.1**, khi Pi rảnh, mạng và đường quản trị ổn định. Không dùng bộ cài 08.4 hoặc 09.0.

```sh
sudo -n -- /usr/bin/python3 -I -B install.py apply --manifest "$MANIFEST_SHA256" --ui "$UI_SHA256"
```

Ghi nguyên đường dẫn từ dòng `BACKUP=` trong `/var/backups/pi3ui/v091-*`. **VERIFIED 09.1** xác nhận bước cài. Kiểm tra thêm màn hình chính, ghép, chạm, camera và kết nối lại trên máy thật.

Nếu SSH ngắt, kiểm tra tiến trình, nhật ký triển khai và trạng thái dịch vụ trước khi làm tiếp. Khi cài lỗi, trình cài tự thử khôi phục. **RESTORED 08.3** báo đã khôi phục. Nếu cần hoàn tác thủ công, gán `BACKUP` đúng đường dẫn đã ghi cho lần cài này và chạy từ cùng gói.

```sh
sudo -n -- /usr/bin/python3 -I -B install.py rollback --backup "$BACKUP"
systemctl is-active pi3ui.service pi3ai.service pi3ui-backlight.service
```

Hoàn tác gỡ dịch vụ và chương trình Pi Connect, khôi phục giao diện cùng mô-đun AI cũ, giữ chứng chỉ và dữ liệu riêng. Nếu tệp đã thay đổi hoặc bản sao lưu sai, dừng và ghi nhận lỗi. Không ép ghi đè. Lọc mã ghép, khóa, địa chỉ mạng, QR và dữ liệu người dùng khỏi báo cáo.
