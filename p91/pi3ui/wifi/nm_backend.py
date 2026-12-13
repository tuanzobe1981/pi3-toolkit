"""Pi wlan0, NetworkManager D-Bus. Never put credentials in child processes."""
from dataclasses import dataclass
import ipaddress
import json
import re
import subprocess
import uuid

NM='org.freedesktop.NetworkManager'
ROOT='/org/freedesktop/NetworkManager'
CONN=NM+'.Settings.Connection'
ACTIVE=NM+'.Connection.Active'
DEV=NM+'.Device'
ADDR='192.168.4.1'
IFACE='wlan0'
NETWORK=ipaddress.ip_network('192.168.4.0/24')
@dataclass
class Link:
    ready:bool=False
    path:str='/'
    profile:str='/'
    ssid:str=''
    ip:str=''
    busy:bool=False

@dataclass
class Owned:
    profile:str
    path:str
    data:dict

def command(args,timeout=5):
    return subprocess.run(args,check=True,stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,stdin=subprocess.DEVNULL,
        env={'LC_ALL':'C.UTF-8','PATH':'/usr/sbin:/usr/bin:/sbin:/bin'},
        timeout=timeout).stdout.decode('utf-8','replace')

def network_guard(auto):
    """True for automatic AP, False for user-requested AP, None for station join."""
    # Fail closed if the SSH/session check or route check is unavailable.
    try:
        sockets=command(['ss','-Htnp','state','established'])
        # Always preserve SSH server sessions, including connections on
        # loopback from a reverse tunnel. An idle outbound ssh/autossh
        # alone does not veto an explicitly confirmed local change.
        for line in sockets.splitlines():
            fields=line.split()
            if fields and fields[0]=='ESTAB':fields=fields[1:]
            if len(fields)<4:return 'Chưa kiểm tra được SSH'
            if (fields[2].endswith(':22') or
                re.search(r'"(?:sshd[^"]*|dropbear)"',line) or
                (auto and (fields[3].endswith(':22') or
                           re.search(r'"(?:ssh|autossh)"',line)))):
                return 'SSH đang hoạt động'
        # Station mode does not require an unused AP subnet. In particular,
        # the AP we own may currently hold that subnet on wlan0.
        if auto is None:return ''
        for route in json.loads(command(['ip','-4','-j','route','show'])):
            dst=route.get('dst','default')
            if dst=='default':
                if auto:return 'Đang có kết nối mạng'
            elif ipaddress.ip_network(dst,strict=False).overlaps(NETWORK):
                return 'Trùng dải IP điểm phát'
        return ''
    except Exception:
        return 'Chưa kiểm tra được SSH'

def scan():
    try:
        data=command(['nmcli','--wait','8','--terse','--escape','no','--fields','SSID',
            'device','wifi','list','ifname',IFACE,'--rescan','yes'],12)
        ssids=[s for s in data.splitlines() if s and len(s.encode())<=32 and s.isprintable()]
        return list(dict.fromkeys(ssids))[:48]
    except Exception:
        return None # distinguish scan failure from a successful empty scan

@dataclass(frozen=True)
class Remembered:
    uid:str
    ssid:str
    security:str
    auto:bool
    active:bool

    @property
    def group(self):
        return self.ssid,self.security


def profile(conf,active=False,hwaddr=''):
    """Return only the fields needed for the local display."""
    conn=conf.get('connection',{})
    if (conn.get('type')!='802-11-wireless' or conn.get('interface-name','') not in ('',IFACE)
            or conn.get('controller') or conn.get('master') or conn.get('permissions')):
        return None
    wifi=conf.get('802-11-wireless',{})
    if wifi.get('mode','infrastructure') not in ('','infrastructure'):return None
    try:
        if wifi.get('mac-address') and bytes(wifi['mac-address']).hex()!=hwaddr.replace(':','').lower():
            return None
        uid=str(uuid.UUID(str(conn.get('uuid',''))))
        raw=bytes(wifi.get('ssid',b''))
        if not 1<=len(raw)<=32:return None
        name=raw.decode('utf-8')
    except (ValueError,TypeError,OverflowError):return None
    if not name.isprintable():return None
    sec=conf.get('802-11-wireless-security')
    kind='open' if sec is None else str(sec.get('key-mgmt','unknown'))
    return Remembered(uid,name,kind,bool(conn.get('autoconnect',True)),active)


def groups(profiles):
    grouped={}
    for item in sorted(profiles,key=lambda v:v.uid):
        grouped.setdefault(item.group,[]).append(item)
    return sorted(grouped.values(),key=lambda g:(not any(v.active for v in g),g[0].ssid.casefold(),
                                                  g[0].security,g[0].uid))


def desired_autoconnect(conf,profiles):
    new=profile(conf)
    if not new:raise ValueError('Unsupported station profile')
    prior=[item.auto for item in profiles if item.group==new.group and item.uid!=new.uid]
    return any(prior) if prior else new.security=='wpa-psk'


def set_auto(uid,enabled):
    if str(uuid.UUID(uid))!=uid or type(enabled) is not bool:raise ValueError('Invalid preference')
    command(['nmcli','--wait','3','connection','modify','uuid',uid,
             'connection.autoconnect','yes' if enabled else 'no'],timeout=5)


class Network:
    def __init__(self):
        import dbus
        self.d=dbus
        self.bus=dbus.SystemBus(private=True)
        self.nm=self.api(ROOT,NM)
        self.device=self.nm.GetDeviceByIpIface(IFACE,timeout=4)
        if int(self.prop(self.device,DEV,'DeviceType'))!=2:
            raise ValueError('wlan0 is not wifi')
    def api(self,path,name):
        return self.d.Interface(self.bus.get_object(NM,path),name)
    def prop(self,path,iface,key):
        return self.api(path,'org.freedesktop.DBus.Properties').Get(iface,key,timeout=4)
    def link(self):
        if not self.prop(ROOT,NM,'WirelessEnabled') or not self.prop(self.device,DEV,'Managed'):
            return Link()
        state=int(self.prop(self.device,DEV,'State'))
        if state<30:return Link()
        path=str(self.prop(self.device,DEV,'ActiveConnection'))
        link=Link(True,path,busy=state not in (30,100))
        if path=='/':return link
        link.profile=str(self.prop(path,ACTIVE,'Connection'))
        if state!=100:return link
        ipath=self.prop(self.device,DEV,'Ip4Config')
        if ipath!='/':
            for a in self.prop(ipath,NM+'.IP4Config','AddressData'):
                ip=ipaddress.ip_address(str(a['address']))
                if not (ip.is_link_local or ip.is_unspecified):
                    link.ip=str(ip)
                    break
        # No GetSecrets, do not read any passwords from existing profiles.
        conf=self.api(link.profile,CONN).GetSettings(timeout=4)
        wifi=conf.get('802-11-wireless',{})
        if wifi.get('mode')=='ap':link.busy=True
        link.ssid=bytes(wifi.get('ssid',b'')).decode('utf-8','replace')
        return link
    def create(self,ssid,password,ap,hidden=False):
        d=self.d
        uid=str(uuid.uuid4())
        props={'connection':{'id':('Pi3-Setup ' if ap else 'Pi3-WiFi ')+uid[:8],
                   'uuid':uid,'type':'802-11-wireless','interface-name':IFACE,
                   'autoconnect':d.Boolean(False),'permissions':d.Array([],signature='s')},
               '802-11-wireless':{'mode':'ap' if ap else 'infrastructure',
                   'ssid':d.ByteArray(ssid.encode('utf-8'))},
               'ipv4':{'method':'shared' if ap else 'auto','may-fail':d.Boolean(False)},
               'ipv6':{'method':'disabled' if ap else 'auto'}}
        if ap:
            props['802-11-wireless']['band']='bg'
            props['ipv4']['address-data']=d.Array(
                [d.Dictionary({'address':ADDR,'prefix':d.UInt32(24)},signature='sv')],signature='a{sv}')
            props['ipv4']['never-default']=d.Boolean(True)
        elif hidden:
            props['802-11-wireless']['hidden']=d.Boolean(True)
        if password:
            props['802-11-wireless-security']={
                'key-mgmt':'wpa-psk','psk':password,'proto':d.Array(['rsn'],signature='s')}
        opts={'persist':'volatile'}
        # The temporary AP must vanish if this service exits. The station
        # must outlive this process after Update2 commits it to disk.
        if ap:opts['bind-activation']='dbus-client'
        profile,path,_=self.nm.AddAndActivateConnection2(
            d.Dictionary(props,signature='sa{sv}'),self.device,d.ObjectPath('/'),
            d.Dictionary(opts,signature='sv'),timeout=12)
        return Owned(str(profile),str(path),props)
    def profiles(self):
        active=self.prop(self.device,DEV,'ActiveConnection')
        active_profile=str(self.prop(active,ACTIVE,'Connection')) if active!='/' else '/'
        hwaddr=str(self.prop(self.device,DEV+'.Wireless','PermHwAddress'))
        paths=self.api(ROOT+'/Settings',NM+'.Settings').ListConnections(timeout=4)
        records=[]
        for path in paths:
            info=self.api(path,'org.freedesktop.DBus.Properties').GetAll(CONN,timeout=4)
            if (info.get('Unsaved',True) or int(info.get('Flags',0))&15
                    or not str(info.get('Filename','')).startswith(('/etc/','/usr/','/var/'))):
                continue
            item=profile(self.api(path,CONN).GetSettings(timeout=4),str(path)==active_profile,hwaddr)
            if item:records.append(item)
        return records

    def remembered(self):
        return groups(self.profiles())

    def update_auto(self,uid,enabled):
        # UUID is looked up against a fresh view of the permitted profiles.
        matched=next((row for row in self.remembered()[:96] if row[0].uid==uid),None)
        if not matched:raise ValueError('Unavailable profile')
        old={item.uid:item for item in matched}
        attempted=[]
        try:
            for item in matched:
                if item.auto!=enabled:
                    attempted.append(item)
                    set_auto(item.uid,enabled)
            rows=self.remembered()
            actual=next((row for row in rows if row[0].group==matched[0].group),[])
            if {item.uid for item in actual}!=set(old) or any(item.auto!=enabled for item in actual):
                raise RuntimeError('Persistence check failed')
            return rows
        except Exception:
            for item in reversed(attempted):
                try:set_auto(item.uid,item.auto)
                except Exception:pass
            raise

    def commit(self,owned):
        d=self.d
        requested=desired_autoconnect(owned.data,self.profiles())
        owned.data['connection']['autoconnect']=d.Boolean(requested)
        owned.data['connection']['autoconnect-priority']=d.Int32(10)
        self.api(owned.profile,CONN).Update2(
            d.Dictionary(owned.data,signature='sa{sv}'),d.UInt32(1),
            d.Dictionary({},signature='sv'),timeout=12)
    def stop(self,owned):
        # Deactivate only the temporary activation path returned to this client.
        if owned and str(self.prop(self.device,DEV,'ActiveConnection'))==owned.path:
            self.nm.DeactivateConnection(self.d.ObjectPath(owned.path),timeout=6)
    def restore(self,path):
        if path!='/' and str(self.prop(self.device,DEV,'ActiveConnection'))=='/':
            self.nm.ActivateConnection(self.d.ObjectPath(path),self.device,self.d.ObjectPath('/'),timeout=10)
    def close(self):
        self.bus.close()
