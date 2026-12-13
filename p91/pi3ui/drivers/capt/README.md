# Canon CAPT qua USB cho Pi 3B+

Gói thử nghiệm này bổ sung bộ lọc CUPS và hai tệp mô tả máy in. Chỉ dùng với Raspberry Pi 3B+ chạy hệ điều hành armhf 32 bit Trixie, nhân ARMv8-A, CUPS 2.x và kết nối USB hai chiều. Không có driver chính hãng hoặc dịch vụ ccpd. Cài gói chưa tạo hàng đợi, chưa đặt máy mặc định và chưa in.

| Chuỗi MDL thiết bị trả về | Tệp PPD trong /usr/share/ppd/pi3-capt | Phạm vi |
|---|---|---|
| LBP2900 | CanonLBP-2900-3000.ppd | Có trong mã nguồn và mô phỏng |
| LBP3000 | CanonLBP-2900-3000.ppd | Nhánh thử nghiệm của dự án gốc |
| LBP3010/LBP3018/LBP3050 | CanonLBP-3010-3018-3050.ppd | Cần chuỗi MDL ghép khớp nguyên văn |

Gói này chưa có kết quả in thật. Trình điều khiển cần máy trả đúng mã model và kênh phản hồi của CUPS USB. Một số cấu hình USB có thể chờ phản hồi lâu. Trạng thái thiết bị trong ứng dụng do phần chẩn đoán đọc riêng. Không áp dụng các PPD này cho máy in IPP, máy photocopy hoặc các dòng Canon khác.

## Kiểm tra trước khi cài

Kiểm tra mã băm gói bàn giao từ kênh độc lập trước. Giữ nguyên mã nguồn, giấy phép và bản vá đi kèm khi chuyển giao. Dùng tài khoản thường tại thư mục này. Kiểm tra đúng Pi, nguồn ổn định, đủ dung lượng và hàng đợi không hoạt động.

```sh
sha256sum -c SHA256SUMS
deb=./pi3-capt-filter_0.1.4.1-1pi3_armhf.deb
dpkg --print-architecture
cat /proc/device-tree/model
cat /etc/os-release
dpkg-query -W cups cups-client libcups2t64 libc6
dpkg-deb --info "$deb"
dpkg-deb --contents "$deb"
lpstat -h 127.0.0.1:631 -o
dpkg --audit
dpkg-query -W pi3-capt-filter
ls -ld /usr/lib/cups/filter/rastertopi3capt /usr/share/ppd/pi3-capt /usr/share/doc/pi3-capt-filter
apt-get -s --no-download --no-install-recommends --no-remove --no-upgrade install "$deb"
```

Nếu chưa cài, việc không tìm thấy chính gói pi3-capt-filter và ba đường dẫn riêng là bình thường. Nếu đã cài đúng phiên bản thì chỉ xác minh. Nếu đã có tệp trùng tên, đang in, thiếu thư viện hoặc mô phỏng cần thay đổi bất kỳ gói nào khác thì dừng phần CAPT. Không tự sửa nguồn APT, cài đè, tải thêm gói hay đổi cấu hình CUPS.

Khi đủ điều kiện, chạy trong cùng phiên có biến deb. Chỉ cài một gói từ tệp cục bộ.

```sh
sudo -n dpkg --install "$deb"
dpkg-query -W pi3-capt-filter
stat -c '%U %G %a %n' /usr/lib/cups/filter/rastertopi3capt
cupstestppd /usr/share/ppd/pi3-capt/*.ppd
lpinfo -h 127.0.0.1:631 -m | grep -E 'LBP2900|LBP3010'
```

Bộ lọc phải thuộc root, nhóm root, quyền 755. Cả hai PPD phải báo PASS. Cảnh báo về tên một số khổ giấy tùy chọn được lưu trong test-results.log. Khi cần hoàn tác gói mới và chưa có hàng đợi dùng bộ lọc, chạy `sudo -n dpkg --remove pi3-capt-filter`. Không xóa hàng đợi để gỡ gói.

## Nguồn và dựng lại

Dự án [mounaiban/captdriver](https://github.com/mounaiban/captdriver/tree/62719249ac34633338be54bc74beddd0e7003d38), phiên bản nguồn 0.1.4.1, GPLv3, không thuộc Canon. Tệp nguồn nén lấy từ GitHub codeload theo đúng commit. Cây Git đã đối chiếu với API GitHub tại mã c7ad8df0d724012b363182ffca6302d5778c0731. Commit không có chữ ký đã xác nhận. Xem COPYING, CHANGES và pi3.patch.

Trên hệ thống dựng armhf có sẵn gcc, libcups2-dev, libcupsimage2-dev, cups-ppdc, cups-client, patch và dpkg-deb, chạy `sh build.sh`. Kết quả nằm trong out. Không cần root. Bản cung cấp được dựng chéo bằng Zig 0.14.1, CUPS 2.4.10 của Debian Trixie armhf, với gói thư viện đối chiếu SHA-256 từ chỉ mục Debian có chữ ký. Muốn dựng chéo, đặt ZIG là đường dẫn tuyệt đối đến zig, SYSROOT là thư mục thư viện armhf đã giải nén, PPDC_DEFS là thư mục chứa font.defs và media.defs trên máy dựng. Bản dựng bằng GCC có thể khác mã băm.

Thử mô phỏng tại thư mục giải nén trên hệ thống dựng armhf, dùng tài khoản thường.

```sh
mkdir -p check
dpkg-deb -x ./pi3-capt-filter_0.1.4.1-1pi3_armhf.deb check
cc fixture.c -lcups -o check/fixture
python3 -I -B test-mock.py ./check/fixture ./check/usr/lib/cups/filter/rastertopi3capt
```

Ca thử chỉ tạo dữ liệu giả và dùng cặp socket cục bộ. Ba ca chạy hết luồng in mô phỏng. Bốn ca từ chối đúng khi model không khớp, dữ liệu rỗng, trả lời thiếu hoặc kích thước không hợp lệ. Thử nén và giải nén bằng chương trình test-hiscoa gốc cũng đạt với bốn mẫu đơn sắc. Nghiệm thu bản in, tốc độ và lỗi phần cứng cần máy thật.
