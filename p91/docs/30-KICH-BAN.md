# Nghiệm thu 09.1 · 30 tình huống

Chưa có phép thử 09.1 nào trên Pi vật lý trong phiên phát triển. Khi triển khai, tạo một bản kết quả riêng theo bảng này. Ghi PASS, FAIL, PARTIAL, BLOCKED hoặc NOT_RUN theo bằng chứng thực tế, ngày giờ UTC+7, tệp minh chứng và nguyên nhân còn thiếu. Trạng thái mô phỏng nằm ở báo cáo riêng. Không thao tác tệp khách hàng hoặc ngắt kênh quản trị để lấy kết quả.

| STT | Yêu cầu của chủ máy | Điều cần ghi nhận | Phần cứng 09.1 |
|---:|---|---|---|
| 1 | Khởi động Pi có màn hình TFT. | Mốc khung chính, cảm ứng, trở về trang chính | NOT_RUN |
| 2 | Khởi động Pi không có màn hình TFT. | Khởi động lại với cấu hình ảo phù hợp sau ghép, đọc hình trên điện thoại | NOT_RUN |
| 3 | Điều khiển Pi khi chỉ có TFT. | Ngắt điện thoại, kiểm tra menu và công cụ cũ | NOT_RUN |
| 4 | Điều khiển Pi khi chỉ có điện thoại. | Kiểm tra trang được phép và giới hạn trang nhạy cảm | NOT_RUN |
| 5 | Sử dụng đồng thời hai màn hình. | Thao tác đồng thời, ưu tiên cảm ứng tại Pi, không lặp lệnh | NOT_RUN |
| 6 | Ghép đôi lần đầu qua mạng LAN. | Xác thực vân tay, nhập mã, kiểm tra quyền | NOT_RUN |
| 7 | Ghép đôi lần đầu qua Wi-Fi trực tiếp. | Đã bật AP và thử khi Android từ chối Internet | NOT_RUN |
| 8 | Ghép đôi qua USB khi phần cứng hỗ trợ. | Phân biệt USB IP và AOA, kiểm tra yêu cầu cấp quyền | NOT_RUN |
| 9 | Khởi động lại và tự nhận diện điện thoại đã lưu. | Ghi nhớ, tự kết nối và chế độ tạm | NOT_RUN |
| 10 | Thay đổi địa chỉ IP nhưng vẫn nhận diện đúng thiết bị. | Xác minh chứng chỉ sau khi đổi IP, chặn thiết bị có chứng chỉ khác | NOT_RUN |
| 11 | Chuyển đổi USB và Wi-Fi. | Rút cáp lúc xem trạng thái, đếm tác vụ trước và sau | NOT_RUN |
| 12 | Điện thoại kết nối Wi-Fi Pi không có Internet. | Kiểm tra Wi-Fi cục bộ khi dữ liệu di động đang bật | NOT_RUN |
| 13 | Pi phát Wi-Fi và đồng thời thu Internet bằng USB Wi-Fi. | Xác nhận điểm phát còn kết nối, đường ra qua đúng USB Wi-Fi | NOT_RUN |
| 14 | Cắm camera vào Ethernet khi Wi-Fi đang hoạt động. | Ghi carrier, mốc 60 giây, IP gợi ý, biểu tượng, ảnh đầu tiên. Cả tình huống im lặng | NOT_RUN |
| 15 | Rút USB Wi-Fi khi đang xem camera. | Kiểm tra camera còn xem được, trạng thái Internet cập nhật | NOT_RUN |
| 16 | Cắm lại USB Wi-Fi và khôi phục dịch vụ AI. | Xác minh tuyến thực, chẩn đoán tại Pi và trạng thái dịch vụ AI | NOT_RUN |
| 17 | Thử trường hợp mạng bị trùng dải IP. | Không phá đường quản trị. Thử dải trùng trong mạng thử riêng | NOT_RUN |
| 18 | Cắm và rút USB lưu trữ. | Chỉ dùng thiết bị thử, tháo an toàn, kiểm tra sau cắm lại | NOT_RUN |
| 19 | Sao chép tập tin lớn giữa điện thoại và USB. | So sánh SHA-256, byte, tốc độ, dung lượng, ngắt một lần với bản sao | NOT_RUN |
| 20 | Sao chép dữ liệu giữa USB và mạng SMB. | SMB có quyền, SHA-256 hai đầu, đổi kết nối, không công bố dữ liệu | NOT_RUN |
| 21 | Kiểm tra máy in USB và in trang thử nếu có thiết bị. | Hàng đợi, driver, phản hồi và tờ giấy thật | NOT_RUN |
| 22 | Kiểm tra webcam, Serial và các thiết bị USB có sẵn. | Ghi loại, cổng, driver và kết quả riêng từng thiết bị | NOT_RUN |
| 23 | Thử điều khiển AI bằng văn bản. | Thử cục bộ. Chỉ gọi GPT khi có đồng ý và dịch vụ sẵn sàng | NOT_RUN |
| 24 | Thử điều khiển AI bằng giọng nói tiếng Việt. | Quyền nhận giọng, lời nhận được, đọc lại, trạng thái ngoại tuyến | NOT_RUN |
| 25 | Ngắt điện thoại khi Pi đang thực hiện tác vụ nền. | Tệp nguồn và đích đều ở Pi hoặc mạng, không phụ thuộc nguồn điện thoại | NOT_RUN |
| 26 | Kết nối lại và khôi phục trạng thái chính xác. | Cùng mã tác vụ, tiến độ, trạng thái cuối và ảnh hưởng dữ liệu | NOT_RUN |
| 27 | Kiểm tra thiết bị chưa ghép đôi không thể điều khiển Pi. | Thử yêu cầu vô hại khi chưa ghép và khi chỉ có quyền xem | NOT_RUN |
| 28 | Kiểm tra việc thu hồi quyền thiết bị đã ghép đôi. | Thu hồi tại TFT, kiểm tra phiên cũ bị từ chối | NOT_RUN |
| 29 | Kiểm tra toàn bộ các chức năng cũ sau khi nâng cấp. | Kiểm tra riêng chuột, phím dây và không dây, LAN, IP, ứng dụng, đèn, ảnh động và AI | NOT_RUN |
| 30 | Chạy thử liên tục tối thiểu 30 phút với nhiều chức năng đồng thời, ghi nhận CPU, RAM, nhiệt độ, độ trễ video, tình trạng nguồn và số lần mất kết nối khi có phần cứng thực tế. | Tối thiểu 1.800 giây có tải đồng thời. Đo riêng video và số lần đứt kết nối, quan sát thụ động một mình chưa đủ. | NOT_RUN |
