# Pi Connect cho Android · 09.1

Ứng dụng thử nghiệm cho Samsung Galaxy A17 và thiết bị Android từ API 26. Màn hình ghép đôi, bảo quản khóa, chọn mạng, kênh USB, chọn tệp, camera và thoại dùng Java Android. Các trang điều khiển sau xác thực dùng giao diện co giãn đi kèm APK. Điện thoại cần Android System WebView gần đây để chạy các tính năng JavaScript hiện đại. Tên gói là *vn.quoctuan.piconnect*. Biểu trưng lấy trực tiếp từ tài nguyên Quốc Tuấn của Pi.

## Dựng APK

Ưu tiên Gradle 8.13. Phiên bản 0.9.4 dùng versionCode 904 và tên gói vn.quoctuan.piconnect. Giải nén vào thư mục mới trên máy dựng. Mở terminal trong p91/android, dùng JDK 17 và SDK Android 36 đã cấu hình, rồi chạy các lệnh sau bằng công cụ của SDK.

```text
gradle :app:assembleDebug --no-daemon --max-workers=3 --console=plain
apksigner verify --verbose --print-certs app/build/outputs/apk/debug/app-debug.apk
aapt2 dump badging app/build/outputs/apk/debug/app-debug.apk
zipalign -c 4 app/build/outputs/apk/debug/app-debug.apk
```

Đối chiếu versionCode 904 và versionName 0.9.4, chữ ký v2, tên gói, tài nguyên và SHA-256. Chép bản đạt thành PiConnect-09.1.apk, đối chiếu lại SHA-256 và giữ nhật ký xác minh. Khi cập nhật bản 0.9.0 cần dùng lại đúng chứng chỉ ký. Nếu không khớp, giữ nguyên dữ liệu trên điện thoại và ghi lý do dừng cập nhật.

Các lựa chọn khác khi môi trường chưa đủ công cụ Gradle được liệt kê dưới đây. Hai script dựng trực tiếp sử dụng javac -source 8 -target 8 với android.jar trên classpath để giữ hỗ trợ LambdaMetafactory của JDK. Cần kiểm tra kết quả với SDK thật trước khi dùng. Không thay APK bằng bản 0.9.0 nếu bước dựng lỗi.

- Trên Windows, mở PowerShell tại thư mục **android** và chạy **.\build-apk.ps1**. Script tìm JDK 17 hoặc 21, kể cả JBR đi kèm Android Studio, Android SDK 36 và build-tools 35.0.0 đã có sẵn. Có thể chỉ định thư mục bằng **-SdkRoot** và **-JdkHome**, hoặc chọn bản công cụ tương thích bằng **-BuildTools**. Kết quả ở **out\PiConnect-09.1.apk** kèm SHA-256 in ra màn hình. Nếu đã có tệp, bản mới thêm ngày giờ vào tên. Script không tải phần mềm hoặc thay đổi cấu hình Windows.
- Mở thư mục **android** bằng Android Studio, sử dụng JDK 17, Android SDK 36, Android Gradle Plugin 8.11.1 và Gradle 8.13. Khi các thành phần đã sẵn sàng, chạy **gradle :app:assembleDebug**. APK nằm tại **app/build/outputs/apk/debug/app-debug.apk**. Bản nguồn không kèm Gradle wrapper hay Gradle ngoại tuyến.
- Trên Linux hoặc macOS có JDK 17 và Android SDK, đặt biến **ANDROID_SDK_ROOT** trỏ tới SDK chứa **platforms/android-36** và **build-tools/35.0.0**. Chạy **sh build-apk.sh** ngay trong thư mục này. Cách này chạy aapt2, javac, d8, zipalign, apksigner và xác minh chữ ký. Kết quả là **out/PiConnect-09.1.apk**. Có thể đặt biến **BUILD_TOOLS** nếu đã dùng bản công cụ tương thích khác.

Trên máy thử, cho phép cài APK từ ứng dụng đang mở tệp khi Android yêu cầu. Không cần USB Debugging. Lần cập nhật tiếp theo cần cùng khóa ký. Script trực tiếp dùng kho khóa debug riêng của máy dựng. Nếu chưa có kho, script tạo nó bên ngoài dự án. Chỉ dùng bản này để thử nghiệm. Khi phát hành, dùng khóa ký phát hành riêng và giữ bản sao ở nơi quản lý khóa. Không gửi kho khóa hoặc mật khẩu kèm APK.

## Tải tệp từ Android

Nâng cấp cả hai đầu lên 09.1. Với tệp có dữ liệu, điện thoại gửi thông tin yêu cầu HTTPS kèm Expect 100-continue rồi đợi tối đa 10 giây mỗi lần đọc trong bước kiểm tra. Điện thoại chỉ bắt đầu gửi nội dung khi Pi trả chính xác HTTP/1.1 100 Continue. Khi nhận 507 do thiếu chỗ, 409 do trùng thao tác, hết thời gian hoặc đóng kênh sớm, ứng dụng dừng và hiển thị lỗi. Các tệp chưa gửi vẫn được chọn. Không tự lặp lại. Với tệp rỗng, gửi yêu cầu có Content-Length bằng 0 và chờ kết quả cuối trực tiếp.

Với tài liệu không có thông tin kích thước, Android cần đọc tài liệu vào bộ nhớ tạm của điện thoại để biết độ dài trước khi hỏi Pi. Việc này chưa truyền nội dung lên Pi. Sau bước cho phép, nếu đường truyền đứt hoặc ứng dụng báo lỗi, kiểm tra thư mục đích và kết quả trước khi thử lại.

## Kết nối lần đầu

1. Trên TFT, mở Kết nối điện thoại và bật ghép đôi. Trên Android, chọn một phương thức bên dưới.
2. Chạm đúng Pi được quảng bá hoặc nhập IPv4 của Pi. Phân biệt tên và địa chỉ hiển thị với mã xác thực chứng chỉ. Kiểm tra 16 ký tự trên Android trùng với TFT rồi chọn **Chấp nhận** trên Pi. Nếu hai mã khác nhau, hủy ngay.
3. Chọn quyền xem hoặc điều khiển, lưu và tự nối lại trên TFT nếu muốn. Tích xác nhận trên điện thoại rồi nhập mã tám số của lượt ghép. Tên Pi, mã nhận diện, phương thức và khóa của mỗi Pi được mã hóa bằng AES-GCM với khóa Android Keystore khi Pi cho phép lưu. IP gần nhất và phương thức ưa dùng được lưu riêng trong vùng ứng dụng.
4. Dùng nút ba chấm bên cạnh từng Pi để đổi tự kết nối hoặc quên trên điện thoại. Để thu hồi thật sự, xóa điện thoại khỏi Pi. Nếu đổi chứng chỉ hoặc cài lại điện thoại, ghép lại tại TFT. Phiên không lưu có thể hết hạn sau khi ngắt kết nối.
5. Nếu ứng dụng đang mở, nút Quay lại thoát toàn màn hình hoặc về trang trước. Lần bấm ở trang chính đưa về trình chọn Pi. Khi kết nối lại, điện thoại lấy trạng thái tác vụ hiện có, không tự phát lại lệnh thay đổi dữ liệu.

| Phương thức | Thao tác |
| --- | --- |
| LAN | Nối vào mạng nội bộ của Pi. Tìm Pi được quảng bá qua DNS-SD loại _piconnect._tcp, cổng 9443. Nếu multicast bị chặn, nhập IPv4 riêng của Pi. |
| Wi-Fi | Chọn Wi-Fi do Pi phát trong phần cài đặt Android, giữ kết nối kể cả khi mạng không có Internet, sau đó nhấn Wi-Fi trong Pi Connect. Ứng dụng gắn từng socket với mạng Wi-Fi và không cần đổi đường Internet mặc định của điện thoại. |
| USB IP | Dùng cáp dữ liệu, bật Chia sẻ kết nối USB trên Android và nhập IP mà điện thoại cấp cho Pi. Nếu thiết bị ẩn giao diện chia sẻ, ứng dụng thử định tuyến do hệ điều hành cung cấp. Kết nối phụ thuộc chính sách của từng điện thoại. |
| USB AOA | Chọn truyền tệp USB nếu cần để Pi nhận ra điện thoại. Chọn mở phụ kiện AOA trên Pi, cấp quyền trên Android, rồi chọn USB AOA trong ứng dụng. Chỉ mở đúng phụ kiện có nhận diện Quoc Tuan, Pi Connect, phiên bản 1. Nếu cáp chỉ sạc, Android không hỗ trợ hoặc thiếu thư viện phía Pi, dùng USB IP hoặc Wi-Fi. |

## Thao tác trên điện thoại

- Chọn một hoặc nhiều tệp bằng trình chọn tài liệu hệ thống, tối đa 32 tệp cho mỗi lần. Từ ứng dụng khác có thể dùng Chia sẻ → Pi Connect. Xem lại danh sách, chọn nguồn nhận rồi xác nhận trong ứng dụng. Chưa có lệnh gửi thì tệp vẫn ở điện thoại.
- Tệp có thông số dung lượng dùng truyền trực tiếp. Nếu nhà cung cấp tài liệu không báo kích thước, cần dung lượng trống trên điện thoại để tạo tệp tạm. Giới hạn mỗi tệp là 8 GiB. Bản tải lên so sánh kích thước và SHA-256 sau khi Pi đọc lại bản sao. Khi ngắt giữa chừng, kiểm tra kết quả trước khi gửi lại. Khi tải về điện thoại bị ngắt, có thể còn tệp dở ở đích. Chưa hỗ trợ nối lại từ vị trí byte. Tác vụ sao chép do Pi quản lý có thể tiếp tục khi điện thoại rời mạng.
- Nhập bằng bàn phím hoặc dùng bộ nhận dạng giọng nói tiếng Việt đã cài. Ưu tiên nhận dạng ngoại tuyến. Một số nhà cung cấp vẫn có thể cần Internet. Giọng đọc dùng bộ tổng hợp tiếng nói của điện thoại.
- Chụp ảnh bằng ứng dụng Camera của máy. Android 10 trở lên lưu ảnh vào thư viện khi thành công. Trên máy Android cũ hơn, ứng dụng có thể chỉ trả ảnh thu nhỏ. Ảnh xem trước được giảm kích thước tối đa 1.536 px theo cạnh dài rồi mã hóa lại JPEG. Xem lại ảnh trước khi đồng ý gửi GPT.
- Không yêu cầu quyền đọc toàn bộ bộ nhớ, vị trí hay quyền điều khiển điện thoại từ bên ngoài. Phiên web chỉ nhận tài nguyên từ APK. Phần quản lý mạng và khóa xác thực nằm ngoài JavaScript. Nội dung thiết bị được hiển thị dưới dạng dữ liệu.

## Kiểm thử kỹ thuật

- **sh tests/test-java.sh** từ thư mục android. Cần JDK và keytool. Biên dịch Wire và Mux, chạy thử socket TLS thực trên loopback với chứng chỉ tạm, kiểm tra ghim sai chứng chỉ, chống trộn thông tin ghép và khóa đã lưu, giới hạn kích thước, truyền giả lập hơn 2 GiB, chia và gộp gói AOA, hai kênh đồng thời. Đọc cú pháp toàn bộ mã Java và ba tệp XML. Phần đọc cú pháp chưa thay thế biên dịch Android SDK.
- **python3 -I -B tests/test-peer.py** từ thư mục android bên trong dự án đầy đủ. Dùng JDK, Python và OpenSSL. Cần môi trường Linux với Python hệ thống của dự án, OpenSSL và JDK. Chạy mã Wire của ứng dụng đối chiếu trực tiếp với máy chủ HTTPS Python tạm trên loopback, thử ghép mã, lấy trạng thái, tải lên, bác lệnh trùng, từ chối 507 khi mô phỏng còn 460 MiB, tải lên 1.048.659 byte, tạo tệp rỗng, tải xuống và thu hồi. Hai lượt bị từ chối phải xảy ra trước khi đọc thân tệp. Dữ liệu USB và phần cứng là mẫu độc lập.
- Cần thử APK trên máy Android để kiểm tra cụ thể hộp thoại cấp quyền, hiển thị dọc và ngang, Wi-Fi khi điện thoại vẫn bật dữ liệu di động, phụ kiện USB, Android Share, phát âm tiếng Việt và hiệu năng ảnh camera. Kiểm tra kết nối cáp riêng trước khi dùng ngoài công trình.

## Cấu trúc và tài liệu tham khảo

- MainActivity điều phối ghép đôi và giao diện gốc. Store lưu khóa theo chứng chỉ. Routes chọn mạng và USB. Mux chuyển các kênh TLS qua khung AOA. Wire quy định kết nối một yêu cầu cho mỗi socket. Bridge giao tiếp với trang nội bộ. Phone xử lý quyền và tài nguyên do người dùng chọn.
- [Android Gradle Plugin 8.11](https://developer.android.com/build/releases/agp-8-11-0-release-notes), [USB Accessory](https://developer.android.com/develop/connectivity/usb/accessory), [socket theo mạng](https://developer.android.com/reference/android/net/Network), [quyền mạng nội bộ](https://developer.android.com/privacy-and-security/local-network-permission). Khi nâng targetSdk lên 37, rà soát và triển khai quyền ACCESS_LOCAL_NETWORK theo hướng dẫn Android trước khi phát hành.
