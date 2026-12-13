# Tuyến kết nối

Đã thử hai lần từ Windows qua hồ sơ ProxyJump tới Xeon, rồi tới 127.0.0.1:24025 trên Xeon, qua dịch vụ đường hầm thường trực từ Pi đến SSH Pi. Windows là máy khách. Đóng phiên Windows không làm mất listener hay thay PID dịch vụ Pi.

Đề xuất riêng, chưa triển khai — Cloud → proxy CONNECT của môi trường → VPN Tailscale được phê duyệt → SSH trên địa chỉ VPN của Xeon → loopback Xeon → đường hầm cũ → Pi. Không cấu hình Windows làm relay. Chỉ cho phép đích VPN cụ thể, không quảng bá cả LAN. Không NAT hay bind công khai cổng Pi. HTTPS Web SSH 443 là giao diện đăng nhập, chưa xác minh hỗ trợ SSH máy khách.

Không có hostname và cổng gateway đã xác minh từ Cloud. gateway.invalid cố ý chặn sử dụng nhầm. Cổng 22 chỉ là đề xuất trên VPN.
