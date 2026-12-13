# Xem báo cáo nhanh từ máy Windows

Dùng với PC của anh hoặc máy anh được phép kiểm tra. Pi hiển thị số liệu tại thời điểm tạo tệp. Muốn cập nhật số liệu, chạy lại công cụ trên PC và gửi tệp mới.

1. Trên PC, chép cả hai tệp trong thư mục **Windows** vào cùng một thư mục. Đọc mã trước khi chạy. Nhấp đúp **Export-PiCheck.cmd** bằng tài khoản thông thường. Trình chạy dùng Windows PowerShell 5.1. Nếu chính sách của công ty chặn tập lệnh, nhờ quản trị viên kiểm tra và phê duyệt hoặc ký tệp theo quy định.
2. Xem đường dẫn tệp vừa tạo trong cửa sổ. Chương trình ưu tiên Downloads của người dùng hiện tại, sau đó đến Desktop nếu Downloads không phải thư mục cục bộ phù hợp. Tên dạng **PI-CHECK-20261212-164537-1FA2.json**. Bốn ký tự cuối giúp tìm đúng lần kiểm tra trên Pi.
3. Trên Pi, mở **Quản lý tệp → Tải tệp lên**. Từ PC cùng mạng nội bộ tin cậy, nhập đúng địa chỉ hiển thị trên Pi vào trình duyệt, dùng mã ghép rồi chọn tệp JSON để gửi vào **Chung**. Giữ nguyên tên tệp. Đóng phiên nhận sau khi gửi xong.
4. Trở về mục kiểm tra máy tính trên Pi, đối chiếu bốn ký tự và ngày giờ. Giờ hiển thị theo đồng hồ PC lúc xuất. Nếu nhiều máy dùng múi giờ khác nhau, thứ tự theo giờ ghi trong tên tệp có thể khác thứ tự kiểm tra thực tế.

## Nội dung và giới hạn

Tệp gồm giờ kiểm tra, mã ngẫu nhiên cho lần xuất, dòng Windows, kiến trúc và số bản dựng, tải CPU tại lần đo, số luồng logic, RAM trống và tổng, dung lượng trống và tổng của phân vùng hệ điều hành, số bộ điều hợp mạng vật lý đang kết nối. Dữ liệu mạng không xác nhận khả năng truy cập Internet. Mã ngẫu nhiên không định danh máy. Công cụ không thu tên người dùng, tên máy, IP, MAC, SSID, mật khẩu, khóa sản phẩm hay danh sách tệp.

Ngưỡng cảnh báo ban đầu gồm CPU từ 90%, RAM hoặc phân vùng hệ điều hành còn tối đa 10%, không có kết nối vật lý hoặc thiếu số đo. Kiểm tra thêm trên PC trước khi kết luận. Công cụ xuất tệp không tự truyền dữ liệu, không yêu cầu quyền quản trị và không thay đổi cài đặt.

Pi chỉ đọc từ thư mục Chung, tối đa 100 báo cáo hiển thị từ 256 tên tệp mới nhất theo thứ tự tên. Mỗi tệp tối đa 16 KiB. Tệp có liên kết, sai tên, sai định dạng, không khớp giờ hoặc sai mã tham chiếu đều bị bỏ qua hoặc báo lỗi. Pi không thực thi nội dung tệp. Xóa báo cáo trên PC và trên Pi bằng Quản lý tệp khi không còn cần.
