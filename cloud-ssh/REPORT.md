# Pi 3B+ · SSH Cloud · 13/12/2026

- WINDOWS_SSH = DA_XAC_MINH
- GATEWAY_READY = false
- CLOUD_NETWORK_READY = false
- CLOUD_CREDENTIALS_READY = false
- CLOUD_SSH_VERIFIED = false
- CLOUD_SSH = CHUA_XAC_MINH
- WINDOWS_INDEPENDENT = CHUA_XAC_MINH_END_TO_END

## Windows

17:23:06–17:23:18 giờ Việt Nam. Hai vòng kết nối riêng biệt, 4 mã thoát 0. Hai khóa ED25519 khớp hồ sơ tin cậy và khóa host công khai trên từng máy. SSH Xeon active, listener 24025 chỉ trên loopback. Trang đăng nhập HTTPS phản hồi 200 từ Windows. Không thấy Tailscale chạy hay lệnh tailscale trên Xeon.

Pi 3 Model B Plus Rev 1.3, Linux 6.18.65+rpt-rpi-v7, uptime 6 giờ 09 phút, RAM khả dụng 703/920 MiB, đĩa còn 48/57 GiB. SSH, pi3ui và erp-ssh-linux-tunnel active. Đường hầm enabled từ 04:06:13 UTC, cùng PID sau khi đóng phiên khách, NRestarts=0. Chỉ chặng Pi → Xeon có bằng chứng độc lập Windows.

## Cloud

Phiên thiết lập pi3-toolkit đang áp dụng restricted, package_managers. Không thấy tuyến SSH được cấp tới gateway. GET trang đăng nhập HTTPS 443 bị proxy từ chối trước khi tới máy chủ. Không ghi địa chỉ nội bộ hoặc định danh máy thật lên repo công khai. Không có đích SSH Cloud đã xác minh. Cấu hình SSH mặc định tại Cloud lỗi quyền tệp. Chưa có danh tính riêng hay cơ chế gắn khóa dạng tệp được xác nhận.

Hai alias trong mẫu đã qua ssh -G -F ngoại tuyến trên Windows. Script qua bash -n và dừng an toàn khi thiếu nc. Chưa cài alias hoặc chạy hai lệnh nghiệm thu trong Cloud. Không dùng sudo, không đổi khóa, dịch vụ, mạng, agent hay thiết bị. Xem [đề xuất và điều kiện](CLOUD-SETUP.md) và [bằng chứng](TEST-RESULT.json).
