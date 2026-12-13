# Đồng bộ IPv4 với hồ sơ Web SSH của Pi 3B+

`report_ip.py` theo dõi địa chỉ trên giao diện vật lý đang hoạt động và tuyến IPv4 mặc định. NetworkManager báo thay đổi qua dispatcher. Dịch vụ gom sự kiện từ 350 ms đến một giây, kiểm tra dự phòng mỗi 15 giây và thử lại khi chưa có mạng hoặc máy chủ chưa xác nhận. Khi DHCP cấp lại cùng địa chỉ, sự kiện vẫn yêu cầu gửi lại. Điểm phát cấu hình 192.168.4.1, loopback và địa chỉ tự gán bị loại. Khi không có IPv4 hợp lệ, Pi chưa thể báo địa chỉ mới.

`registered.py` đã có trong gói. Chương trình nạp agent tại chỗ sau khi kiểm tra mã băm, dùng hàm lập báo cáo thông thường, đối chiếu lại toàn bộ cặp giao diện và IPv4 rồi ưu tiên địa chỉ theo tuyến chính. Agent gửi báo cáo kiểm kê chuẩn qua HTTPS đến đúng máy chủ đã đăng ký. Báo cáo nội bộ có các trường định danh sẵn có của agent, gồm địa chỉ phần cứng và khóa công khai. Không đưa các trường này, mã agent, tệp cấu hình, địa chỉ thật hay nhật ký vào gói bàn giao.

Chỉ thao tác trên đúng Pi có dấu kiểm `55f0c641ababe2b3` và đúng khóa máy chủ Web SSH đã ghim. Chạy trong **một phiên Bash** tại thư mục `pi3ui` đã kiểm tra SHA-256. Tắt ghi vết. Thực hiện từng khối, dừng khi lỗi. Các khối dùng `sudo -n` hiện có. Không cài thêm agent, tạo tunnel, đổi cấu hình SSH, ép đổi địa chỉ hay khởi động lại mạng.

## Nhận diện

Chỉ lấy tên đơn vị, đường dẫn chương trình và đường dẫn cấu hình. Giữ biến trong phiên cục bộ. Lệnh dưới đọc riêng ExecStart bằng systemd, không xuất toàn bộ câu lệnh. Không đọc cấu hình bằng cat. Nếu agent dùng wrapper hoặc có nhiều tác vụ, kiểm tra tại Pi để chọn đúng tác vụ báo cáo thông thường cùng danh tính với đường hầm. Không dùng eval.

```bash
set +x
set -o pipefail
python3 -I -B tools/check-session.py --expect 55f0c641ababe2b3 >/dev/null
sha256sum -c SHA256SUMS >/dev/null
systemctl is-active --quiet NetworkManager.service
systemctl is-active --quiet erp-ssh-linux-tunnel.service
test -x /usr/sbin/ip && test -x /usr/bin/touch
paths=$(sudo -n /usr/bin/python3 -I -B - <<'PY'
import hashlib,json,pathlib,re,shlex,stat,subprocess
from urllib.parse import urlsplit
P=pathlib.Path
def ctl(*args):
    return subprocess.check_output(['/usr/bin/systemctl','--no-pager',*args],
                 text=True,stderr=subprocess.DEVNULL,timeout=8)
def trusted(p):
    if not p.is_absolute() or p.resolve(strict=True)!=p: raise ValueError()
    for x in (p,*p.parents):
        st=x.lstat()
        if st.st_uid or st.st_mode&0o022: raise ValueError()
        if not (stat.S_ISREG if x==p else stat.S_ISDIR)(st.st_mode): raise ValueError()
try:
    items=[]
    for row in ctl('list-unit-files','--no-legend','erp-ssh-linux-*.service').splitlines():
        unit=row.split()[0]
        if not re.fullmatch(r'erp-ssh-linux-[A-Za-z0-9_.-]+\.service',unit): continue
        cmd=ctl('show','--value','-p','ExecStart',unit)
        for raw in re.findall(r'argv\[\]=(.*?)\s*;\s*ignore_errors=',cmd):
            argv=shlex.split(raw)
            if '--report' not in argv: continue
            args=[z.split('=',1)[1] for z in argv if z.startswith('--config=')]
            if '--config' in argv: args.append(argv[argv.index('--config')+1])
            if len(args)!=1: raise ValueError()
            cfg=P(args[0])
            src=[P(a) for a in argv if a.startswith('/') and a.endswith('.py')]
            if not src: src=[P(argv[0])]
            if len(src)!=1: raise ValueError()
            items.append((unit,src[0],cfg))
    if len(items)!=1: raise ValueError()
    unit,script,cfg=items[0]
    for p in (script,cfg):
        trusted(p)
        if not str(p).isprintable() or p.parts[1] in ('home','root','tmp') or p.is_relative_to('/var/tmp'): raise ValueError()
    if cfg.stat().st_mode&0o077 or cfg.stat().st_size>16384: raise ValueError()
    if hashlib.sha256(script.read_bytes()).hexdigest()!='e5a47d50a642ca1864e0234a5c81c52b68ef91245124314956934cd123d34f3d': raise ValueError()
    data=json.loads(cfg.read_text())
    if data.get('MachineId')!='00000000-0000-4000-8000-000000000000': raise ValueError()
    u=urlsplit(data['ServerUrl'])
    if (u.scheme,u.hostname,u.path.rstrip('/'))!=('https','example.invalid','/ssh'): raise ValueError()
    print(unit,script,cfg,sep='\n')
except Exception: raise SystemExit('Không khớp tác vụ, quyền, mã băm hoặc hồ sơ Pi.')
PY
)
mapfile -t selected <<<"$paths"
test "${#selected[@]}" -eq 3
HEARTBEAT=${selected[0]}
AGENT=${selected[1]}
CFG=${selected[2]}
unset paths selected
```

Agent phải là `linux-2.5`. Nếu đơn vị thực tế tên khác, xác định đúng tệp unit của tác vụ `--report` bằng systemd, thu hẹp bộ lọc tên tới chính unit đó. Giữ nguyên kiểm tra định danh, quyền, nguồn HTTPS và mã băm. Không tự sửa mã băm để khớp bản khác.

## Cài mới

Kiểm tra trước bằng `python3 -B -m unittest discover -s network`, `sh -n network/90-pi3ui-ip-report` và `systemd-analyze verify --man=no network/pi3ui-ip-report.service`. Ghi nhận trạng thái ban đầu. Chỉ chạy phần tạo khi mọi đích đều trống, kể cả không có liên kết tượng trưng hay drop-in. Nếu đã có đúng bản và cấu hình, giữ nguyên, đối chiếu bằng cmp, kiểm tra quyền và chuyển sang nghiệm thu. Khi có xung đột, dừng riêng bước mạng. Không ghi đè tệp cũ.

```bash
U=pi3ui-ip-report.service
A=/etc/pi3ui/report-ip-registered
B=/etc/pi3ui/registered-paths.json
R=/opt/pi3ui/network/report_ip.py
D=/etc/NetworkManager/dispatcher.d/90-pi3ui-ip-report
S=/etc/systemd/system/$U
ACK=/run/pi3ui-ip-report/last-ack
systemctl show "$U" -p LoadState -p ActiveState -p UnitFileState -p DropInPaths
sudo -n /usr/bin/python3 -I -B - "$A" "$B" "$R" "$D" "$S" <<'PY'
import os,pathlib,sys
for arg in sys.argv[1:]:
    p=pathlib.Path(arg)
    if os.path.lexists(p): raise SystemExit('Đích đã tồn tại.')
    for d in p.parents:
        if not os.path.lexists(d): continue
        if d.is_symlink() or not d.is_dir() or d.stat().st_uid or d.stat().st_mode&0o022:
            raise SystemExit('Kiểm tra thư mục cha.')
PY
```

Với trạng thái ban đầu `LoadState=not-found`, không có drop-in và mọi kiểm tra đều đạt, chạy lần lượt. Ghi lại những đích tạo thành công để có thể gỡ đúng phạm vi.

```bash
test -n "$AGENT" && test -n "$CFG" && test -n "$HEARTBEAT"
sudo -n install -D -o root -g root -m 0700 network/registered.py "$A"
sudo -n "$A" --bind "$AGENT" "$CFG"
sudo -n install -D -o root -g root -m 0644 network/report_ip.py "$R"
sudo -n install -D -o root -g root -m 0644 network/pi3ui-ip-report.service "$S"
sudo -n install -D -o root -g root -m 0755 network/90-pi3ui-ip-report "$D"
sudo -n systemctl daemon-reload
sudo -n systemctl enable --now "$U"
```

`--bind` kiểm tra máy và agent, chỉ tạo JSON quyền 0600 chứa hai đường dẫn. Không lưu bản sao khóa hoặc cấu hình. Không chạy adapter bằng tay với địa chỉ mẫu. Runtime riêng được systemd tạo khi dịch vụ bắt đầu.

## Nghiệm thu

Đối chiếu tệp và liên kết kể cả khi đã cài. Tắt xuất màn hình của chương trình đối chiếu và chỉ kiểm tra mã thoát.

```bash
sudo -n cmp -s network/registered.py "$A"
sudo -n cmp -s network/report_ip.py "$R"
sudo -n cmp -s network/pi3ui-ip-report.service "$S"
sudo -n cmp -s network/90-pi3ui-ip-report "$D"
sudo -n /usr/bin/python3 -I -B - "$B" "$AGENT" "$CFG" <<'PY'
import json,sys,pathlib
p=pathlib.Path(sys.argv[1])
if p.is_symlink() or p.stat().st_uid or p.stat().st_mode&0o077: raise SystemExit(1)
if json.loads(p.read_text())!=sys.argv[2:]: raise SystemExit(1)
PY
systemctl is-active --quiet "$U"
systemctl is-enabled --quiet "$U"
sudo -n timeout 45 sh -c 'until test -s "$1"; do sleep 1; done' sh "$ACK"
before=$(sudo -n cat "$ACK")
sudo -n systemctl reload "$U"
sudo -n /usr/bin/python3 -I -B - "$ACK" "$before" <<'PY'
import pathlib,sys,time
p=pathlib.Path(sys.argv[1])
t=time.monotonic()
while time.monotonic()-t<45:
    try:
        if int(p.read_text())>int(sys.argv[2]):
            print('ACK mới sau khoảng %.1f giây kể từ khi bắt đầu theo dõi.'%(time.monotonic()-t))
            break
    except (ValueError,OSError): pass
    time.sleep(.2)
else: raise SystemExit('Chưa có ACK mới.')
PY
```

ACK được ghi chỉ khi HTTPS trả `ok=true` và `machine_id` đúng. Đối chiếu riêng trên hồ sơ đã xác thực với tập IPv4 thực của các giao diện vật lý Wi-Fi và LAN có địa chỉ hợp lệ. Kiểm tra tuyến chính, thời điểm cập nhật và địa chỉ cũ đã biến mất. Không in địa chỉ, MAC, SSID, tiêu đề xác thực hay JSON. Khi chỉ có một loại kết nối, báo loại kia chưa thử. Không dùng ACK cục bộ để thay cho xác minh hồ sơ.

Chờ một tác vụ báo cáo thông thường thực sự bắt đầu **sau** ACK. Kiểm tra chu kỳ của timer hiện có. Với dịch vụ chạy từng đợt, có thể theo dõi tối đa ba phút như sau rồi điều chỉnh thời gian chờ theo chu kỳ thực tế. Không kích hoạt lại agent.

```bash
after=$(sudo -n cat "$ACK")
observed=0
for check in {1..90}; do
    started=$(systemctl show "$HEARTBEAT" -p ExecMainStartTimestampMonotonic --value)
    ended=$(systemctl show "$HEARTBEAT" -p ExecMainExitTimestampMonotonic --value)
    if [[ $started =~ ^[0-9]+$ && $ended =~ ^[0-9]+$ ]] &&
       (( started > after / 1000 && ended >= started )) &&
       [[ $(systemctl show "$HEARTBEAT" -p Result --value) == success ]]; then
        observed=1
        break
    fi
    sleep 2
done
test "$observed" -eq 1
```

Nếu unit bị systemd dỡ khỏi bộ nhớ, kiểm tra trạng thái timer và lần hoàn thành tác vụ bằng bộ lọc tại Pi, chỉ trả đạt hoặc chưa đạt. Báo cáo định kỳ của agent có thể cập nhật lại cả danh sách địa chỉ. Sau lượt này làm mới hồ sơ, đối chiếu lại đủ Wi-Fi, LAN và địa chỉ ưu tiên. Đăng nhập lại qua cùng đường hầm. Chỉ ghi nhận bền vững sau khi kiểm tra lần hai đạt.

## Hoàn nguyên

Nếu thiếu ACK, có xung đột hoặc heartbeat thay thế sai dữ liệu, khôi phục riêng phần vừa cài. Với bộ mới, xác minh từng tệp do lượt này tạo trước khi xóa. Bỏ qua mọi dòng cho đích chưa tạo hoặc đã có từ trước. Nếu tệp bị thay đổi đồng thời thì giữ lại để kiểm tra. Không xóa thư mục dùng chung.

```bash
sudo -n systemctl disable --now "$U"
sudo -n cmp -s network/90-pi3ui-ip-report "$D" && sudo -n rm -- "$D"
sudo -n cmp -s network/pi3ui-ip-report.service "$S" && sudo -n rm -- "$S"
sudo -n cmp -s network/report_ip.py "$R" && sudo -n rm -- "$R"
sudo -n cmp -s network/registered.py "$A" && sudo -n rm -- "$A"
sudo -n /usr/bin/python3 -I -B - "$B" "$AGENT" "$CFG" <<'PY'
import pathlib,json,sys
p=pathlib.Path(sys.argv[1])
if p.is_file() and not p.is_symlink() and p.stat().st_uid==0 and json.loads(p.read_text())==sys.argv[2:]:
    p.unlink()
PY
sudo -n systemctl daemon-reload
systemctl is-active --quiet erp-ssh-linux-tunnel.service
```

Sau khi gỡ, đối chiếu lại kết nối quản trị. Không gỡ hoặc khởi động lại NetworkManager, SSH, agent, timer ban đầu hay đường hầm.
