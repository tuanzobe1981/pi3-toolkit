# Màn hình TFT và cảm ứng

Dùng BCM12, chân vật lý 32, theo dây điều khiển đèn trên máy hiện tại. Dịch vụ pi3ui-backlight là chủ duy nhất của đường GPIO trên gpiochip0. Khi bật, giữ mức cao. Khi hết giờ, hạ mức thấp và gửi một khung đen. Khi đã có khung mới lúc đánh thức, bật đèn và chặn lần chạm đầu. Mức sáng trung gian dùng phần mềm. Giữ PWM cho âm thanh analog. Không chuyển dây hoặc đấu tải đèn trực tiếp vào GPIO.

Bản 06 giữ ILI9488 SPI, XPT2046, cảm ứng ngang, tham số hiệu chuẩn và tốc độ đã lưu. Mức 4 MHz dành cho khởi động và cứu hộ. Cài đặt hiển thị 10, 12, 14, 16, 18 và 20 MHz. Tần số SPI không phải số khung hình mỗi giây. Khi tăng tốc độ, thử từng bước và xác nhận nếu ảnh đúng. Quá 15 giây sẽ tự trở về lựa chọn trước.

Dịch vụ đèn gắn với vòng đời pi3ui. Tránh khởi động lại dịch vụ đèn riêng. Dùng bộ cài Bản 06 để sao lưu, đổi phiên bản và kiểm tra.
