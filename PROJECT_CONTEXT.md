# Pi 3B+ Toolkit 09.1-R4

Mốc nhập ngày 13/12/2026. Nhánh main bắt đầu ở 212d0ce. Mã R4 nằm trong p91, công cụ tạo gói trong pack và win. README-R4.md là tài liệu lưu trữ. Các ghi chú 08, 09.0, R2 và R3 trong thư mục con phục vụ tra cứu. validation/ và p91/pi3ui/checks/ là bằng chứng lịch sử. Xem REPORT.md và TEST-RESULT.json để biết kết quả chạy mới.

## Môi trường kiểm thử Linux x86_64

Dùng tài khoản thường trên Ubuntu 24.04, checkout sạch. GitHub Actions cài các phụ thuộc theo .github/workflows/r4.yml. Với Codex Cloud, chuẩn bị trước khi ngắt mạng của tác nhân. Cần Python 3.12, Git, g++, Node 22, JDK 21, OpenSSL, zip, unzip, Chrome hoặc Chromium trên máy kiểm thử, Android SDK với ANDROID_HOME, giấy phép SDK được chấp nhận, platform 36 và build-tools 35.0.0.

```bash
sudo apt-get update
sudo apt-get install -y g++-arm-linux-gnueabihf qemu-user ffmpeg rclone
python -m venv .venv
source .venv/bin/activate
python -m pip install pillow playwright pytest qrcode numpy cryptography
if ! test -x /usr/bin/google-chrome; then python -m playwright install --with-deps chromium; fi
bash ci/check.sh
for suite in navigation controls devices; do bash ci/native.sh "$suite"; done
```

Mỗi nhóm native có thư mục kết quả riêng trên Actions. Khi chạy cục bộ, lưu status.txt và TEST-RESULT.json trước khi chạy nhóm kế tiếp. Kiểm tra mã trả về của từng nhóm trong artifacts/status.txt. Mở log cùng tên và ảnh trong artifacts/tft và artifacts/phone. Các tiến trình thử chỉ dùng dữ liệu mẫu, thư mục tạm và kết nối loopback. Không cung cấp bí mật, quyền SSH, USB hoặc GPIO. Không chạy installer trên máy CI. Chromium chỉ phục vụ Playwright trên máy Linux kiểm thử.

## Giới hạn tái tạo bản phát hành

Bộ mã công khai dùng định danh và hồ sơ kết nối mẫu. Không dùng trực tiếp làm hồ sơ triển khai. Bản CI tạo APK thử không ký từ mã Java và tài nguyên. Quy trình phát hành gốc make_android.py cần APK 903 đã ký, còn test_ship.py, test_unweb.py và test_link.py cần các ZIP đã ghim mã băm theo từng bài. Giữ các tệp riêng này ngoài Git. test-all.sh thuộc bộ công cụ cũ, yêu cầu tệp nhị phân cài sẵn và danh mục băm riêng. Không chạy trình cài để thỏa mãn các điều kiện này.

Trên máy thực, việc gỡ Chromium từng được xác nhận trong báo cáo triển khai R4. Mỗi lần chạy CI chỉ xác minh mã nguồn, hành vi mô phỏng và tệp đóng gói thử. Không suy ra trạng thái hiện tại của máy từ CI.
