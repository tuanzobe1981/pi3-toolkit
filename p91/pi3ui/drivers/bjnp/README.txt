KẾT NỐI MẠNG CANON BJNP • RASPBIAN TRIXIE ARMHF

Gói tùy chọn cups-backend-bjnp 2.0.3-5 cung cấp /usr/lib/cups/backend/bjnp cho CUPS. Dùng với máy Canon có hỗ trợ giao thức BJNP qua mạng nội bộ. Máy vẫn cần trình điều khiển kết xuất phù hợp với model. Gói này không bổ sung PPD, CAPT, UFR II hoặc chức năng in qua USB. Không tự chọn gói chỉ vì máy in mang nhãn Canon.

Gói cần libc6 từ 2.34 và libcups2t64 từ 1.4.0. Cần CUPS đang hoạt động để sử dụng. Gutenprint nằm trong nhóm khuyến nghị, không phải phụ thuộc bắt buộc. Hãy kiểm tra kế hoạch cài trên Pi trước. Không chạy trực tiếp tệp bjnp để thử ngoại tuyến vì nó có thể tìm máy in trên mạng.

Nguồn gói nhị phân Raspbian
https://archive.raspbian.org/raspbian/pool/main/c/cups-bjnp/cups-backend-bjnp_2.0.3-5_armhf.deb
SHA-256   9aea396eaabc4e94b8a563ed141632c3a0de526e8341ac219bfbf5f0fe65ec8b
Tệp nguyên gốc 22.560 byte, ARM 32-bit EABI5 VFP hard-float. Đã đối chiếu thông tin và mã băm của gói. Chưa chạy trên Pi hoặc in trên máy thật.

Kiểm chứng mã băm
Đã kiểm tra chữ ký của InRelease trong kho trixie ngày 12/12/2026, 10:27:07 UTC bằng sqv và khóa Raspbian A0DA38D0D76E8B5D638872819165938D90FDDD2E. Hai tệp chỉ mục đầy đủ khớp mã băm sau.
main/binary-armhf/Packages.xz   1c5d8b20e936e89a2abdc3fe782a11730db67a1f75cdf7090bb7d2ba168718bd
main/source/Sources.xz          1550bce3579085bd13daf9b42a6f27481d0fb0b5534d3e03a4adbac018753ae0
Trong provenance có InRelease gốc và hai mục trích riêng từ chỉ mục. Cần chỉ mục đầy đủ đúng thời điểm để tự xác minh lại chuỗi chữ ký. Kho trực tuyến có thể đã thay đổi.
https://archive.raspbian.org/raspbian/dists/trixie/

Mã nguồn và giấy phép
Thư mục source chứa đủ ba tệp của bộ nguồn cups-bjnp 2.0.3-5, bản quyền và GPL phiên bản 2. Phần mềm chính mang GPL-2+, phần đóng gói Debian mang GPL-2. Xem chi tiết trong source/copyright. Các tệp nguồn tải từ Debian có SHA-256 trùng với từng mục trong chỉ mục Sources đã xác minh của Raspbian.
https://deb.debian.org/debian/pool/main/c/cups-bjnp/
