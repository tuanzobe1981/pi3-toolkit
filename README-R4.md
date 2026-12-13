# Raspberry Pi 3B+ 09.1-R4 và Pi Connect 0.9.4

Ngày 13/12/2026 • Nhánh phát triển R4 • Quy tắc chung • Bàn giao • Nơi nhận phản hồi

## Trạng thái

Đã dựng và kiểm thử ở máy phát triển. Bằng chứng gần nhất của Pi xác nhận 09.1-R3 có chromium-headless-shell. Đọc báo cáo R4 trước khi kết luận về máy thật.

## Thay đổi

- Pi gỡ gói chromium-headless-shell đã cài trong R3, các tệp phục vụ web tại /opt/pi3browse, socket và mẫu dịch vụ systemd, connect/mobile.py cùng tuyến web trong connect/api.py. Tệp thực thi TFT đã bỏ cả trình duyệt hình ảnh lẫn trình đọc chữ. Ô Web cũ mở danh sách Thiết bị USB. Giữ nguyên Web SSH, cổng cấu hình Wi-Fi, API HTTPS và dịch vụ camera. Không dọn toàn bộ gói phụ thuộc, bộ nhớ đệm APT, phông chữ hoặc các thư viện dùng chung.
- Android mở trang web bằng Chrome khi có sẵn và dùng trình xử lý liên kết của Android khi cần. Máy tự phát video và âm thanh. Có tìm Web, Hình ảnh, Video, YouTube và IP nội bộ. Điện thoại cần đường mạng tới trang đích. Nếu cáp LAN chỉ nối vào Pi, Android cần sẵn tuyến mạng tới thiết bị để mở địa chỉ đó. Pi Connect không tự tạo cầu nối mạng hoặc proxy web. Ảnh camera qua tính năng Camera IP hiện có được giữ riêng.
- Điện thoại đã được cấp điều khiển có thể thực hiện các thao tác cảm ứng trên trang đang dùng chung, kể cả hiển thị QR và PIN, nút hiện mật khẩu đang nhập, quản lý quyền, USB, xác nhận chia sẻ SMB và phiên Terminal hiện tại. Phải chạm nút Chạy để gửi lệnh. Giữ tài khoản Terminal như trên Pi. Không có API đọc mật khẩu đã lưu. Người có điện thoại đã ghép và được cấp quyền có thể nhìn thấy mã hiện trên TFT, duyệt thêm thiết bị và thu hồi quyền của máy khác.
- Lần đầu vẫn ghép thiết bị tin cậy. Một lần chấp nhận cấp quyền điều khiển và tự nối lại khi hoàn tất mã ghép. Bản nâng cấp giữ các thiết bị đã lưu và không tự nâng quyền hồ sơ chỉ xem cũ. Phiên tạm có thể hết khi dịch vụ kết nối khởi động lại. Hết phiên thì ghép lại, giữ dữ liệu ứng dụng.
- Khi hai màn hình cùng thao tác, một lần chạm chỉ áp dụng cho khung vừa nhận. Thay đổi trang, biểu mẫu, danh sách thiết bị hay lần chạm vật lý sẽ vô hiệu hóa thao tác cũ. Ô nhập nhanh trên Android giới hạn 80 ký tự ASCII mỗi lần. Khi gõ mật khẩu, có thể dùng bàn phím ảo trên khung hình Pi để tránh hiển thị chữ gốc trong ô nhập nhanh Android.

## Triển khai và phục hồi

Dùng đúng PI3-09.1-R4.zip theo 00-CODEX-PI3-R4.txt. Không chạy script cài riêng trong p91. Windows ký APK bằng chứng chỉ cũ. Không ký trên Pi. Pi kiểm tra đúng đích, phiên bản hệ thống, mã băm các tệp R3, nguồn, RAM, dung lượng và trạng thái dịch vụ trước khi thay đổi. Nếu có phiên đang bận, nguồn yếu hoặc tệp thay đổi thì dừng để kiểm tra.

Bản sao lưu ứng dụng nằm tại /var/backups/pi3ui/pc91r4. Chỉ gỡ gói hệ điều hành đã xác định bằng dpkg sau khi UI, API, HTTPS và dịch vụ R4 ổn định. Lỗi trước khi hoàn thành phần ứng dụng sẽ kích hoạt nỗ lực phục hồi R3. Nếu thấy REVIEW ở WEB_PURGE, kiểm tra báo cáo và nguyên nhân trước khi thử lại. Khi đó ứng dụng R4 có thể đã chạy trong khi gói Chromium vẫn còn. Sau khi gỡ, lệnh rollback phục hồi tệp và dịch vụ R3 nhưng không tự tải hoặc cài lại Chromium. Chỉ dùng rollback khi người quản trị yêu cầu rõ. Khóa ký, mật khẩu và thông tin phiên không đi kèm.

## Bằng chứng ở máy phát triển

Xem validation. Đã thử 14 trường hợp riêng gỡ trình duyệt, 25 tình huống giao dịch và 16 trường hợp truyền gói, 153 bài Python, 118 kiểm tra Java, luồng API HTTPS với tài sản thật của APK, các thử nghiệm ARM qua QEMU và 91 ảnh tham chiếu. Các tập thử kiểm tra nhiều phần giao nhau. Kiểm thử gỡ và phục hồi dùng thư mục tạm, mô phỏng dịch vụ và dpkg. Kết quả Android tại ba kích thước 320×640, 390×844, 844×390 sử dụng cầu nối Android giả lập. Bản APK thử nghiệm giữ cấu hình debuggable của R3. Cần ký trên Windows và thử trên điện thoại thật.

## Tiêu chí trên thiết bị thật

1. Windows gửi lại JSON R4, job và mã thoát. Kiểm tra browser_result bằng PURGED hoặc ALREADY_ABSENT. Đối chiếu từng trường browser_packages, phiên bản, SHA-256, dịch vụ, nguồn, RAM, số thiết bị đã lưu và HTTPS từ chối phiên chưa ghép.
2. Kiểm tra menu Tiện ích của Pi mở đúng Thiết bị USB thay cho Web. Kiểm tra ghép mới, kết nối lại, dùng chung, nhập chữ và luân phiên giữa hai màn hình. Không thay đổi quyền hoặc xuất thư mục thật chỉ để kiểm thử.
3. Cài cập nhật APK 904 đã ký sau khi đối chiếu chứng chỉ và SHA-256. Kiểm tra tìm ảnh, mở video có tiếng trên Android, quay về Pi Connect. Ghi nhận thiết bị, mạng và chất lượng thực tế. Không suy ra độ mượt từ kết quả mô phỏng.

## Dựng lại bên ngoài Pi

Dùng Linux x86_64, GNU ARM hard-float GCC 14 và QEMU user tại host-tools/gnu, JDK 21, SDK Android 36 rev. 2, build-tools 35, Python 3.13, Pillow, OpenSSL, cryptography, Chromium và Playwright. Giữ APK nền 903 và gói R3 ở thư mục riêng. Đặt PI3_R3_ZIP bằng đường dẫn tuyệt đối tới gói R3, đặt ANDROID_HOME đến SDK. Không kèm khóa ký và SDK. p91 là mã ứng dụng, pack và win là chương trình triển khai. Tài liệu cũ trong p91 chỉ phục vụ tra cứu lịch sử.

```sh
bash build-gnu.sh
python3 -B compare.py
bash run_ux.sh
python3 -B make_android.py /path/to/PiConnect-09.1-R3.apk
python3 -B make_release.py
python3 -I -B dist/PI3-09.1-R4.zip check
python3 -B test_unweb.py
python3 -B test_ship.py
python3 -B test_link.py
python3 -B test_parity_api.py dist/android-unsigned.apk
```
