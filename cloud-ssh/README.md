# Đọc trạng thái Pi 3B+ từ Cloud

**CLOUD_SSH=CHUA_XAC_MINH**. Chỉ có mẫu ngoại tuyến. Chưa nhập gateway, chưa cấp quyền. Không dùng mẫu trong production.

1. Đọc [báo cáo](REPORT.md) và [sơ đồ](CONNECTION-TOPOLOGY.md).
2. Sau khi có tuyến và bí mật bảo mật theo [điều kiện](CLOUD-SETUP.md), thực hiện [nghiệm thu](SETUP-CLOUD.md).
3. Chạy `sh cloud-ssh/check-connection.sh` trong Cloud. Dừng nếu sai định danh. Không chạy trên Pi.

[JSON](TEST-RESULT.json) · [Lỗi](ERROR.log) · [Hoàn nguyên](ROLLBACK.md).
