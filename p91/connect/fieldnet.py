"""NetworkManager operations for an authenticated local broker.

Only manage our own newly-created Wi-Fi profiles. A device checkpoint expires
inside NetworkManager even if this process dies. No Ethernet or bridge edits.
"""
import contextlib
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import tempfile
import threading
import time
import uuid

from . import hardware as hw
NM='org.freedesktop.NetworkManager'
ROOT='/org/freedesktop/NetworkManager'
DEV=NM+'.Device'
CON=NM+'.Settings.Connection'
ACTIVE=NM+'.Connection.Active'
STORE=Path('/var/lib/pi-connect-net')
NFT='/usr/sbin/nft'
DHCP='/usr/sbin/dnsmasq'
ROLES={'ap':'builtin_wifi','uplink':'usb_wifi'}
BROKEN='Chưa thể thao tác với NetworkManager. Kiểm tra quyền và bộ thu Wi-Fi.'
BLOCKED='Đang có phiên quản trị hoặc chuyển mạng. Giữ nguyên kết nối.'
_LOCK=threading.RLock()
_plans={}
_pending=None
_dns={}
_live={}
_stop=None

class Refuse(ValueError):pass

def need(ok,msg=BROKEN):
    if not ok:raise Refuse(msg)

def run(args,timeout=6,stdin=None):
    try:
        p=subprocess.run(args,input=stdin,stdin=None if stdin is not None else subprocess.DEVNULL,
                         check=True,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,cwd='/',env=hw.ENV,
                         encoding='utf-8',errors='replace',timeout=timeout)
        need(len(p.stdout)<1024*1024)
        return p.stdout
    except (OSError,subprocess.SubprocessError):raise Refuse(BROKEN) from None

def saved():
    if not STORE.exists():return {}
    s=STORE.lstat()
    need(stat.S_ISDIR(s.st_mode) and s.st_uid==0 and not s.st_mode&0o077)
    target=STORE/'wifi.json'
    if not target.exists():return {}
    s=target.lstat()
    need(stat.S_ISREG(s.st_mode) and s.st_uid==0 and s.st_nlink==1 and not s.st_mode&0o077 and s.st_size<16384)
    profiles=json.loads(target.read_text())
    need(isinstance(profiles,dict) and len(profiles)<=12)
    for name,r in profiles.items():
        need(hw.NIC.fullmatch(name) and r['mode'] in ROLES and name==r['ifname'] and str(uuid.UUID(r['uuid']))==r['uuid'])
        if r['mode']=='ap':need(ipaddress.IPv4Network(r['network']).prefixlen==24)
    return profiles

def save(profiles):
    STORE.mkdir(mode=0o700,exist_ok=True)
    saved()
    need(len(profiles)<=12)
    with tempfile.NamedTemporaryFile(mode='w',dir=STORE,delete=False) as f:
        json.dump(profiles,f)
        f.flush();os.fsync(f.fileno())
    os.replace(f.name,STORE/'wifi.json')
    fd=os.open(STORE,os.O_DIRECTORY|os.O_RDONLY)
    try:os.fsync(fd)
    finally:os.close(fd)

def _networks(snapshot,routes,skip=''):
    nets=[ipaddress.IPv4Interface(c).network for item in snapshot['network'] if item['ifname']!=skip for c in item['ipv4']]
    for r in routes:
        dst=r.get('dst','default')
        if r.get('dev')==skip or dst=='default' or dst=='0.0.0.0/0':continue
        nets.append(ipaddress.IPv4Network(dst,strict=False))
    return nets

def subnet(snapshot,routes):
    nets=_networks(snapshot,routes)
    for seq in ('192.168.50','192.168.71','172.27.98','10.224.53',*(f'10.249.{n}' for n in range(1,255))):
        net=ipaddress.IPv4Network(seq+'.0/24')
        if not any(n.overlaps(net) for n in nets):return str(net)
    raise Refuse('Không có dải địa chỉ riêng phù hợp cho điểm phát.')

def choose(snapshot,mode,name=''):
    need(isinstance(mode,str) and mode in ROLES and isinstance(name,str),'Chọn chế độ Wi-Fi.')
    devices=[d for d in snapshot['network'] if d['role']==ROLES[mode] and (not name or d['ifname']==name)]
    need(devices,'Chưa thấy đúng bộ Wi-Fi tích hợp.' if mode=='ap' else 'Chưa thấy USB Wi-Fi.')
    need(len(devices)==1,'Có nhiều bộ Wi-Fi. Hãy chọn đúng cổng.')
    need(hw.NIC.fullmatch(devices[0]['ifname']))
    return devices[0]

def _guard(snapshot,mode,name,peer):
    need(not Path('/run/pi3net/owned.json').exists(),BLOCKED)
    status=Path('/run/pi3ui-wifi/status')
    if status.exists():
        with status.open('rb') as f:state=f.readline(50).strip()
        need(state not in (b'ap',b'joining',b'opening',b'pending'),BLOCKED)
    if peer:
        try:ip=ipaddress.IPv4Address(peer)
        except ValueError:raise Refuse(BLOCKED) from None
        r=hw.ip_rows('route','get',str(ip),required=True)
        need(len(r)==1 and r[0].get('dev') and r[0]['dev']!=name,
             'Kết nối điện thoại đang dùng chính cổng này. Thao tác tại Pi hoặc chọn đường khác.')
    for line in run(['/usr/bin/ss','-Htnp','state','established']).splitlines():
        fields=line.split()
        if fields and fields[0]=='ESTAB':fields=fields[1:]
        need(len(fields)>=4,BLOCKED)
        if fields[2].endswith(':22') or re.search(r'"(?:sshd[^"]*|dropbear)"',line):raise Refuse(BLOCKED)
        if fields[3].endswith(':22') or re.search(r'"(?:ssh|autossh)"',line):
            need(mode=='ap' and snapshot['route'] and snapshot['route']!=name and
                 not any(row['ifname']==name and row['default'] for row in snapshot['network']),BLOCKED)

def validate(data,peer):
    mode=data.get('mode')
    status=hw.network_snapshot(True)
    nic=choose(status,mode,data.get('ifname',''));name=nic['ifname']
    _guard(status,mode,name,peer)
    need(not status['conflicts'],'Các mạng hiện bị trùng dải. Giữ kết nối hiện tại.')
    need(name not in saved() and name not in _live,'Hãy dừng hoặc quên cấu hình Pi Connect đang có trước.')
    ssid=data.get('ssid','');password=data.get('password','')
    remember=data.get('remember',False);share=data.get('share',False)
    need(isinstance(ssid,str) and isinstance(password,str) and type(remember) is type(share) is bool)
    if mode=='ap':
        ssid=ssid or 'PI3-TOOL-'+secrets.token_hex(2).upper()
        password=password or secrets.token_hex(8)
    need(ssid.strip() and ssid.isprintable() and len(ssid.encode())<=32,'Tên Wi-Fi cần từ 1 tới 32 byte.')
    need(re.fullmatch(r'[ -~]{8,63}',password),'Dùng mật khẩu WPA2 gồm 8 tới 63 ký tự ASCII.')
    need(not share or (mode=='ap' and not remember),'Chia sẻ Internet chỉ áp dụng cho phiên điểm phát tạm.')
    net=''
    if mode=='ap':
        net=subnet(status,hw.ip_rows('route','show','table','all',required=True))
        need(os.access(DHCP,os.X_OK),'Cần dnsmasq-base để cấp địa chỉ cho điện thoại.')
        if share:
            need(os.access(NFT,os.X_OK) and any(i['role']=='usb_wifi' and i['ifname']==status['route']
                 and i['link'] for i in status['network']), 'Cần nftables và đường ra USB Wi-Fi đã hoạt động.')
        else:need(hw.read(hw.PROC/'sys/net/ipv4/ip_forward')=='0','Máy đang chuyển tiếp mạng. Chưa thể bảo đảm điểm phát tách biệt.')
    return dict(mode=mode,ifname=name,ssid=ssid,password=password,remember=remember,share=share,
                network=net,mac=nic['mac'],route=status['route'],peer=peer)

def summarize(r):
    mode='Wi-Fi riêng' if r['mode']=='ap' else 'Internet qua USB Wi-Fi'
    return f"{mode} · {r['ifname']} · {r['ssid']}"+(' · '+r['network'] if r['network'] else '')+(
        ' · chia sẻ Internet' if r['share'] else '')+(' · ghi nhớ' if r['remember'] else ' · tạm thời')

def scan(name):
    nic=choose(hw.network_snapshot(True),'uplink',name)
    name=nic['ifname']
    output=run(['/usr/bin/nmcli','--wait','8','--terse','--escape','no','--fields','SIGNAL,SECURITY,SSID',
                'device','wifi','list','ifname',name,'--rescan','yes'],12)
    found={}
    for line in output.splitlines():
        try:sig,sec,ssid=line.split(':',2)
        except ValueError:continue
        if not re.fullmatch('[0-9]{1,3}',sig) or int(sig)>100 or not ssid or not ssid.isprintable() or len(ssid.encode())>32:continue
        if ssid not in found or found[ssid]['signal']<int(sig):
            found[ssid]=dict(ssid=ssid,signal=int(sig),security=hw._clean(sec,40))
    return dict(ifname=name,networks=sorted(found.values(),key=lambda v:-v['signal'])[:48])

class Bus:
    def __init__(self,name):
        import dbus
        self.d=dbus
        self.bus=dbus.SystemBus(private=True)
        self.nm=self.api(ROOT,NM)
        self.dev=self.nm.GetDeviceByIpIface(name,timeout=4)
        self.name=name
        need(self.get(self.dev,DEV,'DeviceType')==2 and self.get(self.dev,DEV,'Managed'))
    def api(self,p,i):return self.d.Interface(self.bus.get_object(NM,p),i)
    def get(self,p,i,key):return self.api(p,'org.freedesktop.DBus.Properties').Get(i,key,timeout=4)
    def active(self):return str(self.get(self.dev,DEV,'ActiveConnection'))
    def check(self,ap):
        need(int(self.get(self.dev,DEV,'State')) in (30,100),'Bộ Wi-Fi đang bận hoặc đã tắt.')
        if ap:
            need(int(self.get(self.dev,DEV+'.Wireless','WirelessCapabilities'))&64,'Bộ Wi-Fi chưa hỗ trợ điểm phát.')
        if self.active()!='/':
            p=self.get(self.active(),ACTIVE,'Connection')
            conf=self.api(p,CON).GetSettings(timeout=4)
            need(conf.get('802-11-wireless',{}).get('mode','infrastructure')=='infrastructure',
                 'Bộ phát đã hoạt động. Giữ nguyên cấu hình.')
    def checkpoint(self):
        return self.nm.CheckpointCreate(self.d.Array([self.dev],signature='o'),self.d.UInt32(115),self.d.UInt32(0),timeout=8)
    def rollback(self,c):
        response=self.nm.CheckpointRollback(c,timeout=12)
        need(response and all(int(v)==0 for v in response.values()),'Cần kiểm tra lại trạng thái mạng sau hoàn tác.')
    def finish(self,c):self.nm.CheckpointDestroy(c,timeout=6)
    def profile(self,uid):
        p=self.api(ROOT+'/Settings',NM+'.Settings').GetConnectionByUuid(uid,timeout=4)
        v=self.api(p,CON).GetSettings(timeout=4)
        ident=v['connection']
        need(ident['uuid']==uid and ident['id']=='PiConnect-'+uid and ident['interface-name']==self.name)
        return p
    def create(self,plan,uid):
        d=self.d;ap=plan['mode']=='ap'
        props={'connection':{'id':'PiConnect-'+uid,'type':'802-11-wireless','interface-name':self.name,
                            'uuid':uid,'autoconnect':d.Boolean(False)},
               '802-11-wireless':{'mode':'ap' if ap else 'infrastructure','ssid':d.ByteArray(plan['ssid'].encode())},
               '802-11-wireless-security':{'key-mgmt':'wpa-psk','psk':plan['password'],'proto':d.Array(['rsn'],signature='s')},
               'ipv6':{'method':'disabled'},'ipv4':{'may-fail':d.Boolean(False),'method':'auto'}}
        mac=str(self.get(self.dev,DEV+'.Wireless','PermHwAddress'))
        need(re.fullmatch('(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}',mac))
        props['802-11-wireless']['mac-address']=d.ByteArray(bytes.fromhex(mac.replace(':','')))
        if ap:
            prefix=ipaddress.IPv4Network(plan['network'])
            props['802-11-wireless']['band']='bg'
            props['ipv4'].update({'method':'shared' if plan['share'] else 'manual','never-default':d.Boolean(True),
                             'address-data':d.Array([d.Dictionary({'address':str(prefix[1]),'prefix':d.UInt32(24)},signature='sv')],signature='a{sv}')})
        else:
            props['ipv4']['route-metric']=d.Int64(35)
            props['ipv4']['dns-priority']=d.Int32(35)
        opts={'persist':'volatile'}
        if not plan['remember']:opts['bind-activation']='dbus-client'
        profile,active,_=self.nm.AddAndActivateConnection2(d.Dictionary(props,signature='sa{sv}'),self.dev,
                     d.ObjectPath('/'),d.Dictionary(opts,signature='sv'),timeout=12)
        limit=time.monotonic()+32
        while time.monotonic()<limit:
            phase=int(self.get(active,ACTIVE,'State'))
            if phase==2 and self.active()==str(active):return profile,props
            if phase>2:break
            time.sleep(.4)
        raise Refuse('Không kích hoạt được Wi-Fi. Kiểm tra tín hiệu và mật khẩu.')
    def persist(self,profile,props):
        d=self.d
        props['connection'].update({'autoconnect':d.Boolean(True),'autoconnect-priority':d.Int32(15)})
        self.api(profile,CON).Update2(d.Dictionary(props,signature='sa{sv}'),d.UInt32(1),d.Dictionary({},signature='sv'),timeout=8)
        need(not self.get(profile,CON,'Unsaved'))
    def current(self,uid):
        ac=self.active()
        return ac!='/' and self.get(ac,ACTIVE,'Uuid')==uid and int(self.get(ac,ACTIVE,'State'))==2
    def remove(self,uid,forget):
        profile=self.profile(uid)
        if forget:self.api(profile,CON).Delete(timeout=10)
        else:
            if self.current(uid):self.nm.DeactivateConnection(self.d.ObjectPath(self.active()),timeout=8)
    def close(self):self.bus.close()

def _dns_stop(name):
    p=_dns.pop(name,None)
    if p and p.poll() is None:
        p.terminate()
        try:p.wait(timeout=2)
        except subprocess.TimeoutExpired:p.kill();p.wait()

def _dns_start(r):
    name=r['ifname'];net=ipaddress.IPv4Network(r['network'])
    need(hw.NIC.fullmatch(name) and net.prefixlen==24 and hw.read(hw.PROC/'sys/net/ipv4/ip_forward')=='0',
         'Không bảo đảm cô lập điểm phát.')
    if name in _dns and _dns[name].poll() is None:return
    args=[DHCP,'--keep-in-foreground','--conf-file=','--port=0','--no-resolv','--no-hosts','--bind-interfaces',
          '--interface='+name,'--except-interface=lo','--pid-file=','--leasefile-ro',
          '--dhcp-range='+str(net[20])+','+str(net[179])+',255.255.255.0,1h',
          '--dhcp-option=option:router','--dhcp-option=option:dns-server','--quiet-dhcp','--log-facility=-']
    proc=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                          env=hw.ENV,cwd='/')
    _dns[name]=proc
    time.sleep(.45)
    need(proc.poll() is None,'Dịch vụ cấp IP chưa chạy được.')

def _filter(name,route,table,network):
    need(hw.NIC.fullmatch(name) and hw.NIC.fullmatch(route) and name!=route and re.fullmatch('pc90_[a-f0-9]{16}',table))
    net=ipaddress.IPv4Network(network)
    # Only established replies and public IPv4 traffic through the selected USB station.
    prefix=f'add rule inet {table} guard '
    return '\n'.join([f'create table inet {table}',
        f'add chain inet {table} guard {{ type filter hook forward priority -140; policy accept; }}',
        prefix+f'iifname "{name}" ip daddr {{ 0.0.0.0/8, 10.0.0.0/8, 100.64.0.0/10, 127.0.0.0/8, 169.254.0.0/16, 172.16.0.0/12, 192.168.0.0/16, 198.18.0.0/15, 224.0.0.0/3 }} drop',
        prefix+f'iifname "{name}" oifname "{route}" ip saddr {net} ct state {{ new, established, related }} accept',
        prefix+f'iifname "{name}" drop',
        prefix+f'iifname "{route}" oifname "{name}" ip daddr {net} ct state {{ established, related }} accept',
        prefix+f'oifname "{name}" drop',''])

def _unfilter(table):
    if table and re.fullmatch('pc90_[a-f0-9]{16}',table):run([NFT,'delete','table','inet',table])

def _verify(r):
    snapshot=hw.network_snapshot(True)
    nic=choose(snapshot,r['mode'],r['ifname'])
    need(nic['link'] and nic['ipv4'] and not snapshot['conflicts'],'Chưa có IPv4 riêng hoặc bị trùng dải.')
    if r['mode']=='ap':
        need(str(ipaddress.IPv4Network(r['network'])[1])+'/24' in nic['ipv4'] and not nic['default'])
        if r['share']:need(r['route']==snapshot['route'])
    else:need(snapshot['route']==nic['ifname'],'Đường truyền mặc định chưa qua USB Wi-Fi.')
    hw.invalidate()

def _rollback(p):
    b=p['bus'];r=p['row']
    _dns_stop(r['ifname'])
    try:
        b.rollback(p['point'])
        if p.get('wrote'):
            with contextlib.suppress(Exception):b.remove(r['uuid'],True)
            existing=saved()
            if existing.get(r['ifname'],{}).get('uuid')==r['uuid']:
                existing.pop(r['ifname']);save(existing)
        if not b.current(r['uuid']):_unfilter(p['table'])
    finally:b.close();hw.invalidate()

def _apply(data,peer):
    global _pending
    need(_pending is None,'Đã có phiên Wi-Fi cần xác nhận.')
    token=data.get('plan');need(isinstance(token,str) and token in _plans,'Kế hoạch đã hết hạn.')
    plan,until=_plans.pop(token)
    need(time.monotonic()<until and plan['peer']==peer and validate(plan,peer)==plan,
         'Thiết bị hoặc tuyến đã thay đổi. Hãy lập lại kế hoạch.')
    name=plan['ifname'];b=Bus(name)
    uid=str(uuid.uuid4())
    row={k:plan[k] for k in ('mode','ifname','ssid','remember','network','share','route')}
    row['uuid']=uid
    p=dict(bus=b,row=row,table='',pending=secrets.token_hex(12))
    try:
        b.check(row['mode']=='ap')
        p['point']=b.checkpoint()
        if row['share']:
            table='pc90_'+secrets.token_hex(8)
            run([NFT,'-f','-'],stdin=_filter(name,row['route'],table,row['network']))
            p['table']=table
        p['profile'],p['props']=b.create(plan,uid)
        _verify(row)
        if row['mode']=='ap' and not row['share']:_dns_start(row)
        p['until']=time.monotonic()+45
        _pending=p
        return dict(pending=p['pending'],seconds=45,summary=summarize(row))
    except Exception as exc:
        if 'point' in p:_rollback(p)
        else:b.close()
        if isinstance(exc,Refuse):raise
        raise Refuse(BROKEN) from None

def _finish(data):
    global _pending
    p=_pending
    need(p and data.get('pending')==p['pending'],'Phiên xác nhận không hợp lệ.')
    _pending=None
    if data['op']=='rollback' or time.monotonic()>=p['until']:
        _rollback(p)
        need(data['op']=='rollback','Đã quá 45 giây. Đã hoàn tác.')
        return dict(status='rolled_back')
    b=p['bus'];r=p['row'];name=r['ifname']
    try:
        need(b.current(r['uuid']))
        _verify(r)
        if r['mode']=='ap' and not r['share']:need(name in _dns and _dns[name].poll() is None)
        if r['remember']:
            store=saved()
            need(name not in store)
            store[name]=r;p['wrote']=True
            save(store)
            b.persist(p['profile'],p['props'])
        b.finish(p['point'])
    except Exception:
        _rollback(p)
        raise Refuse('Không lưu được cấu hình. Kiểm tra lại sau hoàn tác.') from None
    if r['remember']:b.close()
    else:_live[name]=(r,b,p['table'])
    return dict(status='confirmed',summary=summarize(r))

def ap_active():
    # Non-blocking health for the UI. Full activation checks live in status().
    return any(p.poll() is None for p in tuple(_dns.values())) or any(
        row['mode']=='ap' and row['share'] for row,b,table in tuple(_live.values()))

def _status():
    result=[]
    for name,r in {**saved(),**{n:v[0] for n,v in _live.items()}}.items():
        row={k:r[k] for k in ('mode','ifname','ssid','remember','share','network')}
        try:
            with contextlib.closing(Bus(name)) as b:row['active']=b.current(r['uuid'])
        except Exception:row['active']=False
        row['dhcp']=bool(name in _dns and _dns[name].poll() is None) if r['mode']=='ap' and not r['share'] else None
        result.append(row)
    return dict(profiles=result,pending=_pending['pending'] if _pending else '',
                seconds=max(0,int(_pending['until']-time.monotonic())) if _pending else 0)

def _remove(data,peer):
    need(not _pending,'Hãy hoàn thành phiên trước.')
    name=data.get('ifname','');mode=data.get('mode')
    if not name:
        candidates=[r['ifname'] for r in _status()['profiles'] if r['mode']==mode]
        need(len(candidates)==1,'Cần chọn đúng cổng mạng.')
        name=candidates[0]
    need(isinstance(name,str) and hw.NIC.fullmatch(name))
    tracked=saved()
    active=_live.get(name)
    rec=active[0] if active else tracked.get(name)
    need(rec and rec['mode']==mode,'Không có cấu hình Pi Connect tương ứng.')
    _guard(hw.network_snapshot(True),mode,name,peer)
    forget=data.get('forget',False)
    need(type(forget) is bool)
    b=active[1] if active else Bus(name)
    try:
        b.remove(rec['uuid'],forget)
        for i in range(10):
            if not b.current(rec['uuid']):break
            time.sleep(.2)
        need(not b.current(rec['uuid']))
        _dns_stop(name)
        if active:_unfilter(active[2]);_live.pop(name);b.close()
        if forget and name in tracked:tracked.pop(name);save(tracked)
    finally:
        if not active:b.close()
    hw.invalidate()
    return dict(status='forgotten' if forget else 'stopped')

def handle(data,peer=''):
    """Only invoke after verification of the local socket peer and the phone's control grant."""
    with _LOCK:
        try:
            need(os.geteuid()==0 and isinstance(data,dict),'Cần dịch vụ mạng cục bộ trên Pi.')
            op=data.get('op')
            if op=='status':return _status()
            if op=='scan':return scan(data.get('ifname',''))
            if op=='plan':
                need(_pending is None,'Cần hoàn tất phiên đang chạy.')
                plan=validate(data,peer)
                uid=secrets.token_hex(16)
                _plans.clear();_plans[uid]=(plan,time.monotonic()+90)
                return dict(plan=uid,expires=90,ssid=plan['ssid'],ifname=plan['ifname'],network=plan['network'],
                            password=plan['password'] if plan['mode']=='ap' else '',summary=summarize(plan))
            if op=='apply':return _apply(data,peer)
            if op in ('confirm','rollback'):return _finish(data)
            if op=='stop':return _remove(data,peer)
            raise Refuse('Thao tác mạng không hợp lệ.')
        except Refuse:raise
        except Exception:raise Refuse(BROKEN) from None

def _tick():
    global _pending
    for key in list(_plans):
        if _plans[key][1]<=time.monotonic():_plans.pop(key)
    if _pending:
        if time.monotonic()>=_pending['until']:
            p=_pending;_pending=None;_rollback(p)
        return
    # Volatile activations disappear from NetworkManager on unplug. Discard
    # only our matching handle, so a reinserted adapter can be selected again.
    for name,(r,b,table) in list(_live.items()):
        try:active=b.current(r['uuid'])
        except Exception:
            if (hw.SYS/'class/net'/name).exists():continue
            active=False
        if active:continue
        _dns_stop(name)
        with contextlib.suppress(Exception):b.close()
        _live.pop(name)
        _unfilter(table)
    for name,r in {**saved(),**{n:v[0] for n,v in _live.items()}}.items():
        if r['mode']!='ap' or r['share']:continue
        try:
            with contextlib.closing(Bus(name)) as b:
                if not b.current(r['uuid']):_dns_stop(name);continue
                _verify(r)
                _dns_start(r)
        except Exception:_dns_stop(name)

def start():
    global _stop
    with _LOCK:
        if os.geteuid()!=0 or (_stop and not _stop.is_set()):return
        _stop=threading.Event()
        def loop(stop):
            while not stop.is_set():
                with _LOCK:
                    if stop.is_set():break
                    with contextlib.suppress(Exception):_tick()
                stop.wait(3)
        threading.Thread(target=loop,args=(_stop,),name='pi-connect-net',daemon=True).start()

def close():
    global _pending
    if _stop:_stop.set()
    with _LOCK:
        _plans.clear()
        if _pending:
            with contextlib.suppress(Exception):_rollback(_pending)
            _pending=None
        for name in list(_dns):_dns_stop(name)
        for name,(r,b,table) in list(_live.items()):
            with contextlib.suppress(Exception):
                b.remove(r['uuid'],False)
                if not b.current(r['uuid']):_unfilter(table)
            b.close()
        _live.clear()
