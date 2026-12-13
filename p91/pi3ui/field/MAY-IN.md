# Máy in và máy photocopy

Vào **Ứng dụng → Sau → Máy in**. Để máy in được cấp nguồn. Có thể mở menu trước rồi mới cắm dây. Pi kiểm tra kết nối khi trang đang mở. **Trước** và **Sau** chọn thiết bị nếu có nhiều máy. **Quét máy in** bắt đầu lại từ máy đầu tiên. **Chọn cổng** tách USB và LAN.

## USB

- Cắm cáp dữ liệu vào Pi. Pi đọc thông tin USB và IEEE 1284 nếu có, ưu tiên nhận dạng Canon. Với máy truyền thống có usblp, Pi đọc cờ trạng thái tại /dev/usb/lpN. Quyền nhóm lp được cấp cho dịch vụ pi3field. Nếu cổng bận, Pi giữ nguyên tác vụ đang chạy.
- Kết quả cơ bản có thể gồm hết giấy, được chọn hay ngoại tuyến và lỗi chung. Một số máy luôn trả cờ mặc định. Dòng chưa thấy cờ lỗi chưa xác nhận chất lượng in. Máy dùng giao thức riêng như một số Canon CAPT có thể chỉ nhận tên và cần cửa sổ trạng thái chính hãng.
- Máy hỗ trợ IPP qua USB cần dịch vụ ipp-usb nội bộ. Pi kiểm tra thiết bị vật lý tương thích, thông báo cục bộ, dịch vụ đang chạy và cổng IPv4 loopback thuộc root trước khi dùng. Khi chưa đối chiếu được, giao diện dùng nhận dạng USB cơ bản. Vào **Qua USB** để theo dõi riêng. Sau mỗi lượt, chờ khoảng 4 giây trước khi đọc lại.

## LAN

- Cắm Ethernet, mở mục Máy in. Pi đọc thông báo DNS-SD của các dịch vụ máy in, chỉ chọn địa chỉ IPv4 LAN hợp lệ trên eth0 hoặc thiết bị USB qua loopback. Chế độ tổng hợp chờ khoảng 8 giây giữa các lượt, kiểm tra sớm khi nhận thấy sự thay đổi cáp hoặc danh sách USB. Kết quả cùng IP LAN được gộp. Với máy chủ in nhiều hàng đợi, có thể chỉ thấy một đại diện.
- Với máy không hiện tên, tra IP trên bảng điều khiển hoặc trang cấu hình mạng của máy rồi vào **Chọn cổng → Qua LAN**. Nhập IP, nhấn **Xem qua LAN**. Khi dùng một dây duy nhất giữa Pi và máy có IP tĩnh riêng, chọn **Nối thẳng** và đọc xác nhận.
- IPP dùng Get-Printer-Attributes. Nhập IP thủ công dùng TCP 631 và đường dẫn /ipp/print, sau HTTP 404 mới thử /ipp. Với thông báo IPPS, cần chứng chỉ tin cậy đúng IP máy. Máy photo cần có mô-đun in mạng và dịch vụ phù hợp. Cổng in thô hoặc LPD có thể giúp tìm thấy thiết bị, nhưng riêng tên dịch vụ chưa cho biết tình trạng giấy hoặc mực.
- Chỉ hiển thị những gì thiết bị cung cấp. Ưu tiên lý do dừng, kẹt giấy, khay trống, mở nắp, thiếu vật tư, mực thải, cụm sấy, mã hỗ trợ do máy trả về khi nhận dạng được. Xem bảng điều khiển tại máy nếu chi tiết bị giới hạn. Sai IP, mất cáp và thiếu quyền là các lỗi kết nối riêng.

## Bộ trình điều khiển

`tools/print-drivers.py` lập kế hoạch từ kho đúng hệ điều hành, cài theo khả năng hỗ trợ và kiểm kê các mục driver trong CUPS. Nhóm dự kiến gồm CUPS, IPP, Avahi, Gutenprint, HPLIP qua hpcups, PostScript HP, Brother brlaser, Fuji Xerox, splix, Epson, foo2zjs và cơ sở mô tả PPD khi có. Không ép cài gói x86, ARM64 hoặc driver hãng chưa được xác minh cho armhf. Mỗi ID trong CUPS không tương ứng duy nhất với một model máy thực.

Kết nối tự động trong ứng dụng chỉ đọc trạng thái. Không tạo hàng đợi in vĩnh viễn, gửi trang thử, xóa lệnh in, khởi động lại máy in hoặc đổi cấu hình máy. Kiểm tra chất lượng bản in và các mã độc quyền cần thực hiện riêng theo từng model.

Thông số tham khảo có tại [USB Printer Class](https://www.usb.org/sites/default/files/usbprint11a021811.pdf), [RFC 8011](https://www.rfc-editor.org/rfc/rfc8011.html), [OpenPrinting ipp-usb](https://github.com/OpenPrinting/ipp-usb) và [Canon CAPT](https://vn.canon/vi/support/0100459601).
