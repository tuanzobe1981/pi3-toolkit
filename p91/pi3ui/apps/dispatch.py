import socket as _socket, re as _re, os as _os, unicodedata as _u
def send_rows(app,rows):
    if not 1<=len(rows)<=6:raise ValueError
    lines=['H %d %d %d %d %d'%(getattr(app,'cmd',0),getattr(app,'rc',-1),getattr(app,'issue',0),
            int(getattr(app,'rc',-1)==124),bool(getattr(app,'error',False)))]
    for kind,label,act in rows:
        if kind not in ('text','input','secret','button','pair','triple'):raise ValueError
        label=''.join(c if _u.category(c)[0]!='C' else ' ' for c in label)
        if kind in ('pair','triple'):
            if label.count('|')!=act.count('|') or act.count('|')!=(1 if kind=='pair' else 2):raise ValueError
        elif kind not in ('input','secret'):label=label.replace('|',' ')
        if kind!='text' and not _re.fullmatch('[a-zA-Z0-9_|-]{1,116}',act):raise ValueError
        if len(label.encode())>=500:label=label[:120]
        lines.append(kind+'\t'+act+'\t'+label)
    return '\n'.join(lines).encode()
def _dispatch():
    if _os.geteuid()==0:raise SystemExit(1)
    ipc=_socket.socket(fileno=0)
    app=App()
    while True:
        pkt=ipc.recv(1024)
        if not pkt:return
        try:
            op,field=pkt.decode('ascii').split('\t',1)
            if not _re.fullmatch('[a-zA-Z0-9_-]{1,38}',op) or len(field)>250:raise ValueError
            data=send_rows(app,app.handle(op,field))
        except Exception:
            data='H 0 -1 0 0 1\ntext\t\tTác vụ chưa hoàn tất.\nbutton\topen\tMở lại'.encode()
        ipc.send(data)
if __name__=='__main__':_dispatch()
