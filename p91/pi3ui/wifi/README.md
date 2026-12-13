# Đổi Wi-Fi trực tiếp trên Pi hoặc qua điện thoại

Dịch vụ này dùng riêng cho Raspberry Pi OS có NetworkManager quản lý `wlan0`. Việc cài giao diện chính độc lập với dịch vụ này. Chỉ bật sau khi kiểm tra màn hình, cảm ứng và có cách truy cập trực tiếp Pi.

## Mạng đã lưu

Mở Cài đặt → Wi-Fi → Mạng đã lưu. Mỗi trang có ba mạng. Khi bật tự kết nối cho mạng mở, chọn Cho phép để xác nhận. NetworkManager quản lý thông tin xác thực của từng mạng. Dịch vụ chỉ lưu một hồ sơ mới sau khi kết nối đúng mạng và nhận IPv4. Mật khẩu nhập sai không thay thế hồ sơ đang dùng. Mọi lần nhập bằng bàn phím hoặc điện thoại đều dùng cùng quy trình.

- Mạng WPA2 cá nhân mới mặc định bật tự kết nối. Mạng mở mới mặc định tắt. Tùy chọn của cùng tên mạng và kiểu bảo mật đã ghi nhớ được giữ khi nhập lại.
- Bật hoặc tắt tự kết nối chỉ thay đổi thuộc tính của hồ sơ đã lưu. Dịch vụ không yêu cầu ngắt mạng hay chuyển ngay sang mạng khác. Khi chưa có kết nối, NetworkManager có thể tự chọn mạng vừa được bật.
- Các hồ sơ trùng tên mạng và cùng kiểu bảo mật được gộp. Công tắc hiện bật nếu có ít nhất một hồ sơ bật. Khi tắt, mọi hồ sơ trong nhóm đều được tắt tự kết nối. Dịch vụ đọc lại trạng thái sau khi sửa, nếu thất bại sẽ thử khôi phục tùy chọn trước đó. Không xóa hồ sơ hoặc đọc mật khẩu cũ.
- Ưu tiên mạng đang dùng, hiển thị tối đa 96 nhóm. Danh sách chỉ gồm hồ sơ Wi-Fi hạ tầng toàn hệ thống đã lưu cho wlan0 hoặc tương thích với wlan0. Loại điểm phát, hồ sơ tạm, hồ sơ riêng của tài khoản khác và mạng gắn với thiết bị khác. Khi quay lại nơi cũ, NetworkManager tự chọn mạng theo chính sách của hệ thống và tín hiệu thực tế.
- Khi có mạng đã lưu bật tự kết nối hoặc tạm thời chưa kiểm tra được danh sách, Pi không tự chiếm bộ thu phát để mở điểm phát QR. Có thể mở QR thủ công trong Cài đặt. Bảo vệ phiên SSH khi chủ động chuyển mạng vẫn được giữ.

## Nhập trên màn hình

Ở Cài đặt → Wi-Fi, chọn cách nhập trực tiếp rồi chạm tên mạng. Với mạng ẩn, nhập tên chính xác rồi nhập mật khẩu. Khi cần vào mạng mở, chỉ chọn mạng mở nếu đã biết chắc mạng không yêu cầu mật khẩu. Ứng dụng không tự chuyển sang mạng mở do nhập mật khẩu rỗng. Mật khẩu WPA2 cá nhân có 8–63 ký tự ASCII in được hoặc 64 chữ số thập lục phân. Khoảng trắng đầu và cuối là một phần của mật khẩu.

Danh sách mới được quét khi yêu cầu, không cần bật điểm phát. Khi Pi đã phát Wi-Fi cho điện thoại, danh sách dùng kết quả thu trước khi mở điểm phát. Để quét mới, cần dừng phiên phát trước. Hãy đóng các terminal SSH đang đăng nhập vào Pi trước khi nhấn kết nối. Có thể xem danh sách mạng trong khi vẫn còn terminal.

Khi đang nhập trên Pi, bộ đếm mở điểm phát tự động sẽ tạm nhường chỗ cho thao tác tại máy. Thời gian tối đa năm phút của điểm phát đã mở vẫn được giữ nguyên. Trạng thái kết nối xác nhận Pi nhận được IPv4 của đúng mạng. Khả năng truy cập Internet và đăng nhập lại Web SSH cần được kiểm tra riêng.

## Dùng điện thoại

1. Vào **Cài đặt → Wi-Fi**. Khi đang kết nối, chọn **Quét mã QR → Phát Wi-Fi**. Một bộ thu phát Wi-Fi chỉ phục vụ một chế độ tại một thời điểm. Pi sẽ ngắt mạng không dây cũ để mở điểm phát trong tối đa 5 phút.
2. Quét QR trên màn hình Pi bằng điện thoại rồi đồng ý kết nối với mạng `PI3-XXXXXX`. Giữ kết nối nếu điện thoại báo thiếu Internet. QR chứa mật khẩu dùng riêng cho phiên này, nên tránh chia sẻ ảnh màn hình.
3. Mở **http://192.168.4.1/** bằng trình duyệt trên điện thoại. Chọn một mạng đã quét hoặc nhập tên thủ công. Nhập mật khẩu WPA2 cá nhân, hoặc đánh dấu mạng mở nếu đúng là mạng mở. Bấm **Kết nối Wi-Fi**.
4. Điểm phát sẽ ngắt. Xem kết quả trên Pi. Chỉ sau khi NetworkManager báo kết nối đúng SSID qua đúng phiên vừa tạo và nhận IPv4, dịch vụ mới lưu cấu hình để dùng sau khi khởi động lại. Điều này chưa xác minh Internet hay kết nối máy chủ bên ngoài.
5. Nếu không kết nối được trong khoảng 40 giây, mất điểm phát hoặc điện thoại không gửi cấu hình trong 5 phút, Pi sẽ ngừng phiên cài đặt và thử khôi phục cấu hình trước đó nếu còn khả dụng. Có thể bấm **Dừng phát** trước khi gửi. Nếu mạng cũ ngoài vùng phủ sóng, chọn **Quét mã QR** để thử lại.

## Khi mang Pi ra ngoài

- Khi không có hồ sơ nào đủ điều kiện tự kết nối, dịch vụ chờ NetworkManager sẵn sàng rồi mới tính 100 giây Wi-Fi chưa có IPv4. Khi kết nối trở lại, bộ đếm trở về đầu. Chỉ mở tự động một lần trong mỗi đợt mất mạng để tránh phát liên tục. QR chỉ được đọc và vẽ ở trang Wi-Fi.
- Nếu còn đường mạng mặc định IPv4 hoặc đang có SSH, dịch vụ bỏ qua lần phát tự động và kiểm tra lại sau. Khi kết nối Wi-Fi còn hoạt động nhưng Internet gặp sự cố, Pi giữ mạng hiện tại.
- Dịch vụ chặn cả thao tác đổi thủ công khi phát hiện phiên SSH vào Pi, gồm phiên đi qua `sshd` trên loopback. Kết nối SSH đi ra để giữ đường hầm có thể tồn tại khi chưa có người dùng. Riêng trường hợp này, thao tác xác nhận trực tiếp trên màn hình cho phép đổi mạng. Đường hầm qua Wi-Fi có thể ngắt trong lúc đổi và cần dịch vụ đường hầm tự nối lại. Phần này không cài lại, dừng hay sửa SSH.
- Nếu có tuyến trùng `192.168.4.0/24`, kiểm tra SSH thất bại, Wi-Fi bị khóa hoặc có điểm phát khác, dịch vụ từ chối chiếm mạng. Không tự mở khóa radio, xóa hồ sơ mạng cũ hoặc sửa cấu hình hệ thống mạng.
- Điểm phát WPA2 dùng mật khẩu ngẫu nhiên mới mỗi lần. Biểu mẫu HTTP chỉ lắng nghe `192.168.4.1:80` trên `wlan0`, giới hạn dải máy khách, kiểm tra Host, Origin và mã chống giả mạo yêu cầu. HTTP không có mã hóa riêng ngoài lớp Wi-Fi. Chỉ dùng ở nơi tin cậy. Chế độ `ipv4.method=shared` của NetworkManager có thể cho máy khách truy cập mạng qua đường truyền khác của Pi.
- Hỗ trợ tên mạng UTF-8 tối đa 32 byte, mật khẩu WPA2 dài 8–63 ký tự ASCII hoặc 64 chữ số thập lục phân. Phiên bản này chưa hỗ trợ mạng chỉ có WPA3, Enterprise, hoặc bổ sung bước đăng nhập Wi-Fi khách sạn. Danh sách được quét trước khi phát, vì vậy cần đóng và mở phiên để quét lại.

## Kiểm tra trước khi bật

Thực hiện trên Pi từ thư mục gốc `pi3ui`. Những lệnh sau chỉ kiểm tra điều kiện và chạy mô phỏng.

```sh
systemctl is-active NetworkManager
nmcli -f GENERAL.STATE,WIFI-PROPERTIES.AP device show wlan0
command -v ip ss nmcli
/usr/bin/python3 -B -c 'import dbus, qrcode'
(cd wifi && /usr/bin/python3 -B -m unittest -v test_wifi test_portal test_local test_saved)
systemd-analyze verify wifi/pi3ui-wifi.service
sudo -n /usr/bin/python3 -I -B wifi/check-local-ipc.py
```

Lệnh kiểm tra IPC tạo socket Unix trong thư mục tạm riêng trên Pi bằng quyền quản trị đã có, rồi tự dọn dẹp. Lệnh chỉ gửi dữ liệu thử trong thư mục tạm. Kênh này yêu cầu nhân Linux hỗ trợ SO_PASSCRED và SO_TIMESTAMPNS_NEW, có trên nhân Linux 5.1 trở lên của Pi armhf và arm64.

Cần NetworkManager đang chạy, `wlan0` được quản lý và có chế độ AP. Nếu Pi dùng trình quản lý mạng khác, hãy giữ nguyên và dừng ở đây. Trên Raspberry Pi OS có NetworkManager sẵn, nếu thiếu gói phụ trợ, kiểm tra danh sách thay đổi trước khi đồng ý cài. Tránh gỡ dịch vụ DNS hoặc DHCP đang dùng.

```sh
sudo apt install python3-dbus python3-qrcode dnsmasq-base iproute2
```

Sau khi đủ gói, chạy lại phần kiểm tra. Thử nghiệm giả lập không đảm bảo trình điều khiển trên Pi thực hỗ trợ điểm phát và DHCP.

## Cài mới

Khi nâng cấp từ Bản 03, làm theo hướng dẫn triển khai của Bản 04 để sao lưu và hoàn nguyên đồng bộ. Các lệnh dưới đây chỉ dùng cho cài mới.

Khi đã kiểm tra xong, chạy từ thư mục gốc `pi3ui`. Nếu đã cài phiên bản trước thì sao lưu các tệp tương ứng trước khi chép đè. Đóng phiên thiết lập cũ trước khi cập nhật.

```sh
sudo install -d -m 0755 /opt/pi3ui/wifi
sudo install -m 0644 wifi/wifi.py wifi/portal.py wifi/nm_backend.py /opt/pi3ui/wifi/
sudo install -m 0644 wifi/pi3ui-wifi.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl start pi3ui-wifi.service
systemctl is-active pi3ui-wifi.service
```

Thử một phiên trực tiếp tại Pi. Nếu kết quả đạt, bật chạy khi khởi động bằng `sudo systemctl enable pi3ui-wifi.service`. Để dừng và bỏ tự khởi động, dùng `sudo systemctl disable --now pi3ui-wifi.service`. Việc này giữ nguyên cấu hình Wi-Fi đã lưu thành công.

## Giao tiếp nội bộ

Thư mục `/run/pi3ui-wifi` thuộc root, quyền 0700. Giao diện chạy bằng root ghi một dòng `start` hoặc `stop` vào `request`. Tệp `status` có 4 dòng theo thứ tự trạng thái, SSID, IPv4 và thông báo. Tệp `qr.pbm` là P1 ASCII, kích thước 41×41 gồm lề trắng 4 ô. Tệp chỉ tồn tại khi cổng cấu hình đã mở. Không đưa tệp này vào báo cáo. Mật khẩu được trao đổi với NetworkManager bằng D-Bus, không xuất hiện trong tham số dòng lệnh, tệp trạng thái hoặc nhật ký của chương trình.

Trong Bản 03 có thêm socket Unix kiểu datagram /run/pi3ui-wifi/local.sock, thuộc root và có quyền 0600. Dịch vụ kiểm tra UID người gửi do kernel cung cấp, từ chối gói bị cắt, thiếu mốc thời gian hoặc nằm trong hàng đợi quá 8 giây. Mỗi yêu cầu chỉ gồm một gói, không có ký tự xuống dòng cuối. Kênh này dành riêng cho giao diện tại Pi. Không thử gửi thông tin đăng nhập qua terminal, không đưa tệp danh sách mạng hoặc mã QR thật vào báo cáo.

- `saved` yêu cầu danh sách, `auto <uuid> <0|1>` yêu cầu đổi tùy chọn cho cả nhóm. UUID đại diện có định dạng chuẩn chữ thường. Tệp riêng `/run/pi3ui-wifi/saved` chỉ làm mới khi có yêu cầu, quyền 0600. Dòng đầu là `ready`, `updated` hoặc `error`. Mỗi dòng sau ghi UUID, cờ tự kết nối, cờ đang dùng, cờ mạng mở rồi SSID nguyên gốc. Tách đúng bốn dấu cách đầu để giữ khoảng trắng trong tên. Không đưa tệp này vào báo cáo lên Drive.
- `scan` cập nhật tệp `networks` có quyền 0600. Dòng đầu ghi `scanning`, `ready` hoặc `error`. Tiếp theo có tối đa 48 tên mạng UTF-8, mỗi tên một dòng.
- `hold` giữ quyền nhập trực tiếp 45 giây, giao diện gia hạn khi nhập. `release` kết thúc thời gian giữ.
- `join` rồi SSID và khóa WPA2, mỗi thành phần ngăn bằng LF, là yêu cầu kết nối. `open` rồi LF và SSID là yêu cầu riêng cho mạng mở đã xác nhận. Thông tin xác thực qua socket chỉ ở trong bộ nhớ của ứng dụng và dịch vụ. NetworkManager lưu hồ sơ sau khi kết nối thành công.
- Cả hai đường nhập dùng cùng bước kiểm tra phiên SSH ngay trước khi chuyển mạng. Khi thử kết nối thất bại, dịch vụ cố gắng quay về hồ sơ trước nếu còn dùng được. Không xóa mạng khác hoặc chiếm kết nối mới do người dùng đổi từ nơi khác.

Tài liệu kỹ thuật của NetworkManager gồm [AddAndActivateConnection2](https://networkmanager.dev/docs/api/latest/gdbus-org.freedesktop.NetworkManager.html), [Update2](https://networkmanager.dev/docs/api/latest/gdbus-org.freedesktop.NetworkManager.Settings.Connection.html) và [cấu hình IPv4](https://networkmanager.dev/docs/api/latest/settings-ipv4.html).
