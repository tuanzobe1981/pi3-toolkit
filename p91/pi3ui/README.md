# Pi 3B+ • Máy công cụ • Bản 08.4

Giao diện tiếng Việt trên TFT cảm ứng ngang 480 × 320. Sau hoạt ảnh, máy hiện ảnh nền, tên và sóng Wi-Fi, biểu tượng LAN khi đã có liên kết vật lý, giờ góc phải và nút **Ứng dụng**. Biểu tượng LAN vẫn có thể sáng khi chưa có địa chỉ IP hoặc chưa ra Internet.

Có ba trang. Trang thứ ba có Thư mục mạng, Web, Lịch âm dương và Máy tính cầm tay. Nút Terminal nằm ở giữa hàng dưới. Chạm **Trước** hoặc **Sau** để đổi trang, biểu tượng nhà để về ảnh nền. Hai trang đầu có sáu ô mỗi trang. Trang thứ ba có bốn ô lớn. Dữ liệu trong ảnh minh họa và bản xem thử chỉ dùng để duyệt bố cục.

## Trợ lý AI không cần nhập câu hỏi

Chạm **AI** ở góc trên bên phải trong ứng dụng. Pi đọc trạng thái màn hình và bắt đầu chẩn đoán. Chạm lại **AI** hoặc chạm **Hủy** để đóng và ngắt lượt đang chờ. Nếu yêu cầu đã tới OpenAI thì vẫn có thể phát sinh phí. Để chỉ phân tích trên Pi, vào nút **AI** ở thanh menu ứng dụng và chọn **Ngoại tuyến** trước khi mở trợ lý. Với khóa sẵn sàng và chưa lưu lựa chọn, dịch vụ chọn `gpt-4.1-mini`. Bản này chỉ dùng GPT của OpenAI.

![Các tình huống AI trên trang Màn hình](previews/assist-02-choices.png)

1. Chọn tình huống rồi chạm **Đồng ý**. Ví dụ, khi máy in báo kẹt giấy, Pi gợi ý **Kẹt giấy**. Khi đang xem camera, Pi gợi ý **Camera mất hình?**. **Đọc màn hình** trình bày các trường được hỗ trợ ngay trên máy. Một số giá trị như IP chỉ hiển thị cục bộ.
2. Nội dung hiện dần theo từng chữ. Chạm đoạn văn để hiện ngay trang đó, chạm **Sau** để đọc tiếp. **Gợi ý khác** cho phép đổi hướng và chọn thêm phép kiểm tra. GPT có thể ưu tiên hai hướng phù hợp cho lượt kế tiếp. Khi mất mạng, Pi vẫn còn các gợi ý và số đo cục bộ.
3. Nếu có mục sửa, đọc giá trị cũ và mới, sau đó chạm **Đồng ý sửa**. **Hoàn tác** áp dụng cho thay đổi cuối trong cửa sổ trợ lý đang mở. Chạm nút AI sau khi đã sửa sẽ đóng trợ lý và giữ thay đổi đã duyệt. Giá trị nguồn thay đổi giữa lúc duyệt và ghi sẽ khiến đề xuất bị từ chối.
4. Trước khi thử quy tắc do GPT viết, đọc biểu thức và lời khuyên trên tất cả các trang rồi mới chạm **Đồng ý thử quy tắc**. Biểu thức chỉ có thể chọn lời khuyên dựa trên chỉ số. Việc dùng lại cần xác minh của quản trị viên. Mã quy tắc được ghi cùng kết quả để duyệt và hoàn tác. Xem [dịch vụ AI](ai/AI-INSTALL.md) và [kỹ năng](ai/SKILLS.md).

| Màn hình | Tác dụng của đề xuất đã duyệt |
| --- | --- |
| Cài đặt, Màn hình | Đổi độ sáng về 70% hoặc 85% nếu đang ở 70%. Giữ hẹn tắt hiện tại. |
| Âm thanh | Bật loa ở mức 30%. Pi không phát âm thử trong thao tác này. |
| Camera IP | Khi đang sửa IPv4, điền địa chỉ gợi ý từ hồ sơ đang dùng hoặc theo hãng nếu có. Địa chỉ gợi ý chưa xác minh được camera thực tế. |
| Máy in, Máy chấm công | Có thể điền lại địa chỉ hoặc cổng đã biết vào ô đang mở. **Xong** xác nhận bản nháp. Điền trường không phát sinh kết nối. |
| Quản lý tệp → Đổi tên | Gợi ý tên theo loại tệp và số thứ tự, giữ phần mở rộng và kiểm tra trùng trên trang. Chỉ **Lưu tên** trong ứng dụng mới yêu cầu đổi tên trên ổ. |

Đây là giao diện dựa trên cấu trúc màn hình. Dữ liệu chuyển đến mô hình gồm loại công cụ, tình huống, mã trạng thái và các số đo cho phép. Ảnh chụp màn hình, video, địa chỉ, mã ghép, mật khẩu, tệp cá nhân và dữ liệu chấm công được giữ ngoài yêu cầu. Các ô nhạy cảm chỉ báo loại ô. Phần ghi dựa trên thao tác đã lập trình trong `ai-fields.h`. Không có trình chạy lệnh hệ thống từ phản hồi GPT.

Bản HTML dùng số liệu mẫu và ba lựa chọn rút gọn cho mỗi tình huống. Giao diện TFT chạy trực tiếp trên Pi có tối đa sáu lựa chọn. Xem ảnh xuất từ bộ thử [xem trước](previews/assist-03-edit.png), [hoàn tác](previews/assist-04-undo.png), [gợi ý tiếp](previews/assist-05-next.png) và [điền IP](previews/assist-07-camera.png). Khóa cá nhân đặt riêng ngoài mã nguồn, được nạp bằng lệnh trong bộ hướng dẫn. Khi chuyển gói cho người khác, chỉ gửi phần dùng chung.

## Cắm thiết bị để kiểm tra

Từ màn hình chính hoặc một trong ba trang ứng dụng, cắm thiết bị vào Pi. Khi có tín hiệu cắm mới, Pi hiện **Phát hiện thiết bị** và **Đang quét thiết bị…**. Thời gian đếm ngược là 60 giây, lấy từ đồng hồ đơn điệu. Nếu đi vào một ứng dụng khác, lượt chờ hiện hành sẽ bị hủy. Rút thiết bị trong khi chờ sẽ hủy kết quả cũ khi hệ điều hành ghi nhận sự kiện. Cắm lại sẽ tạo lượt mới.

| Tín hiệu sau 60 giây | Kết quả trên Pi |
| --- | --- |
| Một máy in USB lớp 07 hoặc Canon lớp FF có VID và thông tin dòng máy phù hợp | Mở ứng dụng Máy in ở chế độ USB. Đọc trạng thái khi máy và dịch vụ hỗ trợ. |
| USB dữ liệu, ổ SSD/HDD qua USB hoặc đầu đọc thẻ | Trang USB dữ liệu hiển thị model, driver, tốc độ USB và dung lượng khi có đúng một ổ đọc được. Không tự gắn hệ thống tệp. |
| USB Wi-Fi, USB Ethernet | Trang kiểm tra bộ chuyển mạng hiển thị driver và tên giao diện nếu Linux đã tạo. Giữ nguyên Wi-Fi, LAN và SSH. |
| Webcam, âm thanh, bàn phím, chuột, HID, Bluetooth, USB nối tiếp | Mở trang thông tin theo lớp USB hoặc driver. Không tự ghi âm, mở camera, nhập phím hay gửi lệnh. |
| Thiết bị đa chức năng hoặc điện thoại | Có thể hiện USB đa chức năng. Chỉ gắn nhãn điện thoại khi có bằng chứng tương ứng từ driver. |
| Một thiết bị LAN có hồ sơ được nhận diện | Chuyển đến Camera IP, Máy in hoặc Máy chấm công theo hồ sơ bên dưới. |
| Không xác định được thiết bị, nhiều thiết bị hoặc thiếu dữ liệu | Hiện **Không nhận dạng được thiết bị** kèm nguyên nhân. Khi nhiều thiết bị cùng xuất hiện, tự kết nối bị chặn. |

Nút **Kiểm tra lại** trên trang USB bắt đầu lượt mới. USB được nhận dạng qua thông tin mà Linux cung cấp, gồm cổng, mã hãng và sản phẩm, giao diện, driver và tốc độ liên kết. Tốc độ này khác tốc độ đọc ghi. Nếu thiết bị không có driver hoặc không công bố đúng lớp, một số thông số có thể trống. Pi chỉ đọc thông tin hệ thống. Hub và bộ chuyển LAN tích hợp của Pi không được dùng làm sự kiện cắm mới. Cổng USB không cung cấp thông tin của tệp cá nhân cho bộ nhận dạng.

## Giao diện 08.4 và thiết bị nhập

Chuột USB tương thích được nhận qua evdev trong khi giao diện đang chạy. Di chuyển để điều khiển mũi tên. Nhấp trái để chọn, nhấn giữ để kéo và thả để kết thúc. Một lần bấm khi màn hình đang nghỉ chỉ đánh thức màn hình. Nếu chạm trực tiếp, cảm ứng được ưu tiên. Rút chuột sẽ hủy lần nhấn chưa kết thúc.

Nhãn Dùng LAN hoặc Dùng Wi-Fi trên màn hình chính, trang Cáp LAN và Kiểm tra Wi-Fi phản ánh tuyến IPv4 do dịch vụ pi3net kiểm tra trên Pi. Biểu tượng cáp báo liên kết vật lý. Khi chưa có dữ liệu mới, không dựa vào biểu tượng cáp để suy ra tuyến đang dùng. Chuẩn bị, triển khai và lấy báo cáo theo tệp 00 của gói 08.4.

## Nhận dạng LAN và IP Scanner

**IP Scanner** ở trên cùng, cạnh nút nhà trên cả ba trang. Pi đọc IPv4, mặt nạ mạng và bảng thiết bị lân cận của Linux trên eth0 và wlan0. Dải mạng được tính riêng cho từng giao diện. Danh sách giới hạn 256 mục mỗi giao diện, cập nhật 5 giây một lần khi mở. Chạm một dòng để xem IP, MAC và thông tin đã biết.

Khi mở danh sách, Pi cũng nhận bản tin DNS-SD từ Avahi trên mạng cục bộ. Nút Dừng kết thúc lượt nhận 60 giây. Quét lại mở lượt mới. Chạm số IP để xem nguồn ARP, mDNS, SSDP và DHCP. Khi chọn thiết bị, Pi có thể tra hãng qua danh mục MAC cục bộ. Các mục có nguồn mDNS chỉ hiển thị tên máy hợp lệ và thông tin tự giới thiệu. IP trùng được gộp theo giao diện, MAC từ hệ điều hành được ưu tiên. Bản tin quảng bá không tự kích hoạt thao tác trên thiết bị. Chỉ có các thông báo dịch vụ mà Pi nhận được, những máy không tự giới thiệu hoặc bị thiết bị mạng cách ly vẫn có thể vắng mặt.

Đọc thêm các bản ghi chưa hết hạn trong tệp dnsmasq cục bộ của NetworkManager nếu Pi đang cấp địa chỉ. Nếu đã đồng bộ danh sách từ DHCP được quản lý, có thể dùng tệp riêng tại /var/lib/pi3ui/dhcp-eth0.leases hoặc dhcp-wlan0.leases ở cùng thư mục. Định dạng mỗi dòng là thời điểm hết hạn Unix, MAC, IPv4, tên máy và mã khách, cách nhau bằng khoảng trắng. Tệp cần thuộc root, chỉ chủ sở hữu được ghi, tối đa 128 KiB và vừa cập nhật trong vòng 10 phút. Không tự đăng nhập router. Không đưa dữ liệu thật lên Drive.

Tên, hãng, loại thiết bị, hệ điều hành và các dịch vụ như SSH, RDP, SMB, HTTP được ghép theo MAC với [hồ sơ quản trị](tools/INVENTORY.md). Ngày trên màn hình là ngày ghi hồ sơ. Một dòng trong bộ nhớ ARP có thể đã cũ. Pi có thể nhận ra gateway từ bảng định tuyến. Thiết bị chưa liên lạc với Pi có thể vắng mặt. Không có thao tác dò toàn bộ IP hoặc thử tuần tự các cổng. Tên dịch vụ trong hồ sơ chưa chứng minh dịch vụ đang chạy.

Nhận dạng cáp riêng dựa trên biến đổi tín hiệu eth0. Cáp đang cắm lúc giao diện khởi động được coi là mạng có sẵn. Khi cắm mới, Pi cần IPv4 riêng cùng mạng, không có gateway trên eth0, một thiết bị nhất quán và một lần Linux đã xác nhận liên lạc trong lượt kiểm tra. Pi kiểm tra lại địa chỉ và MAC trước khi chuyển ứng dụng. Một switch im lặng có thể trông giống đường nối riêng. MAC dùng để ghép hồ sơ, không chứng minh danh tính mật mã. Chỉ sử dụng với các thiết bị và đường nối tin cậy.

- Máy chấm công đã biết cổng trong hồ sơ được chuyển sang phép kiểm tra TCP tại đúng cổng đó. Nếu chưa biết cổng, Pi mở biểu mẫu đã điền IP.
- Máy in có hồ sơ IPP 631 được đọc trạng thái. Nếu thiếu cấu hình, Pi mở biểu mẫu máy in. Ứng dụng Máy in còn có tìm kiếm thông báo IPP và IPPS do máy công bố.
- Camera đúng hồ sơ được đối chiếu số hồ sơ và địa chỉ trước khi yêu cầu hình. Nếu thiếu thông tin, Pi mở biểu mẫu hoặc lựa chọn hãng. Mật khẩu camera không đặt trong CSV.
- Thiết bị chỉ có IP tĩnh, không trao đổi dữ liệu với Pi hoặc đường nối không có DHCP có thể cần dùng **Nối thẳng** trong ứng dụng. Không tự thay IP của Pi.

## Màn hình và ảnh động

- Chỉ hẹn tắt khi ở **màn hình chính đang rảnh**. Khi vào menu, ứng dụng, trang USB hoặc quét 60 giây, Pi giữ màn hình sáng. Mỗi lần về màn hình chính hoặc kết thúc quét, bộ đếm bắt đầu lại. Màn hình nhập Wi-Fi vẫn xóa dữ liệu tạm sau 90 giây không hoạt động. Các phiên riêng có thể tự hết hạn độc lập.
- Giữ nút để thấy hiệu ứng lún kèm viền sáng. Thả tay trong ô để mở một lần. Kéo ra ngoài ô để hủy.
- Nền QT có hiệu ứng sáng viền 6 giây. Tại **Thư viện ảnh → Ảnh động**, chọn Biển chiều, Suối rừng hoặc Cực quang. Chạm ảnh để phóng to. Chạm lại để thu nhỏ. Nút **Đặt làm hình nền** ghi lựa chọn vào tệp riêng và trở về trang chính. **Nền mặc định** khôi phục QT. Ảnh động tích hợp sẵn có 40 khung hình trong 8 giây, khung hình có thể được bỏ qua theo tốc độ SPI. Mục ảnh cá nhân tiếp tục dùng ảnh tĩnh.
- Mã dựng cảnh trong `nature/`. Dữ liệu nằm sẵn trong `assets/nature.raw`, không cần dựng lại trên Pi. Tệp WebP ngoài thư mục mã dùng để xem trên điện thoại.

## Trang 1

| Vị trí | Mục | Thao tác chính |
| --- | --- | --- |
| Trên trái | Cáp LAN | Xem liên kết, tốc độ thương lượng, song công, IPv4, gateway, DNS và xác minh Internet. **Chi tiết** có MAC, mặt nạ, cách cấp IP nếu biết, lưu lượng và bộ đếm lỗi. **Đo tốc độ** đo tải xuống và tải lên. |
| Trên giữa | Wi-Fi | Đọc tên mạng, cường độ tín hiệu, tần số, IPv4 và trạng thái mạng. **Đổi Wi-Fi** mở cấu hình sẵn có. Chọn mạng trên Pi hoặc quét QR từ điện thoại. |
| Trên phải | Camera IP | Nút Hikvision, Dahua, AXIS, hồ sơ riêng. Nhập đúng IP, tài khoản có quyền xem. Chạm ảnh để phóng lớn khi chỉnh góc. Xem [hướng dẫn](field/CAMERA.md). |
| Dưới trái | Máy tính | Đọc báo cáo Windows tải vào Chung, gồm CPU, RAM, ổ hệ thống và số kết nối. Xem [cách xuất](field/COMPUTER.md). |
| Dưới giữa | Quản lý tệp | Mở thư mục, tải lên, sao chép, di chuyển, đổi tên, xóa có xác nhận. Giữ các thư mục và tệp cũ trên thẻ. |
| Dưới phải | Thư viện ảnh | Ảnh ở Chung hoặc Hình ảnh. Chạm để xem toàn màn hình, đặt làm nền hoặc khôi phục nền mặc định. |

## Trang 2

| Vị trí | Mục | Thao tác chính |
| --- | --- | --- |
| Trên trái | Hệ thống | CPU, RAM, nhiệt độ, dung lượng thẻ, địa chỉ IP và thời gian đã chạy của Pi. |
| Trên giữa | Thử jack | Bật, tắt, chỉnh âm lượng hiệu dụng và phát hai âm ngắn qua Headphones 3,5 mm khi bấm thử. Bắt đầu ở âm lượng thấp. |
| Trên phải | Cài đặt | Đổi Wi-Fi, xem mạng đã lưu và công tắc tự nối. **Màn hình** có độ sáng, hẹn tắt, thử tốc độ SPI 10–20 MHz, xác nhận hoặc tự trở lại cấu hình cũ. **Âm thanh** mở kiểm tra jack. |
| Dưới trái | Tải tệp lên | Trang nhận trên Pi trong mạng nội bộ, có QR, mã ghép và nút đóng. [Chi tiết](media/README.md). |
| Dưới giữa | Máy in | Tự tìm, **Quét máy in**, duyệt từng thiết bị. **Chọn cổng** để chỉ dùng USB hoặc nhập IP qua LAN. Hiển thị thông báo thực của máy in và máy photocopy hỗ trợ. [Chi tiết](field/MAY-IN.md). |
| Dưới phải | Máy chấm công | Nhập IP của thiết bị. Bỏ trống cổng để đo ping hoặc nhập đúng một cổng TCP đã cấu hình. Có chế độ cáp nối trực tiếp và **Làm mới**. |

## Các phép đo có ý nghĩa gì?

- Tại mục LAN hoặc Wi-Fi, phép kiểm tra dùng đúng giao diện đã chọn. Pi đọc thông tin IP cục bộ, thử ping gateway, hỏi DNS của giao diện và thử kết nối TLS tới 1.1.1.1. Mỗi lần nhấn đo tốc độ dùng khoảng 8 MiB dữ liệu thử qua speed.cloudflare.com, gồm 6 MiB nhận và 2 MiB gửi. Tốc độ ước lượng còn phụ thuộc máy chủ, tuyến mạng và tải Pi. Mỗi phép đo chỉ dùng IPv4. DNS hoặc HTTPS bị chặn có thể cho kết quả chưa xác minh.
- **Có liên kết** nghĩa là đầu bên kia đã thương lượng được mạng Ethernet. Nếu cắm vào dây rời, thiếu nguồn bên kia hoặc thiết bị chưa sẵn sàng, Pi không thể phân biệt mọi nguyên nhân. Cần máy đo cáp riêng để xác định thứ tự từng lõi, chập, đứt hoặc khoảng cách lỗi.
- Muốn dùng điện thoại để cấu hình Wi-Fi, vào mục Wi-Fi và chọn quét mã. Khi Pi phát mạng riêng, quét mã để vào mạng đó rồi mở http://192.168.4.1. Việc chuyển Wi-Fi có thể tạm ngắt đường hầm SSH đang đi trên Wi-Fi. Màn hình chính luôn giữ ảnh nền.
- Camera, máy in và máy chấm công có nút **Nối thẳng**. Chỉ xác nhận khi một dây nối riêng Pi và đúng thiết bị đã cấp nguồn, biết IP tĩnh riêng của thiết bị và phù hợp mạng /24. Nếu eth0 chưa có IPv4 toàn cục và chưa có tuyến mặc định, Pi thử thêm địa chỉ cùng mạng có đuôi .250 hoặc .249. Địa chỉ tạm hết hạn sau 18 giây nếu không được gia hạn. Trở ra để kết thúc phiên. Với switch hoặc LAN chung hãy dùng nút kiểm tra LAN thông thường. Pi không cấp nguồn PoE.
- Máy chấm công hiển thị IP hai đầu, số lần trả lời trong ba lần ping và thời gian trung bình của gói đã phản hồi. Nếu có cổng TCP, Pi thử thiết lập kết nối rồi đóng. Có máy từ chối ping nhưng vẫn trả lời TCP. Kết quả chỉ xác nhận đường truyền. Không đăng nhập, đổi giờ, đồng bộ công, đọc dấu vân tay, khuôn mặt, tên hay lịch sử ra vào.
- Tắt màn hình chỉ tắt đèn nền và làm đen hình. Pi, cảm ứng, Wi-Fi và SSH tiếp tục hoạt động. Thử chạm lần đầu để bật lại rồi nhấc tay trước khi chọn. Mục Màn hình có 30 giây, 1 phút, 2 phút, 5 phút và Luôn bật. Xem [chân đèn](PI-LED.md).

## Triển khai và kiểm thử

Dùng **00-LENH-CODEX-PI3-08.txt** đi cùng ZIP. Bản 08 dùng đúng Pi 3B+ đang chạy bản 06 đã xác nhận. Bộ cập nhật `tools/update-pi08.py` thay tệp giao diện đã biên dịch sau kiểm tra mã băm và tạo bản sao lưu. Giữ các dịch vụ nền của bản 06. Không cần chỉnh Wi-Fi, SSH, overlay, cấu hình khởi động hoặc dữ liệu cũ.

Biên dịch bằng `sh build.sh native` trong thư mục pi3ui đã giải nén, sau đó chạy `sh tools/test-all.sh`. Các nhóm kiểm tra dùng dữ liệu mô phỏng. Bước kiểm tra Wi-Fi bằng systemd cần NetworkManager trên Pi. Xem **KET-QUA.txt** để biết phạm vi đã xác minh.

Bộ lọc in [Canon CAPT](drivers/capt/README.md) và bộ chuyển [BJNP](drivers/bjnp/README.txt) được tách khỏi ứng dụng. Xem [đối chiếu 48 mã](checks/CANON-48.txt). Cài gói không tạo hàng đợi và không tự gửi lệnh in. Danh sách thiết bị LAN riêng và tài khoản camera không được đóng gói.
