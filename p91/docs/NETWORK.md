# Pi Connect 09.1 · Kết nối tại công trình

## Vai trò và điều kiện

Khi ở văn phòng, giữ nguyên LAN hoặc Wi-Fi đang hoạt động. Chỉ bật chế độ công trình khi cần. Hãy hoàn tất phiên triển khai qua SSH trước. Dịch vụ chặn chuyển mạng khi đang có SSH tương tác, khi có giao dịch pi3net hoặc khi điện thoại đang dùng chính bộ Wi-Fi sắp chuyển. Nếu đang điều khiển bằng Wi-Fi tích hợp, trước tiên hãy chọn USB hoặc một mạng quản trị khác. Không tắt SSH để vượt kiểm tra.

- Hệ thống đọc liên kết thiết bị trong sysfs để phân vai theo phần cứng. Wi-Fi hàn trên bo là điểm phát. Thiết bị USB có driver Wi-Fi là ứng viên kết nối Internet. Bộ LAN7800 của Pi 3B+ nằm sau hub USB nội bộ, được nhận dạng riêng theo cổng, mã sản phẩm và driver. Tên cổng do nhân Linux cấp có thể khác. Chưa có driver thì phân loại có thể chưa xác định.
- Kết nối Ethernet tích hợp dành cho thiết bị cần kiểm tra. Chế độ công trình không sửa Ethernet, cấu hình pi3net, DNS hệ thống hay cầu mạng. Nếu cổng khác đang giữ ưu tiên, Pi từ chối xác nhận USB Wi-Fi cho đến khi hai tra cứu đường truyền IPv4 thực sự chọn đúng USB Wi-Fi. Bảng tuyến chỉ chứng minh đường đi. Khả năng ra Internet dựa trên trạng thái mới nhất của NetworkManager, có thể chưa có dữ liệu.
- Chọn USB Wi-Fi, tìm mạng, chọn SSID và nhập mật khẩu WPA2 cá nhân. Khi có nhiều USB Wi-Fi, cần chọn đúng cổng. Bật ghi nhớ nếu muốn NetworkManager lưu hồ sơ sau khi kiểm tra. Nếu chọn ghi nhớ, hồ sơ gắn với phần cứng và tên giao diện tại thời điểm lưu. Sau khi đổi tên cổng có thể cần thiết lập lại.
- Với điểm phát, có thể để trống tên và mật khẩu để tạo ngẫu nhiên. Chọn dải nội bộ tự động, tránh tuyến có sẵn. Ghi lại thông tin trước khi kích hoạt. Chuyển điện thoại sang điểm phát và giữ kết nối khi máy báo không Internet. IP Pi là địa chỉ đầu tiên của dải đã chọn, ví dụ 192.168.50.1 cho 192.168.50.0/24. Điện thoại vẫn phải ghép đôi riêng.
- Xem kế hoạch, áp dụng và xác nhận trong 45 giây. Nếu thiếu xác nhận hoặc mất liên kết, dịch vụ yêu cầu NetworkManager hoàn tác. NetworkManager còn giữ điểm khôi phục 115 giây cho đúng cổng đó nếu dịch vụ bị dừng đột ngột. Không tạo lại lệnh khi chưa đối chiếu trạng thái. Dừng phiên chỉ áp dụng cho hồ sơ do Pi Connect tạo. Quên hồ sơ được chỉ định sẽ xóa hồ sơ đó. Không chỉnh sửa hồ sơ có trước.
- Mặc định điểm phát dùng IPv4 thủ công, DHCP riêng chỉ cho cổng Wi-Fi tích hợp, không cấp gateway hay DNS, không tự mở NAT. Nếu nhân Linux đang bật chuyển tiếp IPv4 từ trước, Pi từ chối chế độ cô lập này. Không tự thay đổi chính sách của máy. Khi lưu chế độ AP, NetworkManager có thể kết nối lại lúc khởi động, dịch vụ tự kiểm tra và phục hồi DHCP cho đúng hồ sơ. Kết nối lại phần cứng sau khi mất điện cần thử trên Pi thật.
- Chỉ khi chủ máy chọn chia sẻ Internet, có tuyến qua USB Wi-Fi và có nftables, chế độ phiên tạm mới dùng kết nối shared của NetworkManager. Bảng lọc chuyển tiếp riêng được thêm trước khi kích hoạt, ràng buộc tên cổng ra USB và chặn dải riêng. Không áp dụng chia sẻ khi khởi động lại. Không dùng tùy chọn này cho mạng không tin cậy. Nhân Linux, chính sách tường lửa và quyền dịch vụ có thể ngăn kích hoạt. Chức năng này chưa qua thử nghiệm thiết bị thật. Bộ phát QR cũ của Cài đặt Wi-Fi là phiên thiết lập riêng có thời hạn, khác với AP Pi Connect.
- Nếu hai mạng đang trùng dải, cấu hình mới bị từ chối hoặc hoàn tác. Dịch vụ không tự đổi IP camera. Nếu cổng LAN có IP từ DHCP, camera im lặng hoặc có thiết bị thứ hai, quan sát thụ động có thể không cho IP. Dấu hiệu IP là địa chỉ tự khai báo trong 60 giây cắm cáp riêng. Đó chưa phải bằng chứng xác thực camera. Không gửi yêu cầu dò địa chỉ hoặc mở luồng video từ quan sát này. Màn hình TFT vẫn có điều kiện thử riêng của phiên bản cũ.

## API nội bộ

Bộ điều phối chạy cục bộ bằng quyền quản trị và chỉ nhận yêu cầu đã xác thực từ dịch vụ. Không công bố cổng cấu hình mạng độc lập. Không ghi yêu cầu có mật khẩu, mã kế hoạch, mã xác nhận, IP, MAC, SSID, serial hay QR vào báo cáo.

| Thao tác | Dữ liệu và kết quả |
|---|---|
| status | Trả profiles, pending và seconds. Trạng thái active dựa trên UUID thực của kết nối. |
| scan | Tên ifname của USB Wi-Fi nếu có nhiều bộ. Trả danh sách networks từ NetworkManager. |
| plan | mode bằng ap hoặc uplink, ifname, ssid, password, remember và share. Kế hoạch tồn tại 90 giây. Mật khẩu AP chỉ trả cho người điều khiển để hiển thị cục bộ. |
| apply | Mã plan của đúng kết nối. Kiểm tra lại cổng, đường truyền và xung đột rồi trả pending, seconds, summary. |
| confirm hoặc rollback | Dùng pending. Chỉ xác nhận khi đã kiểm tra kết nối. |
| stop | mode, ifname, forget kiểu boolean. Chỉ quên khi người dùng yêu cầu rõ. |

Hồ sơ giao cho NetworkManager qua D-Bus. Danh mục /var/lib/pi-connect-net/wifi.json thuộc root chỉ lưu thuộc tính nhận biết và cấu hình không có mật khẩu. Điểm phát và USB Wi-Fi phiên tạm có thể bị ngắt khi chính dịch vụ mạng dừng. Khởi động lại giao diện TFT không dừng dịch vụ mạng. Hãy đánh giá lại nếu hệ thống khác tự thay đổi chính sách định tuyến, tường lửa hoặc đặt cầu mạng.

## Nhận biết USB và tải máy

Các trạng thái detected, driver và blocked lần lượt chỉ việc phát hiện, thấy driver Linux và bị chặn. Cần kiểm tra riêng giao tiếp thực tế. Những nhãn phân loại theo mô tả sản phẩm chỉ là gợi ý. Thiết bị tổng hợp có thể thuộc nhiều nhóm. Hệ thống không tự gắn ổ, chạy dữ liệu trên USB hay gửi dữ liệu tới UART. Thuộc tính self hay bus lấy từ cấu hình USB do thiết bị khai báo, không đo nguồn cấp hiện tại. Cờ sụt áp do kernel hoặc firmware cung cấp nếu có. Giá trị chưa đọc được để trống, không thay bằng kết luận nguồn tốt. Khi thử nhiều thiết bị cần kiểm tra khả năng cấp nguồn cho từng thiết bị và dùng hub có nguồn phù hợp nếu cần.

## Thành phần và kiểm thử

Cần NetworkManager, python3-dbus, dnsmasq-base, iproute2 và quyền thích hợp. Chỉ cần nftables khi bật chia sẻ. Công cụ vcgencmd là tùy chọn. Thử tự động từ thư mục chứa connect và tests.

```sh
/usr/bin/python3 -I -B tests/test_hardware.py
/usr/bin/python3 -I -B tests/test_fieldnet.py
```

Các bài này dùng cây sysfs, gói thông báo và D-Bus mô phỏng. Chưa đổi mạng, chưa cắm thiết bị, chưa xác nhận DHCP, DNS, bảo vệ phiên SSH hoặc phục hồi trên phần cứng. Phải đo riêng khi có máy thật.

Tham khảo chính thức [NetworkManager D-Bus](https://networkmanager.dev/docs/api/latest/gdbus-org.freedesktop.NetworkManager.html), [hồ sơ mạng](https://networkmanager.dev/docs/api/latest/gdbus-org.freedesktop.NetworkManager.Settings.Connection.html), [IPv4](https://networkmanager.dev/docs/api/latest/settings-ipv4.html) và [dnsmasq](https://thekelleys.org.uk/dnsmasq/docs/dnsmasq-man.html).
