# Pi3 · Đánh giá runner 13/12/2026

**Quyết định không triển khai.** [Kết quả](TEST-RESULT.json) · [Mốc SSH cũ](../cloud-ssh/REPORT.md) · [Workflow mẫu bị vô hiệu hóa](pi-status.yml.example).

## Bằng chứng

17:27:10 giờ Việt Nam. Qua hồ sơ đã ghim, tài khoản thường đọc Xeon x86_64, 24 CPU logic, 44.912 MiB khả dụng trên 47.228 MiB, 202 GiB trống trên 233 GiB. SSH active, 127.0.0.1:24025 LISTEN. Có thiết bị KVM và Docker CLI. HTTPS API GitHub trả 200. Chưa chứng minh quyền tạo VM, cấu hình cô lập hay kết nối đầy đủ danh sách miền runner. Không mở phiên Pi mới.

GitHub API tại mốc 8905eec trả kho public thuộc tài khoản cá nhân, main protected=false, không có rule hiệu lực, 0 environment và 0 runner cấp kho. Actions bật, lần gần nhất thành công thuộc CI R4. Không có lần chạy job trạng thái Pi. Không thay đổi chính sách kho.

## Nguy cơ và quyết định

[GitHub cảnh báo về runner tự quản trên kho công khai](https://docs.github.com/en/actions/reference/security/secure-use#hardening-for-self-hosted-runners). Workflow có thể thực thi mã tùy ý trong môi trường runner. Người sửa workflow có thể bỏ điều kiện nhánh, bỏ environment hoặc tạo job khác trỏ cùng nhãn. Nhãn, script kiểm tra, tài khoản thường và permissions rỗng không tạo ranh giới an toàn. Không gắn runner vào kho này, không cấp Docker socket, không chạy job cùng hệ điều hành với ERP. Không tự tạo environment trống vì chưa có người duyệt bắt buộc.

## Phương án ưu tiên khi cấm hoàn toàn lệnh từ GitHub

Không dùng self-hosted runner. Dùng dịch vụ nội bộ định kỳ do quản trị viên cài và kiểm soát trên Xeon, chỉ đọc một yêu cầu trạng thái đã được duyệt từ hàng đợi riêng qua HTTPS outbound. Xác minh chữ ký, danh tính người duyệt độc lập, hạn dùng và mã một lần ngoài GitHub. Chỉ chấp nhận loại STATUS, không nhận shell, địa chỉ, đường dẫn, mã nguồn hay tham số từ workflow. Chỉ trả mã sức khỏe vào kênh riêng. Không công khai thông tin máy. Chưa triển khai dịch vụ này.

## Nếu cho phép thực thi bên trong máy ảo dùng một lần

1. Dùng kho vận hành riêng thuộc tổ chức có khả năng giới hạn runner group theo đúng workflow và ref. Bảo vệ main, cấm bypass và force push, bắt buộc review CODEOWNERS đối với workflow. Cấu hình pi3-read-approved chỉ nhận main, người duyệt độc lập, cấm tự duyệt và bỏ qua. Xác minh các chính sách từ bên ngoài runner trước khi cấp job. Nếu thiếu tính năng, dừng.
2. Tạo VM sạch cho đúng một job, tài khoản runner không root, không sudo, không mount host, không key, không agent, không quyền ERP, không kết nối LAN hoặc loopback host. Chỉ cho phép egress cần thiết tới GitHub và kênh IPC chuyên biệt. Không dùng Docker đặc quyền. Hủy VM và đăng ký runner sau job.
3. Quản trị viên kiểm soát adapter trong ảnh VM và broker ngoài VM. Chưa có hai thành phần này. Broker phải xác minh phê duyệt, repo, workflow SHA, protected ref, environment và run ID một lần, giới hạn kích thước, thời gian, tần suất và từ chối phát lại. Không tải mã từ GitHub trên host. Chỉ sau xác thực mới chuyển đúng 7 byte STATUS kèm LF vào stdin của probe rồi đóng luồng.
4. Probe mẫu chỉ chạy dưới tài khoản riêng trên Xeon. Đích cố định là loopback của Xeon. Dùng khóa riêng mới, host key ghim độc lập, tài khoản Pi riêng chỉ cho phép đúng lệnh đọc trong probe qua forced command, cấm PTY, forwarding, sudo và shell. Không tái dùng khóa Windows hay tài khoản ERP. Không chỉnh tunnel. Chỉ xuất HEALTHY hoặc trạng thái lỗi. Không chạy probe trên host lúc này.
5. Trước triển khai, thử trong phòng lab với đích giả, bao gồm sai ref, PR, workflow thay đổi, thiếu review, phát lại, truy cập host và rò rỉ thông tin. Xác minh từ chối ở lớp ngoài VM. Chỉ sau khi đạt mới thay tên kho mẫu trong bản riêng, đưa vào .github/workflows của kho riêng, duyệt đúng một workflow_dispatch từ main, đối chiếu một lần đọc ở broker khi Windows không kết nối. Nếu thất bại, tắt dispatch, thu hồi đăng ký và quyền broker, hủy VM và gỡ đúng khóa mới. Giữ nguyên ERP và đường hầm.

## Thử ngoại tuyến

Trong venv riêng có PyYAML 6.0.3, chạy `python -I -B runner-status/test_offline.py`. Đạt 5/5, mã 0. SSH được mock toàn bộ. Kiểm tra YAML bằng parser và assertion, không chạy Actions. Venv cách ly phụ thuộc, không chứng minh cô lập VM. Không dùng bản mẫu để kích hoạt runner trong kho công khai.
