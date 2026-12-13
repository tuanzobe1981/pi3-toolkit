# Nhật ký Pi Connect 09.1 · 13/12/2026

Đối chiếu từng tệp với gói Pi3-Connect-09.0.zip, SHA-256 76938a190a59a7b2af4da3ef6acff9ab23ac0da5adcec07bbcedb8f0af86ef64. Giữ lại toàn bộ đường dẫn cũ dưới thư mục p91. [Lịch sử trước 09.1](LICH-SU-09.0.md). Danh mục không liệt kê chính nó và hai tệp SHA256SUMS.

1. Thư mục thử riêng trên ổ có dung lượng đạt yêu cầu. Trình chạy bên ngoài gói kiểm tra cả lựa chọn thực của tiến trình Python con. Không giảm giới hạn dự phòng.
2. Vùng tạm riêng cho bản quét. Kiểm tra ổ, tệp đích, lượt ghi đồng thời, từ chối trước khi gửi qua HTTPS, xử lý thiếu chỗ và ngắt giữa chừng. Ghi chẩn đoán giới hạn. Tự nhận rclone khi thư viện riêng vừa được chuẩn bị sau lúc khởi động.
3. Android 0.9.1 chờ tín hiệu 100 Continue, dừng khi Pi trả lỗi, giữ lại mục chưa gửi. Ưu tiên dựng bằng Gradle, cập nhật hai script dự phòng.
4. Dấu nhận diện 09.1 trên TFT, trình cài và bản sao lưu. Kiểm tra TLS nội bộ và quyền sau khi cài. Bổ sung các phép thử thiếu chỗ, dữ liệu và kênh truyền, bỏ hai thiết lập tắt dự phòng trong các bài thử cũ.

| Loại | Đường dẫn |
|---|---|
| Sửa | README-09.md |
| Sửa | android/README.md |
| Sửa | android/app/build.gradle |
| Sửa | android/app/src/main/assets/app.js |
| Sửa | android/app/src/main/java/vn/quoctuan/piconnect/Bridge.java |
| Sửa | android/app/src/main/java/vn/quoctuan/piconnect/Wire.java |
| Sửa | android/build-apk.ps1 |
| Sửa | android/build-apk.sh |
| Sửa | android/tests/Offline.java |
| Sửa | android/tests/PythonPeer.java |
| Sửa | android/tests/test-peer.py |
| Sửa | android/tests/test-view.py |
| Sửa | connect/__init__.py |
| Sửa | connect/api.py |
| Sửa | connect/files.py |
| Sửa | connect/paper.py |
| Sửa | docs/30-KICH-BAN.md |
| Sửa | docs/API.md |
| Thêm | docs/LICH-SU-09.0.md |
| Sửa | docs/NETWORK.md |
| Sửa | docs/TFT.md |
| Sửa | install.py |
| Sửa | observe.py |
| Sửa | pi3ui/main.cpp |
| Sửa | pi3ui/tools/share-deps.py |
| Sửa | server.py |
| Thêm | tests/test_capacity91.py |
| Sửa | tests/test_files90.py |
| Sửa | tests/test_install90.py |
| Sửa | tests/test_transport.py |
| Sửa | tests/test_video.py |
| Thêm | verify_local.py |
