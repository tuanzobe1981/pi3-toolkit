# Pi Connect 09.1 · API điện thoại

Mọi đường dẫn dưới đây nối sau `https://<IPv4-Pi>:9443/v1/`. Ví dụ, đọc trạng thái bằng `GET /v1/state`. Dịch vụ nhận IPv4 riêng, link-local và loopback. Có thể tìm Pi bằng DNS-SD `_piconnect._tcp`. Tên và địa chỉ quảng bá chỉ giúp tìm máy.

## Ghép đôi và cấp quyền

1. Bật ghép điện thoại trên TFT. Cửa sổ ghép kéo dài 120 giây. Chỉ một yêu cầu chờ và tối đa 16 thiết bị đã ghép.
2. Đọc chứng chỉ TLS, tính SHA-256 trên bản DER. Đối chiếu `tag` gồm 16 ký tự hex viết hoa đầu tiên với TFT. Ứng dụng ghim toàn bộ 64 ký tự. Nếu chứng chỉ đổi, xác minh tại Pi và ghép lại.
3. Gửi `POST pair/start` với `name` và tùy chọn `method`. Nhận `id, tag`. Chủ máy xác nhận trên TFT, chọn quyền và tùy chọn ghi nhớ.
4. Từ cùng IP, gửi `POST pair/finish` với `id` và `code` dạng chuỗi tám chữ số, giữ cả số 0 đầu. Sai bốn lần sẽ hủy lượt ghép. Kết quả gồm `token, name, remember, control`. Hai yêu cầu ghép chỉ nhận JSON tối đa 1.024 byte, không có tham số URL, token hay `rid`.
5. Các yêu cầu khác đều gửi `Authorization: Bearer <token>`. Quyền xem chỉ dùng được `GET state` rút gọn và `GET tasks` của chính điện thoại. Mọi thao tác còn lại cần `control`. Pi chỉ lưu quyền qua lần khởi động kế tiếp khi chọn cả ghi nhớ và tự nối lại. Phiên tạm hết hạn sau hơn 90 giây không hoạt động. Thu hồi quyền trên TFT.

## Quy ước truyền và xử lý lỗi

- TLS 1.2 trở lên, HTTP/1.1, một yêu cầu mỗi kết nối. Dùng `Content-Length` chính xác theo byte. Không dùng `Origin`, `Transfer-Encoding` hoặc khóa truy vấn trùng. Với PUT tải tệp khác rỗng, dùng `Expect: 100-continue` như quy trình bên dưới. Đường dẫn kèm truy vấn tối đa 4.096 ký tự, tối đa 16 tham số. Mã hóa giá trị truy vấn theo URL.
- POST dùng đối tượng JSON UTF-8 tối đa 24.576 byte, riêng `ai` tối đa 3.600.000 byte. Trừ bước ghép, mỗi POST phải có `rid` trong JSON và mỗi PUT phải có `rid` trên URL. Dùng mã mới khớp `[A-Za-z0-9_-]{12,64}` cho từng thao tác. Ví dụ mở lịch bằng `POST screen` với `{"op":"open","page":"calendar","rid":"vi_du_mo_lich_01"}`.
- Pi ghi nhận mã trước khi thực hiện, kể cả khi thao tác sau đó thất bại. Giữ mã theo điện thoại trong 7 ngày, tối đa 25.000 mã. Mã trùng trả 409. Khi mất phản hồi, đọc lại trạng thái, tác vụ hoặc thư mục đích trước khi quyết định làm lại. Không tự phát lại lệnh ghi.
- Thành công trả HTTP 200 và JSON, trừ ảnh và tải tệp. Lỗi API có dạng `{"error":"Thông báo tiếng Việt"}`. 400 chỉ dữ liệu sai, 401 cần xác thực lại, 403 bị từ chối, 404 không tìm thấy, 409 cần kiểm tra trạng thái, 411 thiếu độ dài, 413 quá dung lượng, 417 cách yêu cầu xác nhận không hỗ trợ, 507 hết chỗ hoặc quá hạn mức, 422 lỗi nguồn ảnh, 429 quá giới hạn, 503 dịch vụ chưa sẵn sàng. Luồng nhị phân có thể đóng giữa chừng. Chỉ nhận đủ khi số byte khớp `Content-Length`.

## Trạng thái, điều khiển và khung hình

| Phương thức và đường dẫn | Dữ liệu chính |
|---|---|
| `GET state` | `version, tag, control, time, connected, system, usb, network, route, internet, conflicts, ap, usb_method, screen, camera, ai, tasks`. Tối đa sáu tác vụ gần nhất. `time` tính bằng giây Unix. |
| `GET frame` | Một ảnh PNG 480 × 320 của TFT. Ngừng lấy ảnh khi giao diện bị khóa, ngủ hoặc mất kết nối. |
| `POST screen` | `op=tap` với số nguyên `x=0…479, y=0…319` từ góc trên trái, `open` với `page`, `light` với `on` kiểu boolean, hoặc `text` với `text` gồm 1–80 ký tự ASCII in được. |
| `GET serial` | `port` lấy từ `usb[].serial_nodes`, chỉ ttyUSB hoặc ttyACM. `baud` nhận 9600, 19200, 38400, 57600 hoặc 115200 mặc định. Đọc tối đa một giây hoặc 4.096 byte, trả `text, bytes`. |

TFT cho phép mở `home, menu, utilities, extras, system, settings, display, audio, network, wifi-test, photo, pc, ipscan, camip, calendar, calc, files, camera, printer, attendance, web`. Nhập chữ chỉ áp dụng với ô web phù hợp, máy tính hoặc trường địa chỉ và cổng được phép. Những trang riêng tư, Terminal và xác nhận ghép đôi cần thao tác trực tiếp trên Pi.

Các ứng dụng HTTP nhận ảnh nhị phân theo `Content-Type`. Riêng kênh nội bộ TFT dùng tám gói `RGB\t<id>\t<dòng đầu>\n`, mỗi gói 40 dòng RGB565, 38.400 byte dữ liệu, dòng đầu lần lượt 0, 40, …, 280. Pi ghép và chuyển sang PNG. USB AOA chuyển nguyên luồng TLS tới loopback cổng 9443. Mỗi khung AOA có tiêu đề 7 byte big-endian `>BIH` gồm mã lệnh, mã kênh khác 0 và độ dài. Lệnh 1 mở, 2 truyền 1–8.192 byte, 3 đóng. Mở và đóng có độ dài 0. Tối đa tám kênh. Phải ghép đủ dữ liệu vì một lần đọc USB có thể chứa một phần hoặc nhiều khung.

## Phần cứng và mạng

`usb[].status` phân biệt `detected`, `driver` và `blocked`. Thiết bị tổng hợp có thể có nhiều `kinds`. Việc có driver chưa chứng minh giao tiếp thành công. Giá trị hệ thống `null` nghĩa là chưa đo được. Vai trò mạng gồm `builtin_wifi, usb_wifi, builtin_lan, usb_lan, tether, other`. LAN tích hợp Pi 3B+ đi qua hub nội bộ. Dùng `role` để chọn thiết bị. `link` báo tín hiệu, `default` báo có tuyến mặc định, `selected` là tuyến nhân Linux chọn khi hai tra cứu đồng nhất. `internet` lấy từ NetworkManager.

- `GET network` trả `profiles, pending, seconds`. `POST network` với `op=scan` và `ifname` lấy Wi-Fi quanh bộ USB.
- `op=plan` nhận `mode=ap` cho Wi-Fi tích hợp hoặc `mode=uplink` cho USB Wi-Fi, kèm `ifname, ssid, password, remember, share`. AP tự tạo tên và mật khẩu nếu bỏ trống. Chia sẻ Internet phải chọn rõ và chỉ dùng với AP tạm đủ điều kiện.
- Từ cùng IP, gửi `op=apply` kèm `plan` trong 90 giây. Sau đó gửi `op=confirm` hoặc `rollback` kèm `pending` trong 45 giây. Quá hạn Pi yêu cầu hoàn tác. `op=stop` nhận `mode, ifname`. Chỉ thêm `forget=true` khi chủ máy chọn quên hồ sơ. Xem [điều kiện mạng](NETWORK.md).

## Camera IP

`state.camera` theo dõi thông báo ARP trên cáp LAN riêng trong 60 giây. Trạng thái gồm `idle, listening, hint, silent, conflict, unavailable`. `hint` chỉ là IP tự khai báo. Thiết bị im lặng có thể chưa rõ địa chỉ. `state.screen.camera` là kết quả riêng từ TFT.

| Phương thức và đường dẫn | Dữ liệu chính |
|---|---|
| `POST camera/ip` | `ip` của camera và `confirm=true` để đặt IP tạm cho **Pi** trên eth0 cô lập, chưa có IPv4 và không trùng dải. Trả `ip, seconds` với thời hạn 600 giây. Gửi `release=true` để dừng sớm. |
| `POST camera/open` | `ip, brand, user, password`, tùy chọn `stream` là `main` hoặc `sub`, `https, remember` mặc định false. `brand` bằng 0 cho Hikvision, 1 cho Dahua, 2 cho AXIS. Có thể mở hồ sơ bằng `id` và tùy chọn `stream`. |
| `GET camera/profiles` và `POST camera/forget` | Danh sách `id, ip, brand, stream`, tối đa tám hồ sơ mỗi điện thoại. Quên theo `id`. |
| `GET camera/frame` | Một JPEG, tối đa 4 MiB và 4096 × 3072 điểm ảnh tính theo tổng số pixel. Giới hạn lấy ảnh mới 4 lần/giây. |
| `POST camera/save` và `POST camera/close` | Lưu ảnh vào thư mục chung của Pi với `label` là `before, after, photo`, trả `name`. Đóng phiên chỉ cần `rid`. |

Một phiên xem chung cho cả Pi, hết hạn sau 30 giây không lấy ảnh mới. Nguồn cần nằm cùng mạng trực tiếp, hỗ trợ ảnh JPEG và đăng nhập Digest qua HTTP 80 hoặc HTTPS 443 với chứng chỉ hợp lệ. Đọc `width, height, maxFps` của kết quả mở. Camera có thể bỏ qua yêu cầu luồng phụ. API này chưa truyền RTSP.

## Tệp và tác vụ

Dùng `root` từ danh sách hiện tại, `path` tương đối, chuỗi rỗng cho thư mục gốc. Giữ `version` do Pi trả về cho từng tệp. Sau khi rút USB hoặc khi tệp đổi, đọc danh sách lại.

| Phương thức và đường dẫn | Dữ liệu chính |
|---|---|
| `GET files` | `root` mặc định `pi`, tùy chọn `path, q, offset`. Trả `roots, files, count`, tối đa 120 mục mỗi trang. Mỗi mục có `name, dir, size, version`. |
| `POST smb` | `host, user, password, folder` cho máy cùng LAN IPv4 riêng, cổng 445. `disconnect=true` ngắt phiên. Một kết nối trong bộ nhớ cho mỗi điện thoại. |
| `POST storage` | `root, path`. Dùng `op=mkdir` với `name` trong thư mục đã gắn, `rename` với `version, name`, hoặc `delete` với `version, confirm=true` cho tệp. |
| `PUT upload` | Truy vấn `root, path, name, rid`, thân là byte tệp gốc tối đa 8 GiB. Tối đa hai lượt đồng thời. Trả `bytes, sha256` sau khi Pi đọc lại tệp tạm và đối chiếu. |
| `GET download` | Truy vấn `root, path`, nên gửi thêm `version`. Nhận `application/octet-stream`. Chưa hỗ trợ tiếp tục từ một vị trí byte. |
| `POST transfer` | `op` là `copy, move, zip, unzip`. Gửi `root, dest, folder, items`. Mảng `items` gồm 1–128 tệp, mỗi mục có `path, version`. Di chuyển cần `confirm=true`. Nén cần `name` kết thúc bằng `.zip`. Trả `job`. |
| `POST eject` | `root` của USB và `confirm=true`. Chờ các tác vụ hoàn tất trước khi ngắt ổ. |
| `GET tasks` và `POST tasks` | Đọc tối đa 48 bản ghi của điện thoại. Gửi `id` của tác vụ và `op` là `pause, resume, cancel`. |

`pi` là thư mục chung. Các gốc `usb…`, `drive`, `nfs` tùy ổ đã gắn. SMB dùng `Net`, cần sao chép qua Pi hoặc ổ đã gắn để tải trực tiếp hoặc xử lý ZIP. Giải nén một ZIP dưới 512 MiB, tối đa 256 tệp ở cấp gốc, tổng dưới 2 GiB. Không ghi đè đích.

Hàng chờ tối đa tám tác vụ, chạy lần lượt. Trạng thái gồm `queued, running, paused, done, failed, cancelled, interrupted`. Tiến độ `done/total` có thể đạt 100% trước khi xác minh đích. Chờ `state=done` và xem `note`. Tạm dừng và hủy có hiệu lực tại điểm kiểm tra tiếp theo. Tệp đã hoàn thành có thể vẫn còn khi xử lý một lô bị gián đoạn.

Khi dữ liệu đang chạy có tiến độ đáng tin cậy, GET tasks thêm bps (byte mỗi giây) và eta (số giây ước tính còn lại). Không có ước tính khi dừng, khi luồng đã đọc đủ byte, khi mất tiến độ hoặc khi đã kết thúc. Chỉ báo hoàn tất khi tác vụ trả kết quả xác minh.

## Tải tệp từ Android 0.9.1

1. Gửi tiêu đề PUT với mã ghép đã cấp quyền, tên và thư mục đã mã hóa, mã thao tác mới, số byte Content-Length. Với dữ liệu khác rỗng dùng đúng một tiêu đề `Expect: 100-continue`, kết thúc phần đầu và chờ phản hồi. Gửi tệp 0 byte trực tiếp với Content-Length bằng 0 và bỏ Expect.
2. Pi từ chối trước khi yêu cầu gửi dữ liệu nếu sai quyền, lặp mã, hết chỗ, trùng tên, sai đích hoặc vượt số lượt đồng thời. Pi kiểm tra ngay trên ổ đang mở, đặt chỗ cho các tác vụ chồng nhau và tạo tệp riêng trước khi trả `HTTP/1.1 100 Continue` kèm một dòng trống.
3. Chỉ sau tín hiệu này ứng dụng mới gửi nội dung. Trường hợp hết thời gian, phản hồi sai hoặc lỗi 4xx, 5xx trước khi gửi, dừng lượt đó. Không tự phát lại thao tác cũ. Nếu nhận 507 trước khi gửi, có thể đổi đích rồi chủ động gửi lại. Kết quả chắc chắn chỉ có sau phản hồi cuối 200 và đối chiếu SHA-256. Nếu mất đường truyền, kiểm tra đích trước khi thử lại.
4. Dịch vụ giữ mức dự phòng 2 GiB cho Pi. Đích ngoài dùng số byte khả dụng trên từng ổ. Nếu có lỗi ghi, từ chối xuất bản tệp dở. Lỗi sau khi xuất bản hoặc mất kết nối trong lúc xác nhận cần kiểm tra lại đích. Phiên bản 09.0 gửi dữ liệu ngay. Dịch vụ mới chỉ đọc bỏ phần còn lại nếu tối đa 2 MiB trong tối đa 1,5 giây để tránh mất phản hồi ở lượt gửi nhỏ. Với ứng dụng cũ hoặc lỗi giữa lúc gửi tệp lớn, vẫn có thể mất phản hồi. Nâng cấp cả hai đầu.
5. Nhật ký lỗi truyền chỉ ghi giai đoạn, loại lỗi, mã HTTP dự kiến, độ dài, số byte đã đọc, số byte bỏ và có dùng Expect hay không. Không ghi địa chỉ, tên, tham số, mã xác thực hay dữ liệu. Nếu kênh đã đóng, mã trong log máy chủ không chứng minh phía gửi đã nhận mã đó.

## In, quét và AI

- `GET paper` trả `cups, printers, jobs, scanner, scan_message`. `POST paper` luôn cần `confirm=true`. Dùng `op=test` hoặc `print` với `printer, copies` từ 1–10, `paper` là A4, A5 hoặc Letter, `color, duplex`. In tệp cần thêm `root, path, version` trên Pi hoặc USB, PDF/JPEG/PNG tối đa 128 MiB. CUPS nhận lệnh chưa xác nhận giấy đã ra. `op=cancel` dùng `job` là mã CUPS trong `GET paper` của điện thoại, khác mã tác vụ Pi.
- `op=scan` trên `POST paper` dùng máy SANE USB đã cấu hình. Chọn `root, path` đích trên Pi hoặc USB, `dpi` bằng 75, 150 hoặc 300, `format` là jpeg, png hoặc pdf và `color`. In, in thử và quét đều trả `job` để tra trong `GET tasks`.
- `POST ai` nhận `text` từ 1–900 ký tự. Mặc định Pi đánh giá cục bộ, trả `local, target, source`. Chỉ gửi GPT khi có `online=true, confirm=true`. Dữ liệu gồm câu hỏi, trang hiện tại, nhóm thiết bị và số liệu chẩn đoán. Ảnh tùy chọn `image` dùng tiền tố `data:image/jpeg;base64,`, toàn chuỗi dưới 3.500.000 ký tự, ảnh tối đa 12 triệu pixel. Pi thu nhỏ trong 1.000 × 1.000 trước khi gửi. Xem lại ảnh và bỏ thông tin riêng tư. GPT trả `reply`. Nếu dịch vụ lỗi, đọc `warning` và kết quả cục bộ. Yêu cầu tương tự có thể tạm chuyển về Pi trong 90 giây. API chỉ tư vấn và không tự chạy mã.

Không đưa token, mật khẩu, mã ghép, hồ sơ, nội dung tệp, ảnh hoặc thông tin nhận dạng mạng vào báo cáo kiểm thử.
