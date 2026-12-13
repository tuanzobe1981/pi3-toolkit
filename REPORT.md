# Raspberry Pi 3B+ Toolkit 09.1-R4 · Kiểm thử ngoại tuyến

Ngày 13/12/2026 giờ Việt Nam. [Nguồn đã nhập](https://github.com/tuanzobe1981/pi3-toolkit/commit/82933962e90426f8569f8e9e142b3b13ae76f2a7) · [Mã đã thử](https://github.com/tuanzobe1981/pi3-toolkit/commit/e08a64e3f31509ece57b48114a89410f16105f27) · [GitHub Actions 49094714859](https://github.com/tuanzobe1981/pi3-toolkit/actions/runs/49094714859) · [Chi tiết từng nhóm](TEST-RESULT.json).

**Đạt 4/4 job, 58/58 nhóm, mã thoát 0.** Có 595 ca do unittest ghi nhận, 0 bỏ qua trong các nhóm đã chạy. Con số này không cộng thêm 118 kiểm tra Java, các kịch bản C++, Playwright hoặc các bộ thử chưa chạy. Runner Ubuntu 24.04 x86_64 dùng Python 3.12, JDK 21, Node 22, SDK 36 và QEMU. Hồ sơ Codex Cloud pi3-toolkit trả runnable=false khi kiểm tra, nên kết quả Linux do GitHub Actions thực hiện. [Cách chạy trong Cloud](PROJECT_CONTEXT.md).

## Biên dịch và đóng gói

| Hạng mục | Kết quả |
|---|---|
| Cú pháp và cấu trúc | Python compileall, Node --check, bash -n, kiểm tra mã nhúng và giải nén thử git archive đều đạt. |
| Linux armhf | Biên dịch C++17 thành ARMv7 ELF 32 bit EABI5 hard-float. QEMU Cortex-A7 hoàn thành self-test và render. |
| Android | Biên dịch Java và tài nguyên bằng javac, AAPT2, D8. Kiểm tra ZIP, package vn.quoctuan.piconnect 0.9.4 mã 904. HTML, CSS và JS trong APK khớp nguồn. Chạy lại kịch bản HTTPS từ tài nguyên đóng gói. APK thử không ký và chỉ tồn tại trong thư mục tạm. |
| R4 gốc | Xác minh SHA-256 gói kỹ thuật, 520 mục gốc và 519 mục sau khi lọc. Trên Windows, 4 tệp Python của payload và 3 tệp WebView khớp bộ cài đã lưu. Nội dung 10 mục của APK gốc chưa ký khớp APK 904 đã ký. Xem [thay đổi](CHANGES.md). |

Bản ELF CI có SHA-256 `f12356c4f77470a8b527a74fd7dc1ca46de4a8d1fcb18038f836a511bce0ae69`, khác bản phát hành `b88e55dc2e55779ff1d30fae30db434303da8d469f8360c3d7b6b710e9fb15d3`. APK thử có SHA-256 `38e986fc1903d62ea713224763c081f34e584f210b7934739a0610bfad17f87f`, khác APK gốc chưa ký `4940bd529816834abf1c5590856d4d7b726a105f2573ec045fca830d25ccb5e1`. CI dùng chuỗi biên dịch và cách đóng gói thử riêng. Chưa xác nhận tái tạo bản phát hành giống từng byte.

## Kết quả mô phỏng

- **TFT** — 91/91 ảnh 480×320 khớp toàn bộ điểm ảnh RGB của mẫu cùng tên. Kiểm tra khởi động, chuyển trang, cảm ứng ngang, bàn phím, chuột, USB, AI, tệp, chế độ ngủ và đánh thức.
- **Pi Connect** — Playwright thử 390×844, 844×390, 320×640. Đạt 24 ô, 10 trang, điều khiển khung hiện tại, nhập chữ, khóa và nối lại, hạn chế chỉ xem, mở liên kết qua Android và kiểm tra tràn ngang. Đã so 21 ảnh với validation/phone. Kích thước khớp, cả 21 có khác biệt điểm ảnh. Ở 320×640 phần tiêu đề xuống dòng, ảnh ứng dụng khác nhiều nhất (79,209% pixel RGB khác ít nhất một kênh). Chưa xác định nguyên nhân. Không kết luận đồng nhất hình ảnh với Android thật.
- **API và thiết bị** — 153 ca API, 4 ca quyền, 118 kiểm tra Java và kết nối Java–Python qua TLS loopback. Kiểm tra ghép, thu hồi, phiên độc lập, khung cũ, tải tệp, phản hồi 401/403/409/507.
- **Mô phỏng phần cứng** — dữ liệu Web SSH mẫu và chặn đổi Wi-Fi khi có SSH, camera giả với FFmpeg, mạng LAN và DHCP giả, USB, máy in IPP/USB, driver Canon, lưu trữ rclone cục bộ. Không mở SSH thật.
- **Trình duyệt** — mã API khớp SHA-256 R4 `8209765c19f1809092ec2eb2b6d4a106c45c79b980adeb63b1ac3a3f461acb57`. Không thấy payload trình duyệt Pi hoặc tuyến web cũ. Kiểm thử xác nhận ô USB, 27 trang và không gọi trình duyệt Pi. Mã gỡ Chromium và kiểm thử trình duyệt trên runner vẫn được giữ. Việc gỡ gói trên máy thật chỉ có bằng chứng từ phiên triển khai trước.

## Bằng chứng và giới hạn

Đã tải lại bốn ZIP Artifacts, đối chiếu SHA-256 và kiểm tra CRC. Tổng cộng 112 ảnh trong [r4-evidence](https://github.com/tuanzobe1981/pi3-toolkit/actions/runs/49094714859/artifacts/16667414640). Nhật ký bổ sung gồm [navigation](https://github.com/tuanzobe1981/pi3-toolkit/actions/runs/49094714859/artifacts/16667334706), [controls](https://github.com/tuanzobe1981/pi3-toolkit/actions/runs/49094714859/artifacts/16667743851) và [devices](https://github.com/tuanzobe1981/pi3-toolkit/actions/runs/49094714859/artifacts/16668261640). Thời hạn lưu 14 ngày.

Chưa thử Pi, điện thoại, APK ký mới, camera, in thật, SSH, LAN, USB, màn hình và âm thanh phần cứng. Không truy cập Xeon hoặc chỉnh hệ thống đang vận hành. Chưa chạy test_link.py, test_ship.py, test_unweb.py vì cần ZIP triển khai riêng trên Linux, không đưa các gói đó lên runner công khai. Chưa chạy riêng bộ CUPS test-mock.py yêu cầu bộ lọc đã dựng. Các nhóm offline chạy riêng, không chạy nguyên test-all.sh cũ hay tạo gói phát hành cài thật. [Lịch sử lỗi](ERROR.log).
