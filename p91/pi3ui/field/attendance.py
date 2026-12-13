"""Single local attendance terminal selected by the operator. No attendance data access."""
import asyncio
import ipaddress
import re
import socket
import camera
import network_check as net


async def echo(host):
    raw=await net.command('/usr/bin/ping','-n','-4','-I','eth0','-c','3','-W','1',host,seconds=4.1)
    samples=[float(v) for v in re.findall(r'time[=<]([0-9.]+)\s*ms',raw)[:3]]
    if not samples:return False,'Ping   Không có phản hồi'
    value=('%.1f'%(sum(samples)/len(samples))).replace('.',',')
    return True,f'Ping   {len(samples)}/3 · {value} ms'


async def connection(x,host,port):
    if not port:return None,'TCP   Chưa chọn cổng'
    try:
        async with asyncio.timeout(2.3):
            with net.bound(x,socket.SOCK_STREAM) as sock:
                await asyncio.get_running_loop().sock_connect(sock,(host,port))
                if sock.getsockname()[0]!=x.addr:raise OSError()
        return True,f'TCP {port}   Đã kết nối'
    except ConnectionRefusedError:
        return False,f'TCP {port}   Bị từ chối'
    except TimeoutError:
        return False,f'TCP {port}   Hết thời gian'
    except (ValueError,OSError):
        return False,f'TCP {port}   Không kết nối'


async def check(host,port,direct,publish):
    addr=ipaddress.IPv4Address(host)
    if not any(addr in r for r in camera.PRIVATE) or not 0<=port<=65535:
        publish('error',0,['Kiểm tra địa chỉ IP và cổng'])
        return
    title='LAN · Máy chấm công'
    pline='IP máy   '+host
    publish('busy',0,[title,pline,'Đang kiểm tra cáp LAN...'])
    async with asyncio.timeout(11):
        for _ in range(16 if direct else 1):
            x=await net.sample('eth0')
            if x.online or not direct:break
            await asyncio.sleep(.2)
        if x.link!='up':
            publish('error',0,[title,pline,'Chưa có liên kết LAN','Kiểm tra cáp và nguồn máy'])
            return
        head=[title,'IP Pi   '+(x.addr+'/'+str(x.prefix) if x.addr else 'Chưa có'),pline]
        if not x.online or not camera._direct(host,True,x.addr):
            publish('error',0,head+['Cần IP cùng mạng qua LAN','Kiểm tra địa chỉ và cáp'])
            return
        publish('busy',0,head+['Đang chờ phản hồi...'])
        (pong,ms),(tcp,svc)=await asyncio.gather(echo(host),connection(x,host,port))
        after=await net.sample('eth0')
        if x.key!=after.key or not camera._direct(host,True,x.addr):
            publish('error',0,[title,'Kết nối LAN đã thay đổi','Kiểm tra cáp rồi thử lại'])
            return
        if tcp:note='Chỉ xác nhận kết nối TCP'
        elif pong and tcp is None:note='Có phản hồi từ địa chỉ này'
        elif pong:note='Kiểm tra cổng TCP trên máy'
        else:note='Kiểm tra IP và cài đặt máy'
        publish('ok' if tcp or (tcp is None and pong) else 'warn',0,head+[ms,svc,note])
