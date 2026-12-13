# Hồ sơ nguồn Pi Connect 09.1-R2

Chỉ dành cho máy phát triển Linux x86_64. Cách cài ở bản R2 nằm trong 02-PI3-R2-Kiem-thu.md ở thư mục cha. Các quy trình 09.1 phía dưới là tư liệu cũ, không áp dụng cho R2. Không đưa bộ nguồn, bộ thử hoặc trình chạy cũ lên Pi.

# Pi 3B+ · Pi Connect 09.1

**Bản ứng viên để thử trên Pi và Android.** Báo cáo gần nhất ngày 13/12/2026 xác nhận Pi đang dùng 08.3. Gói này kế thừa mã 09.0, sửa hai lỗi chặn cài đặt và nâng trực tiếp từ đúng bản 08.3 lên 09.1. Không chạy các trình cài lịch sử trong pi3ui/tools. Giữ nguyên hiệu chuẩn, hình nền, menu cũ và cấu hình GPT tại máy.

## Bắt đầu

1. Dùng **00-LENH-CODEX-PI3-09.1.txt** và trình chạy **01-TRIEN-KHAI-09.1.py** ở ngoài ZIP. Gói chỉ dành cho đúng bo và phiên bản đã ghi nhận. Trình chạy kiểm tra nguồn, phiên bản đang chạy, chạy thử, biên dịch armhf tại Pi, sao lưu, cài systemd, kiểm tra sau cài rồi quan sát 30 phút. Nếu chưa xác minh đúng máy thì chỉ dùng tùy chọn **--check**.
2. Dựng ứng dụng trong [android](android/README.md) trên máy có Android SDK. Tên gói vn.quoctuan.piconnect, bản thử 0.9.1, API 26 trở lên. Giữ khóa ký ở máy dựng.
3. Trên TFT vào **Ứng dụng → trang 3 → Pi Connect → Ghép điện thoại**. Ghép trên LAN trước, kiểm tra vào lại và thu hồi. Muốn thử headless hãy ghép và cấp quyền trước. Không tháo lắp màn hình khi Pi đang bật.
4. [Cách dùng TFT, hai màn hình, camera và khôi phục](docs/TFT.md) · [Công trình, mạng và USB](docs/NETWORK.md) · [API và giao thức](docs/API.md) · [30 phép thử nghiệm thu](docs/30-KICH-BAN.md) · [Nhật ký mã nguồn](docs/THAY-DOI.md).

## Thay đổi trọng tâm

- Trình chạy đặt TMPDIR ngay trong môi trường tiến trình con kiểm thử và biên dịch, ở WORK/run/t trên ổ thật. Thư mục riêng 0700, kiểm tra từ Python con trước khi chạy. Chỉ dùng đường dẫn ngắn. Lượt cài phải còn ít nhất 2.432 MiB, trong đó 2 GiB là phần dự phòng và 384 MiB là khoảng trống cho công cụ. Sau khi giải nén vẫn cần đủ mức này. Nên bắt đầu với ít nhất 3 GiB trống.
- Khi quét thật, tệp nguồn tạm nằm trong thư mục riêng của dịch vụ thay vì đĩa RAM. Tính cả tệp tạm và tệp đích, mỗi tệp tối đa 48 MiB. Kiểm tra dung lượng trước khi kích hoạt máy quét. Hết chỗ trả lỗi rõ trong kết quả tác vụ.
- Điện thoại chờ Pi kiểm tra chỗ trống và quyền rồi mới gửi thân tệp. Báo thiếu chỗ trước khi gửi, dừng cả lượt và giữ các tệp chưa chuyển. Các thay đổi giao thức ở [API](docs/API.md).
- Sau cài, trình chạy xác thực chứng chỉ của dịch vụ cục bộ và kiểm tra yêu cầu chưa ghép bị chặn bằng HTTP 401, lặp lại sau quan sát. Kiểm tra độc lập bằng /usr/bin/python3 -I -B verify_local.py từ thư mục p91 trên đúng Pi đã cài. Chương trình này chỉ đọc chứng chỉ công khai và gọi đường trạng thái cục bộ.
- Thử bộ dịch vụ không cài bằng tùy chọn --test-only của trình chạy ngoài ZIP trong một WORK riêng. Không cần chạy lại bước này trước deploy trên Pi vì deploy tự chạy toàn bộ bộ thử.

## Các thành phần dùng chung

| Thành phần | Vai trò |
|---|---|
| pi3ui | C++ 480 × 320, điều khiển tại chỗ, màn hình ảo tùy chọn, camera trên thanh trạng thái, ghép và thu hồi. Các công cụ cơ bản hiện hữu vẫn có thể dùng khi điện thoại ngắt. |
| server.py và pi-connect.service | Tiến trình quản lý đặc quyền giữ một tập thao tác cố định và tách tiến trình HTTPS chạy bằng pi3media. Đường vào cổng 9443, chỉ chấp nhận IPv4 riêng, link-local và loopback. Dùng mạng nội bộ tin cậy, tránh công bố cổng ra Internet. |
| connect/api.py, tft.py, state.py | HTTPS giữa điện thoại và Pi, kênh UNIX nội bộ đến giao diện. SQLite giữ quyền, mã chống gửi trùng và trạng thái gần nhất của từng công việc. |
| hardware.py, fieldnet.py, aoa.py, serial.py | Đọc sự kiện thiết bị, phân vai mạng, kết nối USB mạng hoặc phụ kiện Android, đọc ngắn cổng nối tiếp khi người dùng chọn. |
| files.py, paper.py, video.py | Quản lý vùng tệp được phép, USB đã gắn, NAS, máy in, quét và ảnh JPEG. Tái sử dụng lớp lưu trữ và camera của Pi. |
| assistant.py, broker.py | Chẩn đoán cục bộ, thông tin thiết bị được chọn và đề xuất mở đúng công cụ. Hỏi GPT cần người dùng xác nhận, hỗ trợ ảnh đã xem trước. Khóa do môi trường pi3ai hiện có quản lý. |
| android/app | Android Java cho ghép đôi, chọn đường, USB, Keystore, giọng nói, camera và tệp. Các trang cảm ứng tiếng Việt chạy từ tài nguyên đi kèm ứng dụng. |

## Phạm vi thực tế và giới hạn

- **Màn hình**. Điện thoại có trang riêng cho mạng, USB, camera, tệp, tác vụ, máy in, AI và công cụ. Phần xem TFT có danh sách thao tác được phép. Mật khẩu, ghép, Terminal và các trang nhạy cảm cần thao tác tại Pi. Chưa có VNC, GPS, thông báo Android khi đóng ứng dụng hoặc phần điều khiển đầy đủ mọi ứng dụng Linux. Khi màn hình thật vắng mặt cần chuẩn bị chế độ giao diện ảo theo hướng dẫn.
- **Kết nối**. Kiểm tra dải trùng, xem trước và hoàn nguyên bằng NetworkManager. Phải bấm xác nhận khi đổi cấu hình. Wi-Fi cài đặt có QR cũ dùng cho thiết lập. AP đi công trình cần một kênh quản trị khác để kích hoạt an toàn lần đầu. Khả năng đổi mạng, khôi phục sau khi rút cáp và tự nối lại cần thử trên A17.
- **Camera**. Quan sát thụ động trong 60 giây ở cáp riêng. IP gợi ý cần xác minh. Ảnh JPEG theo yêu cầu, tối đa 4 ảnh/giây, tùy model và chất lượng mạng. Tốc độ báo trong giao diện dựa trên dữ liệu nhận, không phải độ trễ từ ống kính đến màn hình. Chưa có H.264, RTSP, WebRTC, PTZ, zoom quang, thay đổi WDR hoặc cấu hình camera.
- **Tệp**. Dùng thư mục Chung ở /var/lib/pi3media/common, ổ USB đã gắn ở /media hoặc /mnt có quyền cho pi3media, SMB được rclone hỗ trợ và mount có sẵn ở /srv/pi3-drive hoặc /srv/pi3-nfs. Chưa có đăng nhập Google Drive riêng trong Pi Connect. ZIP giới hạn các tệp phẳng. Dữ liệu từ điện thoại cần duy trì kết nối. Chưa nối tiếp từ byte bị đứt. Tác vụ Pi → Pi, USB hoặc mạng có thể chạy tiếp khi rời trang nếu nguồn và đích còn dùng được. Dịch vụ khởi động lại đánh dấu gián đoạn, tránh tự gửi lại lệnh. Tốc độ và thời gian còn lại chỉ là ước lượng khi có tiến độ byte.
- **Máy in và máy quét**. Cần hàng đợi CUPS đang dùng được. Cần cấu hình SANE USB cụ thể trong /etc/pi-connect/scanner và quyền truy cập thiết bị. Tùy driver. Gói này không tự cài mọi driver Canon. Xác định thiết bị, gửi lệnh và xác nhận có trang giấy thật là các kết quả khác nhau.
- **AI**. Không gửi ảnh tự động. Chẩn đoán cục bộ chỉ dựa trên một số tín hiệu đã hỗ trợ. Android gọi bộ nhận dạng và đọc tiếng Việt trên điện thoại khi khả dụng. Chưa có tác nhân tự sinh và chạy mã khắc phục, chưa kiểm thử GPT trực tuyến. Nếu mất Internet, các trang nội bộ và công việc cục bộ vẫn dùng được tùy tài nguyên tại chỗ.
- **Phụ thuộc**. Gói cho Trixie armhf có Pi 08.3 với dịch vụ, tài khoản, thư viện, OpenSSL, trình biên dịch và cấu hình sẵn. Python hệ thống cần Pillow, numpy, qrcode và cryptography cho bộ kiểm thử, lưu hồ sơ camera. Tùy tính năng cần python3-usb, python3-dbus, avahi-utils, dnsmasq-base, nftables, udisks2, CUPS, sane-utils và rclone. Trình chạy chỉ chuẩn bị riêng phụ thuộc SMB theo cơ chế cũ. Không thay mạng, chia sẻ thư mục hay bật máy chủ Samba lúc cài.
- **Dữ liệu**. Chứng chỉ /etc/pi-connect, dữ liệu thiết bị /var/lib/pi-connect, trạng thái mạng /var/lib/pi-connect-net. Sao lưu và hoàn tác chỉ quản lý phần mềm, không hoàn tác các tệp đã được người dùng gửi hoặc xóa. Không chia sẻ cơ sở dữ liệu, khóa cá nhân, mã ghép hoặc ảnh riêng.

## Chạy thử ở máy phát triển

Từ thư mục p91, với TMPDIR ngắn trên ổ có đủ dung lượng, dùng lần lượt các lệnh dưới đây trong bản giải nén riêng. Các bộ thử dùng thư mục tạm, mô hình thiết bị hoặc HTTPS nội bộ. Playwright cần có Chromium. Các bước Java cần JDK. Trình cài thật chỉ chạy trên đích đã ghim.

```sh
/usr/bin/python3 -B -m unittest discover -s tests -v
sh pi3ui/tools/test-field.sh
sh pi3ui/tools/test-connect.sh
sh pi3ui/build.sh native
sh pi3ui/tools/test-all.sh
sh android/tests/test-java.sh
/usr/bin/python3 -I -B android/tests/test-peer.py
python3 android/tests/test-view.py
```

Tài liệu tham khảo cho [Android Open Accessory](https://source.android.com/docs/core/interaction/accessories/aoa), [nhận dạng mạng cục bộ của Android](https://developer.android.com/privacy-and-security/local-network-permission) và [xử lý ảnh của GPT](https://platform.openai.com/docs/guides/images-vision).
