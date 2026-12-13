> Pi 3 B+ đã cài Bản 02 và hiệu chuẩn cảm ứng. Khi cập nhật lên 03, giữ nguyên dịch vụ và tệp /etc/default/pi3ui. Hướng dẫn dưới đây chỉ dành cho cài mới.

# Tự chạy giao diện trên Pi 3

Chạy các lệnh bên dưới từ thư mục gốc của gói. Cài ứng dụng vào `/opt/pi3ui/pi-ui` và thử đúng chế độ màn hình trước. Khi chưa thêm `--apply`, hai công cụ Python chỉ liệt kê các thay đổi dự kiến. Không công cụ nào tự khởi động lại Pi hoặc khởi động dịch vụ ngay. Chỉ chạy bằng quyền quản trị từ bản mã đã kiểm tra, trên Pi đích.

## Trình tự khởi động

`pi3ui.service` bắt đầu sau khi gắn hệ thống tệp cục bộ và xử lý danh sách mô-đun khởi động. Giao diện không chờ mạng. Nếu thiết bị chưa xuất hiện và ứng dụng thoát lỗi, systemd thử lại sau ba giây. Phần mềm không thể vẽ trong giai đoạn firmware của Pi và trước khi Linux cấp được quyền truy cập màn hình.

`pi3ui-ready.service` tạo mốc `/run/pi3ui-boot-ready` sau khi systemd đạt `multi-user.target`. Dịch vụ có `DefaultDependencies=no` để đích không tự thêm quan hệ chờ ngược lại. Mốc này biểu thị hệ thống đã tới chế độ đa người dùng, không bảo đảm tất cả dịch vụ mạng hoặc màn hình desktop đã sẵn sàng. Mốc vẫn còn khi chỉ khởi động lại giao diện. Raspberry Pi OS tạo lại /run mỗi lần khởi động máy.

## Cài dịch vụ

Với TFT ILI9488 điều khiển trực tiếp qua SPI, kiểm tra dự kiến rồi mới áp dụng. Giữ PWM cho jack 3,5 mm. Xem [PI-LED.md](../PI-LED.md).

```sh
python3 -B boot/install-boot.py --spi-ili9488
sudo python3 -B boot/install-boot.py --spi-ili9488 --apply
```

Nếu Linux đã quản lý LCD và cảm ứng, chọn riêng phương án framebuffer. Thay đường dẫn ví dụ bằng thiết bị đã xác minh, dành riêng cho giao diện. Tránh sử dụng cùng màn hình mà desktop hoặc trình ghi framebuffer khác đang điều khiển.

```sh
python3 -B boot/install-boot.py --fb /dev/fb1 --touch /dev/input/event2
sudo python3 -B boot/install-boot.py --fb /dev/fb1 --touch /dev/input/event2 --apply
```

Công cụ ghi các unit trong `/etc/systemd/system/` và tham số trong `/etc/default/pi3ui`. Sau khi bật dịch vụ, muốn chạy thử ngay trên máy đã đạt multi-user thì dùng các lệnh sau.

```sh
sudo systemctl start pi3ui-ready.service pi3ui.service
systemctl status pi3ui.service pi3ui-ready.service
journalctl -b -u pi3ui.service -u pi3ui-ready.service
```

## Giảm thông báo khởi động nếu cần

```sh
python3 -B boot/quiet-boot.py --spi
sudo python3 -B boot/quiet-boot.py --spi --apply
```

Bỏ `--spi` nếu chỉ cần giảm thông báo. Tham số này thêm `dtparam=spi=on` nếu cần. Giữ PWM cho jack 3,5 mm. Xem [PI-LED.md](../PI-LED.md).

Công cụ thêm các tham số còn thiếu gồm `quiet`, `logo.nologo`, `loglevel=3`, `systemd.show_status=false` và `disable_splash=1`. Nó giữ dòng lệnh nhân Linux một dòng, giữ console, root, mạng và SSH. Tham số hiện có, Plymouth, console đăng nhập và thông báo lỗi nghiêm trọng vẫn có thể xuất hiện. Cấu hình boot chỉ có hiệu lực sau khi người quản trị chủ động khởi động lại máy.

## Hoàn nguyên

Mỗi lần có thay đổi, công cụ in thư mục sao lưu trong `/var/backups/pi3ui/`. Dùng đúng đường dẫn thực tế thay cho ví dụ bên dưới. Thử lệnh khôi phục không có `--apply` trước. Công cụ từ chối ghi đè nếu nội dung đã được chỉnh thêm sau lần cài. Nếu lần cài đã thay thế một dịch vụ tồn tại từ trước, ghi lại trạng thái kích hoạt trước đó để bật lại theo đúng trạng thái cũ.

```sh
sudo systemctl disable --now pi3ui.service pi3ui-ready.service
sudo python3 -B boot/install-boot.py --restore /var/backups/pi3ui/service-EXAMPLE --apply
sudo python3 -B boot/quiet-boot.py --restore /var/backups/pi3ui/boot-EXAMPLE --apply
```

Bỏ qua dòng khôi phục nếu chưa từng áp dụng bước đó. Các bản sao lưu chỉ bao gồm tệp đã sửa. Giữ riêng chương trình và dữ liệu người dùng. Thử ngoại tuyến bằng `sh boot/test-boot.sh` trên Linux. Phép thử dùng thư mục tạm và thay đường dẫn thực thi bằng /usr/bin/true khi xác minh đồ thị unit cục bộ.

[Tài liệu systemd về phụ thuộc mục tiêu](https://www.freedesktop.org/software/systemd/man/latest/systemd.target.html) · [Tùy chọn khởi động Raspberry Pi](https://www.raspberrypi.com/documentation/computers/config_txt.html)
