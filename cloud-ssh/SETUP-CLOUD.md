# Nghiệm thu chỉ đọc

Chỉ thực hiện sau khi đủ [điều kiện](CLOUD-SETUP.md). Mở phiên mới của pi3-toolkit trên main. Kiểm tra ssh -V, nc OpenBSD và ssh -G. Nếu cấu hình hệ thống sai quyền sở hữu, yêu cầu quản trị môi trường sửa ảnh máy trước. Không bỏ qua kiểm tra quyền.

Sao chép config.example vào cấu hình cá nhân ngoài Git, thay gateway.invalid và cổng bằng đích VPN đã xác minh. Đưa Include riêng trước các mặc định trong ~/.ssh/config. Giữ nguyên các mục khác. Đối chiếu ssh -G cho cả hai alias, xác nhận khóa và đích trước khi thử.

```sh
sh cloud-ssh/check-connection.sh
```

Lệnh đầu phải là `ssh -o BatchMode=yes pi3-via-cloud 'hostname && date -Is && uptime'`. Kiểm tra model, Linux, ba dịch vụ, RAM và dung lượng từ lệnh thứ hai. Chỉ nghiệm thu khi cả hai trả 0, đúng máy đã ghim và có bằng chứng phiên phát sinh từ Cloud khi không còn phiên SSH Windows. Không tải đầu ra thô lên GitHub.
