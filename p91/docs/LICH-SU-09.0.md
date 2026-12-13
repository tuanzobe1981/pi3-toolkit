# Nhật ký 08.4 → 09.0 · 13/12/2026

Bản nền mã nguồn là Pi3-TFT-08.4.zip, SHA-256 5e7754248e8e8fca3bbe153e4aa2e7984ecf660188535eba0de250c6742b5581. Bản đang chạy trên Pi theo báo cáo vẫn là 08.3. Đã so sánh trực tiếp nội dung từng tệp. Giữ lại toàn bộ đường dẫn trong gói nền. Bảng dưới loại trừ chính tài liệu này và hai danh mục băm.

- Sửa phép kiểm tra nhập camera bằng đồng hồ kiểm thử có thể điều khiển. Kiểm tra riêng thao tác nhập, xóa bản nháp và nhịp trao đổi. Không đổi ngưỡng nhịp thật.
- Bổ sung menu Pi Connect, liên kết nội bộ, cử chỉ, trạng thái thiết bị và chế độ màn hình ảo. Giữ các công cụ kỹ thuật và tài nguyên ảnh động trước đó.
- Bổ sung dịch vụ tách quyền, ứng dụng Android, thử giao tiếp, quy trình cài và hoàn tác, quan sát 30 phút. Tiện ích chuẩn bị thành phần SMB xác nhận mã phiên bản mới.
- Không thay API key hay thông tin đăng nhập. Không có khóa ký APK trong gói. Không kèm tệp biên dịch x86 cho Pi.

| Thay đổi | Đường dẫn trong p90 |
|---|---|
| Thêm | README-09.md |
| Thêm | android/README.md |
| Thêm | android/app/build.gradle |
| Thêm | android/app/src/main/AndroidManifest.xml |
| Thêm | android/app/src/main/assets/app.js |
| Thêm | android/app/src/main/assets/index.html |
| Thêm | android/app/src/main/assets/style.css |
| Thêm | android/app/src/main/java/vn/quoctuan/piconnect/Bridge.java |
| Thêm | android/app/src/main/java/vn/quoctuan/piconnect/MainActivity.java |
| Thêm | android/app/src/main/java/vn/quoctuan/piconnect/Mux.java |
| Thêm | android/app/src/main/java/vn/quoctuan/piconnect/Phone.java |
| Thêm | android/app/src/main/java/vn/quoctuan/piconnect/Routes.java |
| Thêm | android/app/src/main/java/vn/quoctuan/piconnect/Store.java |
| Thêm | android/app/src/main/java/vn/quoctuan/piconnect/Wire.java |
| Thêm | android/app/src/main/res/drawable-nodpi/qt.webp |
| Thêm | android/app/src/main/res/values/styles.xml |
| Thêm | android/app/src/main/res/xml/accessory_filter.xml |
| Thêm | android/build-apk.ps1 |
| Thêm | android/build-apk.sh |
| Thêm | android/build.gradle |
| Thêm | android/settings.gradle |
| Thêm | android/tests/Offline.java |
| Thêm | android/tests/PythonPeer.java |
| Thêm | android/tests/test-java.sh |
| Thêm | android/tests/test-peer.py |
| Thêm | android/tests/test-view.py |
| Thêm | connect/__init__.py |
| Thêm | connect/aoa.py |
| Thêm | connect/api.py |
| Thêm | connect/assistant.py |
| Thêm | connect/broker.py |
| Thêm | connect/fieldnet.py |
| Thêm | connect/files.py |
| Thêm | connect/hardware.py |
| Thêm | connect/paper.py |
| Thêm | connect/serial.py |
| Thêm | connect/state.py |
| Thêm | connect/tft.py |
| Thêm | connect/video.py |
| Thêm | docs/30-KICH-BAN.md |
| Thêm | docs/API.md |
| Thêm | docs/NETWORK.md |
| Thêm | docs/TFT.md |
| Thêm | docs/YEU-CAU-GOC.txt |
| Thêm | install.py |
| Thêm | observe.py |
| Thêm | pi-connect.service |
| Sửa | pi3ui/ai-context.h |
| Sửa | pi3ui/ai-fields.h |
| Sửa | pi3ui/ai-overlay.h |
| Thêm | pi3ui/connect-center.h |
| Thêm | pi3ui/connect-link.h |
| Thêm | pi3ui/connect-strip.h |
| Sửa | pi3ui/home.h |
| Sửa | pi3ui/main.cpp |
| Sửa | pi3ui/menus.h |
| Sửa | pi3ui/screens.h |
| Sửa | pi3ui/tools/share-deps.py |
| Thêm | pi3ui/tools/test-connect.cpp |
| Thêm | pi3ui/tools/test-connect.sh |
| Sửa | pi3ui/tools/test-field.cpp |
| Sửa | pi3ui/touch.h |
| Sửa | pi3ui/transfer.h |
| Sửa | pi3ui/usb-keys.h |
| Thêm | server.py |
| Thêm | tests/test_fieldnet.py |
| Thêm | tests/test_files90.py |
| Thêm | tests/test_hardware.py |
| Thêm | tests/test_install90.py |
| Thêm | tests/test_job_rate.py |
| Thêm | tests/test_observe.py |
| Thêm | tests/test_paper.py |
| Thêm | tests/test_transport.py |
| Thêm | tests/test_video.py |
