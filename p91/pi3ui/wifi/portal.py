"""Provisioning UI for the temporary Pi access point only. No shell, logs or persistence."""
import html
import hmac
import ipaddress
import re
import secrets
import socket
import time
from urllib.parse import parse_qsl

IP = "192.168.4.1"
HOSTS = {IP, IP + ":80"}
ORIGINS = {"http://" + host for host in HOSTS}
AP_NET = ipaddress.ip_network("192.168.4.0/24")
MAX_HEAD, MAX_BODY = 8192, 1024
HTML = """<!doctype html><html lang="vi"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Wi-Fi của Pi</title><style>
*{box-sizing:border-box}body{background:#071326;color:#f4f8ff;font:17px/1.45 system-ui,sans-serif;
margin:0 auto;padding:24px 18px;max-width:460px}h1{font-size:26px;margin:0}
p{color:#bfd2e5}label{display:block;margin:15px 0 6px}
input,select,button{font:inherit;color:inherit;background:#122740;padding:11px;
width:100%;border-radius:12px;border:1px solid #47617b}
button{background:#53dedc;color:#062436;margin-top:20px;font-weight:bold}
input[type=checkbox]{width:20px;height:20px;vertical-align:middle;margin:0 9px 3px 0}
a{color:#53dedc}small{display:block;color:#afc7e4;margin-top:16px}
</style><main>"""


def valid_name(name):
    return (isinstance(name, str) and 1 <= len(name.encode("utf-8", "replace")) <= 32
            and not re.search(r"[\x00-\x1f\x7f\ud800-\udfff]",name))


class Portal:
    def __init__(self, ssids, *, iface="wlan0"):
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,15}", iface):
            raise ValueError("Invalid interface")
        self.names = list(dict.fromkeys(s for s in ssids if valid_name(s)))[:64]
        self.token = secrets.token_hex(24)
        self.client = self.ready = None
        self.server = socket.socket(socket.AF_INET,socket.SOCK_STREAM)
        try:
            self.server.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, iface.encode("ascii")+b"\0")
            self.server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.server.bind((IP,80))
            self.server.listen(4)
            self.server.setblocking(False)
        except Exception:
            self.server.close()
            raise

    def _drop(self):
        if self.client is not None:
            self.client.close()
        self.client = self.ready = None
        self.buf = self.reply = b""

    def close(self):
        self._drop()
        self.server.close()
        self.token = ""

    def _form(self):
        options = "".join(f'<option value="{i}">{html.escape(s)}</option>' for i,s in enumerate(self.names))
        return f"""<h1>Kết nối Wi-Fi cho Pi</h1>
<p>Chọn mạng gia đình hoặc nhập tên mạng ẩn. Nếu điện thoại báo mất Internet, hãy giữ kết nối tạm với Pi.</p>
<form method="post" action="/join" autocomplete="off" accept-charset="utf-8">
<input type="hidden" name="token" value="{self.token}">
<label for="net">Mạng tìm thấy</label>
<select id="net" name="net"><option value="">Chọn mạng Wi-Fi</option>{options}</select>
<label for="manual">Tên mạng nếu chưa có trong danh sách</label>
<input id="manual" name="manual" maxlength="32" autocapitalize="none" spellcheck="false">
<label for="pass">Mật khẩu</label>
<input id="pass" name="password" type="password" maxlength="64" autocomplete="new-password">
<label><input type="checkbox" name="open" value="1">Mạng không có mật khẩu</label>
<button type="submit">Kết nối Wi-Fi</button></form>
<small>Chỉ gửi khi đang kết nối với điểm phát tạm của Pi. Xem kết quả trên màn hình Pi.</small>"""

    def _respond(self,status,content):
        body=(HTML+content+"</main></html>").encode("utf-8")
        self.reply=(f"HTTP/1.1 {status}\r\nContent-Length: {len(body)}\r\n"
                    "Content-Type: text/html; charset=utf-8\r\nConnection: close\r\n"
                    "Cache-Control: no-store\r\nReferrer-Policy: same-origin\r\n"
                    "X-Content-Type-Options: nosniff\r\n"
                    "Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; "
                    "frame-ancestors 'none'; form-action 'self'; base-uri 'none'\r\n\r\n").encode("ascii")+body
        self.buf=b""

    def _parse(self):
        head,sep,body=self.buf.partition(b"\r\n\r\n")
        if len(head)>MAX_HEAD or len(body)>MAX_BODY:
            raise ValueError
        if not sep:
            return
        lines=head.decode("ascii").split("\r\n")
        method,path,version=lines[0].split(" ")
        if version not in ("HTTP/1.0","HTTP/1.1"):
            raise ValueError
        headers={}
        for line in lines[1:]:
            key,colon,value=line.partition(":")
            key=key.lower()
            if not colon or not re.fullmatch("[a-z0-9-]+",key) or key in headers:
                raise ValueError
            headers[key]=value.strip()
        if headers.get("host") not in HOSTS or "transfer-encoding" in headers or "expect" in headers:
            raise ValueError
        if "origin" in headers and headers["origin"] not in ORIGINS:
            raise ValueError
        if method=="GET" and path=="/" and not body and headers.get("content-length","0")=="0":
            return self._respond("200 OK",self._form())
        if method!="POST" or path!="/join" or headers.get("origin") not in ORIGINS:
            raise ValueError
        if headers.get("content-type","").lower().split(";")[0].strip()!="application/x-www-form-urlencoded":
            raise ValueError
        n=headers.get("content-length","")
        if not re.fullmatch("[0-9]{1,4}",n) or not len(body)<=int(n)<=MAX_BODY:
            raise ValueError
        if len(body)<int(n):
            return
        if re.search(rb"%(?![0-9a-fA-F]{2})",body):
            raise ValueError
        pairs=parse_qsl(body.decode("ascii"),keep_blank_values=True,strict_parsing=True,errors="strict",max_num_fields=5)
        form=dict(pairs)
        if len(form)!=len(pairs) or set(form)-{"token","net","manual","password","open"}:
            raise ValueError
        if not hmac.compare_digest(form.get("token","").encode(),self.token.encode()):
            raise ValueError
        manual,net=form.get("manual",""),form.get("net","")
        if net and not manual and re.fullmatch("[0-9]{1,2}",net) and int(net)<len(self.names):
            ssid=self.names[int(net)]
        elif not net and valid_name(manual):
            ssid=manual
        else:
            raise ValueError
        password=form.get("password","")
        if "open" in form:
            if form["open"]!="1" or password:
                raise ValueError
        elif not re.fullmatch(r"[ -~]{8,63}|[a-fA-F0-9]{64}",password):
            raise ValueError
        self._respond("200 OK","<h1>Pi đã nhận thông tin</h1><p>Pi sẽ thử kết nối. Điểm phát tạm có thể ngắt. Hãy kiểm tra kết quả trên màn hình Pi.</p>")
        self.ready=(ssid,password)

    def poll(self):
        """Nonblocking, handles at most one client. Return a tuple once the reply is sent."""
        if self.client is None:
            try:
                client,peer=self.server.accept()
            except BlockingIOError:
                return None
            if ipaddress.ip_address(peer[0]) not in AP_NET:
                client.close()
                return None
            self.client=client
            client.setblocking(False)
            self.deadline=time.monotonic()+5
            self.buf=self.reply=b""
        if time.monotonic()>self.deadline:
            self._drop()
            return None
        try:
            if not self.reply:
                part=self.client.recv(4096)
                if not part:
                    self._drop()
                    return None
                self.buf+=part
                try:
                    self._parse()
                except ValueError:
                    self._respond("400 Bad Request",'<h1>Kiểm tra lại thông tin</h1><p>Chọn đúng một mạng. Mật khẩu cần từ 8 đến 63 ký tự ASCII hoặc 64 số hệ 16. Với mạng mở, hãy đánh dấu ô không có mật khẩu.</p><a href="/">Quay lại</a>')
            if self.reply:
                sent=self.client.send(self.reply)
                self.reply=self.reply[sent:]
                if not self.reply:
                    result=self.ready
                    self._drop()
                    if result is not None:
                        self.token=secrets.token_hex(24)
                    return result
        except BlockingIOError:
            pass
        except OSError:
            self._drop()
        return None
