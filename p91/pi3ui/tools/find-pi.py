"""Lọc bản xuất JSON đã được phép từ Web SSH qua stdin, hoàn toàn ngoại tuyến.

Ví dụ CMD: python -B tools/find-pi.py < fleet-sanitized.json
Có thể tìm bằng giao diện Web SSH nếu không có bản xuất. Kết quả chỉ là
ứng viên, kể cả khi chỉ có một máy. Xác minh model và danh tính riêng.
"""
import json
import re
import sys
import unicodedata

# Match complete aliases rather than fragments like 'api' or 'printer'.
TERM = re.compile(
    r"(?<![a-z0-9])(?:rasp(?:b?err?y|bery|berry|berri|ery|i)?[ ._-]*pi|"
    r"raspberry|rasberry[ ._-]*pi|raspi|rpi|r[ ._-]+pi|pi)(?:[ ._-]*[1-5](?:[ ._-]*[ab])?[+]?)?(?![a-z0-9])")
OTHER = re.compile(r"\b(?:orange|banana|rock|nano|friendly|radxa|mango|le)[ ._-]*pi")
PRIVATE = re.compile(
    r"(?i)pass(?:word|wd|phrase)?|(?:mat[ _-]*khau)|secret|token|bearer|"
    r"credential|api[ _-]*key|private|(?<![a-z0-9])sk[-_]|eyjh|(?:\d{1,3}\.){3}\d{1,3}|"
    r"(?:[a-z0-9-]+\.)+[a-z]{2,}|[0-9a-z]{25,}")
ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}")
UUID = re.compile(r"(?i)(?:[a-f0-9]{32}|[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12})")
MAX_BYTES = 8 * 1024 * 1024


def fold(word):
    s = unicodedata.normalize("NFKD", word.casefold()).replace("đ", "d")
    return "".join(c for c in s if not unicodedata.combining(c))


def safe_name(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 80:
        return None
    clean = unicodedata.normalize("NFC", value).strip()
    if not clean or PRIVATE.search(fold(clean)):
        return None
    if not clean[0].isalnum() or not all(c.isalnum() or c in " ._-()+" for c in clean):
        return None
    return clean


def safe_id(value):
    if isinstance(value, int) and not isinstance(value, bool) and 0<=value<10**18:
        return str(value)
    if isinstance(value, str) and ID.fullmatch(value):
        if UUID.fullmatch(value) or not PRIVATE.search(value):
            return value
    return None


def online(row):
    tunnel = row.get("tunnel")
    values = (row.get("ssh_online"), tunnel.get("online") if isinstance(tunnel,dict) else None,
              row.get("online"))
    flags = {f for f in values if isinstance(f,bool)}
    if flags:
        return next(iter(flags)) if len(flags)==1 else None
    status = row.get("fleet_status")
    if status=="normal":
        return True
    if status=="offline":
        return False
    return None


def candidates(payload):
    for _ in range(3):
        if not isinstance(payload,dict):
            break
        payload=next((payload[k] for k in ("machines","result","data","items","list_machines") if k in payload),None)
    if not isinstance(payload,list):
        raise ValueError
    found=[]
    for row in payload:
        if not isinstance(row,dict) or row.get("revoked") or row.get("archived_at") or row.get("archived"):
            continue
        sources = [row]+[row[k] for k in ("info","snapshot","hardware") if isinstance(row.get(k),dict)]
        sources += [part["hardware"] for part in sources[1:] if isinstance(part.get("hardware"),dict)]
        names=[item.get(k) for item in sources for k in
               ("effective_name","display_name","name","computer_name","hostname","host_name")]
        details=[item.get(k) for item in sources for k in
                 ("model","board_model","product_name","system_model","device_model","os","platform")]
        def match(v):
            return (isinstance(v,str) and len(v)<=256 and TERM.search(fold(v))
                    and not OTHER.search(fold(v)))
        if not any(match(v) for v in names+details):
            continue
        name=next((v for v in map(safe_name,names) if v),None)
        item={"name":name, "id":safe_id(row.get("id",row.get("machine_id")))}
        flag=online(row)
        if flag is not None:
            item["online"]=flag
        found.append(item)
    state="none" if not found else "multiple" if len(found)>1 else "candidate"
    return {"status":state,"candidates":found}


def main():
    try:
        if len(sys.argv)!=1 or sys.stdin.isatty():
            raise ValueError
        blob=sys.stdin.buffer.read(MAX_BYTES+1)
        if len(blob)>MAX_BYTES:
            raise ValueError
        result=candidates(json.loads(blob.decode("utf-8-sig")))
    except (ValueError, UnicodeError, OSError, RecursionError):
        print('{"status":"invalid_input","candidates":[]}')
        return 2
    sys.stdout.buffer.write((json.dumps(result,ensure_ascii=False)+"\n").encode("utf-8"))
    return 0


if __name__=="__main__":
    sys.exit(main())
