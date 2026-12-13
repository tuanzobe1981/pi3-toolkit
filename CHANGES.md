# Thay đổi khi nhập Pi3 Toolkit 09.1-R4

Ngày 13/12/2026, nhánh main. Lịch sử giữ commit 212d0ce ban đầu. [Commit nhập nguồn](https://github.com/tuanzobe1981/pi3-toolkit/commit/82933962e90426f8569f8e9e142b3b13ae76f2a7).

## Đối chiếu gói kỹ thuật

- PI3-09.1-R4-KyThuat.zip có 521 tệp. SHA-256 `144be648e43561fba3c6213987d3f33f47696a8f2b30b9075765038090f41085`. Đối chiếu đủ 520/520 mục trước khi nhập. Có 514 tệp giữ nguyên byte và đường dẫn.
- README.md gốc của kho được cập nhật để trỏ tới tài liệu. README của gói chuyển thành README-R4.md, bỏ liên kết Drive nội bộ. Không đưa lệnh triển khai riêng 00-CODEX-PI3-R4.txt lên kho công khai.
- p91/pi3ui/network/registered.py và README.md bên cạnh dùng UUID mẫu và tên miền dành cho ví dụ. win/deliver.py dùng đường dẫn và alias SSH mẫu. win/signapk.py dùng getpass khi cần thông tin ký. Chưa thử ký với bản công khai. Không cung cấp hồ sơ hoặc khóa thật.
- Tạo lại SHA256SUMS cho 519 tệp nhập đã rà soát. Đây là mốc nhập, không gồm tài liệu quản lý kho và CI mới. Có thể chạy `sha256sum -c SHA256SUMS` tại commit nhập.
- Giữ nguyên mã hiển thị, tài nguyên, API, mã Java và WebView, driver, công cụ đóng gói và các bài kiểm thử sản phẩm. Tệp mô phỏng, địa chỉ mẫu và QR demo thuộc bộ thử. Không đưa APK, ZIP triển khai, dữ liệu người dùng hoặc bản sao hệ thống lên kho.

## Tự động hóa

- Thêm quy tắc loại tệp cục bộ và giữ nguyên byte trong Git. GitHub Actions chỉ đọc nội dung kho, không giữ xác thực sau checkout. Các lượt chạy lưu log, ảnh và kết quả trong Artifacts 14 ngày.
- ci/check.sh kiểm tra cú pháp, gói Git, Python, Java, dịch vụ mô phỏng, WebView và giao tiếp qua TLS loopback. ci/arm.sh tạo ELF armhf rồi chạy QEMU. ci/android.sh tạo APK kiểm thử không ký trong thư mục tạm. ci/removal.py kiểm tra nguồn sau khi loại trình duyệt. ci/native.sh tách các nhóm C++ và boot mô phỏng. ci/results.py ghi kết quả từng nhóm.
- Bổ sung đường dẫn SDK và phụ thuộc kiểm thử sau khi runner báo lỗi. Tệp báo cáo đơn thuần không kích hoạt chạy lại. Không thay đổi dịch vụ đang vận hành.
