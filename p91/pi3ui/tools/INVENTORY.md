# Nhập danh sách thiết bị cho IP Scanner

Có thể dùng IP Scanner ngay khi chưa nhập danh sách. Khi cần bổ sung tên máy, hãng, hệ điều hành hoặc dịch vụ, quản trị viên có thể nhập các bản ghi sẵn có và ghép với địa chỉ MAC mà Pi đã biết. Công cụ chỉ đọc CSV cục bộ. Thời điểm và dịch vụ hiển thị do người lập danh sách cung cấp. Chúng có thể đã thay đổi.

## Chuẩn bị tệp

Tạo bản riêng của `tools/inventory-example.csv` ngoài thư mục gói. Thay toàn bộ 5 dòng minh họa bằng dữ liệu được phép sử dụng. Không nhập ví dụ vào Pi đang dùng thật. Giữ nguyên dòng đầu, thứ tự bảy cột và mã hóa UTF-8. Dấu phân cách là dấu phẩy. Bao trường chứa dấu phẩy trong dấu ngoặc kép.

```csv
mac,name,kind,vendor,os,services,date
02:00:00:00:00:01,Máy tính mẫu,Máy tính,,Windows 10,"SSH 22, HTTP 80, RDP 3389, SMB 445",2026-12-01 09:30
```

| Cột | Ý nghĩa | Tối đa, byte UTF-8 |
|---|---|---|
| mac | Bắt buộc, địa chỉ MAC đơn hướng duy nhất của giao diện | 17 sau chuẩn hóa |
| name | Tên hiển thị | 63 |
| kind | Ví dụ Máy tính, Bộ định tuyến, Camera IP, Máy in, Máy chấm công | 47 |
| vendor | Hãng sản xuất | 63 |
| os | Hệ điều hành đã ghi nhận | 79 |
| services | Tên dịch vụ và cổng theo hồ sơ đã có | 127 |
| date | Bắt buộc, ngày giờ địa phương YYYY-MM-DD HH:MM, dùng đồng hồ 24 giờ | 16 |

Để trống trường chưa biết. Từ UNKNOWN cũng được chuyển thành ô trống. Ngày phải có thật. Công cụ không quy đổi múi giờ. Không lưu mật khẩu, mã truy cập, dữ liệu chấm công, thông tin nhân sự hoặc nội dung riêng tư. Dùng đúng MAC của cổng mạng cần đối chiếu. Wi-Fi và Ethernet có thể dùng MAC khác nhau trên cùng một máy.

Tệp chứa 1–256 dòng dữ liệu, tối đa 256 KiB. Không dùng dòng trống, tab, ký tự điều khiển, ký tự định dạng ẩn hoặc xuống dòng trong ô. MAC có thể viết liền, phân tách bằng dấu hai chấm hoặc gạch nối theo từng cặp, hoặc bằng dấu chấm sau mỗi nhóm bốn chữ số. Công cụ loại khoảng trắng biên, chuẩn hóa Unicode NFC, đổi MAC thành dạng AA:BB:CC:DD:EE:FF và từ chối MAC trùng. Ký tự tiếng Việt có thể chiếm nhiều byte.

## Hồ sơ được phép khi nối trực tiếp

Chỉ khai báo hồ sơ cho thiết bị thuộc phạm vi được phép kiểm tra. Dùng dây mạng riêng cắm trực tiếp vào eth0. Để nhận diện một thiết bị, đường nối này phải có IPv4 riêng hiện tại ổn định, cùng mạng cục bộ, không có cổng mạng mặc định trên eth0 và chỉ có một thiết bị hiện tại khớp MAC đã biết. Giao diện Wi-Fi của Pi có thể vẫn phục vụ kết nối quản trị. Không thay cấu hình mạng để ép nhận diện. Khi có nhiều thiết bị, thông tin cũ hoặc không khớp, hãy kiểm tra đúng thiết bị bằng biểu mẫu thủ công.

Trong cột services, giữ đúng chữ hoa, một khoảng trắng trước số và phân tách từng mục bằng dấu phẩy. Chỉ thêm đúng một mục chuyên dụng phù hợp với loại thiết bị. Các dịch vụ khác chỉ là ghi chú từ hồ sơ. Dùng ngoặc kép bao toàn bộ ô nếu có nhiều mục. Ba dòng cuối tệp ví dụ minh họa cách ghi.

| Cột kind | Mục trong services | Ý nghĩa |
|---|---|---|
| Camera hoặc Camera IP | CAM 1 | Chọn hồ sơ số 1 trong `/etc/pi3field/cameras.json`. Số 1 là thứ tự hồ sơ. Không dùng số cổng ở đây. Mô-đun camera hiện có kiểm tra hồ sơ. |
| Máy in | IPP 631 | Chỉ dùng khi hồ sơ xác nhận máy in hỗ trợ IPP qua cổng 631. |
| Máy chấm công | CHAMCONG 5001 | 5001 chỉ là số minh họa. Thay bằng đúng cổng TCP đã biết của máy chấm công được phép kiểm tra. |

Nếu chưa có mục phù hợp, để trống hoặc chỉ giữ ghi chú. Với camera thuộc hãng được hỗ trợ, dùng biểu mẫu camera hiện có. Với máy chấm công, dùng ô nhập cổng thủ công. Không ghi tài khoản, mật khẩu, khóa, URL xác thực hoặc mã bí mật vào CSV. Đối chiếu số hồ sơ với cấu hình đã được duyệt trên Pi trước khi nhập. Bộ nhập CSV không kiểm tra trực tiếp dịch vụ trên thiết bị.

## Kiểm tra và nhập

Chạy từ thư mục pi3ui đã xác minh mã băm. Dùng đường dẫn tuyệt đối của tệp CSV riêng trên máy. Không thay tệp mẫu trong bộ nguồn vì sẽ làm sai mã băm của gói.

```sh
/usr/bin/python3 -I -B tools/test-inventory.py
/usr/bin/python3 -I -B tools/import-inventory.py plan /duong/dan/thiet-bi.csv
```

Lệnh plan chỉ kiểm tra và in số bản ghi, dung lượng và SHA-256 của dữ liệu TSV sau chuẩn hóa. Cũng có thể bỏ từ plan. Đối chiếu số bản ghi và nguồn CSV trước khi ghi. Khi cần cập nhật, thay đường dẫn và chuỗi bên dưới bằng đúng 64 ký tự SHA-256 ở dòng SHA256 của plan. Dùng cùng bản CSV trên Pi.

```sh
sudo -n /usr/bin/python3 -I -B tools/import-inventory.py apply /duong/dan/thiet-bi.csv --sha256 MA_SHA256_TSV
```

Lệnh apply kiểm tra đúng Pi 3B+ armhf đã xác minh trong dự án và mã băm. Lệnh này thay toàn bộ danh sách, vì vậy hãy giữ đủ những dòng cũ còn cần dùng. Dữ liệu giống hệt sẽ được giữ nguyên. Trước khi thay, bộ nhập lưu và kiểm tra bản sao riêng trong `/var/backups/pi3ui/`. Lần nhập đầu tiên chưa có dữ liệu cũ để sao lưu. Giữ bản CSV trước đó để có thể chạy lại plan và apply nếu cần khôi phục. Không tải tệp thật hoặc bản sao lên thư mục báo cáo.

Tệp đích `/var/lib/pi3ui/inventory.tsv` thuộc root, nhóm root, quyền 0600, cùng thứ tự cột, không có tiêu đề, ngăn cách bằng tab, kết thúc mỗi dòng bằng LF. Công cụ từ chối liên kết và tệp đích có chủ sở hữu hoặc quyền sai. Khi hoàn tất, vào lại IP Scanner và kiểm tra một thiết bị đã có trong bộ nhớ mạng của Pi. Tên dịch vụ không chứng minh cổng đang mở. Việc nhập danh sách không tạo liên lạc với thiết bị.
