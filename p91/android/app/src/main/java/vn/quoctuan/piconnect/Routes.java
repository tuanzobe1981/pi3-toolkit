package vn.quoctuan.piconnect;

import android.app.*;
import android.content.*;
import android.hardware.usb.*;
import android.net.*;
import android.net.nsd.*;
import android.os.*;

import java.io.*;
import java.net.*;
import java.util.*;
import java.util.concurrent.*;

/** Bind individual sockets. Never promote a camera/AP to the phone's Internet gateway. */
final class Routes implements Closeable {
    private final Activity activity;
    private final NsdManager nsd;
    private final ConnectivityManager cm;
    private final UsbManager usb;
    private final String permission;
    private final Listener listener;
    private final ArrayDeque<NsdServiceInfo> queue=new ArrayDeque<>();
    private final Set<Network> local=Collections.newSetFromMap(new ConcurrentHashMap<Network,Boolean>());
    private volatile Mux mux;
    private boolean looking,resolving,registered,closed;
    interface Listener{
        void found(String name,String ip);
        void message(String text);
        void onUsb();
    }
    Routes(Activity owner,Listener sink){
        activity=owner;listener=sink;
        permission=owner.getPackageName()+".USB_PERMISSION";
        cm=owner.getSystemService(ConnectivityManager.class);
        nsd=owner.getSystemService(NsdManager.class);
        usb=owner.getSystemService(UsbManager.class);
        IntentFilter f=new IntentFilter(permission);
        f.addAction(UsbManager.ACTION_USB_ACCESSORY_DETACHED);
        if(Build.VERSION.SDK_INT>=33)owner.registerReceiver(receiver,f,Context.RECEIVER_NOT_EXPORTED);
        else owner.registerReceiver(receiver,f);
        try{
            cm.registerNetworkCallback(new NetworkRequest.Builder().clearCapabilities()
                    .addTransportType(NetworkCapabilities.TRANSPORT_WIFI)
                    .addTransportType(NetworkCapabilities.TRANSPORT_ETHERNET).build(),callback);
            registered=true;
        }catch(RuntimeException ignored){}
    }
    private final ConnectivityManager.NetworkCallback callback=new ConnectivityManager.NetworkCallback(){
        @Override public void onAvailable(Network n){local.add(n);}
        @Override public void onLost(Network n){local.remove(n);}
    };
    private void ui(Runnable task){activity.runOnUiThread(()->{if(!closed)task.run();});}
    final NsdManager.DiscoveryListener search=new NsdManager.DiscoveryListener(){
        @Override public void onDiscoveryStarted(String t){}
        @Override public void onDiscoveryStopped(String t){ui(()->looking=false);}
        @Override public void onStartDiscoveryFailed(String t,int n){ui(()->{
            looking=false;listener.message("Không bật được tìm Pi. Hãy nhập IPv4 thủ công.");
        });}
        @Override public void onStopDiscoveryFailed(String t,int n){ui(()->looking=false);}
        @Override public void onServiceFound(NsdServiceInfo s){ui(()->{
            if(looking&&queue.size()<24){queue.offer(s);resolveNext();}
        });}
        @Override public void onServiceLost(NsdServiceInfo s){}
    };
    private void resolveNext(){
        if(resolving||!looking||queue.isEmpty())return;
        resolving=true;
        try{
            nsd.resolveService(queue.remove(),new NsdManager.ResolveListener(){
                @Override public void onResolveFailed(NsdServiceInfo s,int n){ui(()->{resolving=false;resolveNext();});}
                @Override public void onServiceResolved(NsdServiceInfo s){ui(()->{
                    resolving=false;
                    if(looking&&s.getPort()==Wire.PORT&&s.getHost() instanceof Inet4Address){
                        String ip=s.getHost().getHostAddress();
                        if(Wire.local(ip))listener.found(s.getServiceName(),ip);
                    }
                    resolveNext();
                });}
            });
        }catch(RuntimeException e){resolving=false;}
    }
    void discover(){
        if(nsd==null||looking||closed)return;
        looking=true;
        try{nsd.discoverServices("_piconnect._tcp.",NsdManager.PROTOCOL_DNS_SD,search);}
        catch(RuntimeException e){looking=false;listener.message("Chưa tìm được Pi tự động. Hãy nhập IPv4.");}
    }
    void stopDiscovery(){
        queue.clear();
        if(!looking)return;
        looking=false;
        try{nsd.stopServiceDiscovery(search);}catch(RuntimeException ignored){}
    }
    private static boolean matches(InetAddress device,InetAddress target,int prefix){
        if(!(device instanceof Inet4Address)||prefix<1||prefix>32)return false;
        byte[] a=device.getAddress(),b=target.getAddress();
        for(int k=0;k<prefix;k++)if(((a[k>>3]^b[k>>3])&(128>>(k&7)))!=0)return false;
        return !device.equals(target);
    }
    private Socket connect(InetAddress address,Network selected,InetAddress localIp)throws IOException{
        Socket s=new Socket(java.net.Proxy.NO_PROXY);
        try{
            if(selected!=null)selected.bindSocket(s);
            if(localIp!=null)s.bind(new InetSocketAddress(localIp,0));
            s.connect(new InetSocketAddress(address,Wire.PORT),3500);
            s.setTcpNoDelay(true);
            return s;
        }catch(IOException|RuntimeException ex){s.close();throw ex;}
    }
    Socket dial(String ip,String mode)throws Exception{
        if(Wire.AOA.equals(ip)){
            Mux m=mux;
            if(m==null||m.closed.get())throw new IOException("USB");
            return m.socket();
        }
        if(!Wire.local(ip))throw new IOException();
        InetAddress target=InetAddress.getByName(ip);
        // A tethering downstream frequently does not appear as an Android Network.
        if("USB".equals(mode)){
            Enumeration<NetworkInterface> devices=NetworkInterface.getNetworkInterfaces();
            while(devices!=null&&devices.hasMoreElements()){
                NetworkInterface n=devices.nextElement();
                if(!n.isUp()||n.isLoopback()||!n.getName().matches("(?i)(rndis|usb|ncm|ecm|tether).*"))continue;
                for(InterfaceAddress i:n.getInterfaceAddresses()){
                    if(matches(i.getAddress(),target,i.getNetworkPrefixLength()))return connect(target,null,i.getAddress());
                }
            }
            // Android can hide a tethering interface. Use OS routing with the same pin checks.
            return connect(target,null,null);
        }
        Set<Network> paths=new LinkedHashSet<>(local);
        try{paths.addAll(Arrays.asList(cm.getAllNetworks()));}catch(RuntimeException ignored){}
        Network best=null;int score=-1;
        for(Network n:paths){
            NetworkCapabilities cap=cm.getNetworkCapabilities(n);
            LinkProperties lp=cm.getLinkProperties(n);
            if(cap==null||lp==null||cap.hasTransport(NetworkCapabilities.TRANSPORT_VPN))continue;
            boolean wifi=cap.hasTransport(NetworkCapabilities.TRANSPORT_WIFI);
            if(!wifi&&!cap.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET))continue;
            if("WIFI".equals(mode)&&!wifi)continue;
            int rank=wifi?1:2;
            for(LinkAddress link:lp.getLinkAddresses())if(matches(link.getAddress(),target,link.getPrefixLength()))rank+=8;
            if(rank>score){score=rank;best=n;}
        }
        if(best==null&&"WIFI".equals(mode))throw new IOException("Wi-Fi");
        return connect(target,best,null);
    }
    private final BroadcastReceiver receiver=new BroadcastReceiver(){
        @Override public void onReceive(Context c,Intent intent){
            if(UsbManager.ACTION_USB_ACCESSORY_DETACHED.equals(intent.getAction())){
                if(mux!=null){mux.close();mux=null;listener.message("Đã rút cáp USB.");}
            }else if(permission.equals(intent.getAction())){
                // Check the actual permission, never trust extras in a broadcast.
                openUsb(false);
            }
        }
    };
    void openUsb(boolean request){
        try{
            Mux m=mux;
            if(m!=null&&!m.closed.get()){listener.onUsb();return;}
            UsbAccessory[] found=usb==null?null:usb.getAccessoryList();
            if(found!=null)for(UsbAccessory a:found){
                if(!"Quoc Tuan".equals(a.getManufacturer())||!"Pi Connect".equals(a.getModel())||!"1".equals(a.getVersion()))continue;
                if(!usb.hasPermission(a)){
                    if(request)usb.requestPermission(a,PendingIntent.getBroadcast(activity,4,
                            new Intent(permission).setPackage(activity.getPackageName()),
                            PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT));
                    else listener.message("Chưa cấp quyền dùng phụ kiện USB.");
                    return;
                }
                ParcelFileDescriptor fd=usb.openAccessory(a);
                if(fd==null)throw new IOException();
                Mux tunnel=new Mux(new FileInputStream(fd.getFileDescriptor()),new FileOutputStream(fd.getFileDescriptor()),fd);
                mux=tunnel;
                new Thread(()->{tunnel.receive();ui(()->{
                    if(mux==tunnel){mux=null;listener.message("Kênh USB đã đóng. Kết nối lại hoặc chọn Wi-Fi.");}
                });},"Pi-USB-receive").start();
                listener.onUsb();return;
            }
            listener.message("Chưa thấy phụ kiện Pi. Kiểm tra cáp dữ liệu và chế độ AOA trên Pi hoặc bật chia sẻ mạng qua USB.");
        }catch(IOException|RuntimeException e){listener.message("Không mở được USB. Kiểm tra quyền và cáp dữ liệu.");}
    }
    @Override public void close(){
        closed=true;stopDiscovery();
        if(registered)try{cm.unregisterNetworkCallback(callback);}catch(RuntimeException ignored){}
        if(mux!=null)mux.close();
        try{activity.unregisterReceiver(receiver);}catch(RuntimeException ignored){}
    }
}
