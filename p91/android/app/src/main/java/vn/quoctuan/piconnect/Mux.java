package vn.quoctuan.piconnect;

import java.io.*;
import java.net.*;
import java.nio.ByteBuffer;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.*;

/** Multiplex pinned TLS connections over accessory bulk packets. Plain HTTP is never bridged. */
final class Mux implements Closeable {
    static final int START=1,DATA=2,END=3,MAX=8192;
    final ConcurrentHashMap<Integer,Socket> channels=new ConcurrentHashMap<>();
    final AtomicInteger counter=new AtomicInteger(100);
    final AtomicBoolean closed=new AtomicBoolean();
    final InputStream input;
    final OutputStream output;
    final Closeable device;
    Mux(InputStream in,OutputStream out,Closeable device){input=in;output=out;this.device=device;}
    static byte[] frame(int type,int id,byte[] data,int n){
        if(n<0||n>MAX||id<=0||type<START||type>END||((type==DATA)!=(n>0)))throw new IllegalArgumentException();
        ByteBuffer packet=ByteBuffer.allocate(7+n);
        packet.put((byte)type).putInt(id).putShort((short)n);
        if(n>0)packet.put(data,0,n);
        return packet.array();
    }
    interface Sink { void event(int type,int id,byte[] data)throws IOException; }
    static final class Parser{
        private final ByteBuffer pending=ByteBuffer.allocate(16384+7+MAX);
        void feed(byte[] chunk,int count,Sink target)throws IOException{
            if(count<0||count>16384)throw new IOException();
            pending.put(chunk,0,count);pending.flip();
            while(pending.remaining()>=7){
                pending.mark();
                int type=pending.get()&255,id=pending.getInt(),n=pending.getShort()&65535;
                if(type<1||type>3||n>MAX||id<=0||((type==DATA)!=(n>0)))throw new IOException();
                if(pending.remaining()<n){pending.reset();break;}
                byte[] data=new byte[n];pending.get(data);
                target.event(type,id,data);
            }
            pending.compact();
        }
    }
    private synchronized void emit(int type,int id,byte[] data,int n)throws IOException{
        if(closed.get())throw new EOFException();
        output.write(frame(type,id,data,n));
    }
    Socket socket()throws IOException{
        if(closed.get()||channels.size()>=8)throw new IOException();
        int id=counter.incrementAndGet();
        Socket local=new Socket(Proxy.NO_PROXY),relay=null;
        try(ServerSocket server=new ServerSocket(0,1,InetAddress.getLoopbackAddress())){
            server.setSoTimeout(2000);
            local.connect(server.getLocalSocketAddress(),2000);
            relay=server.accept();
            if(!relay.getRemoteSocketAddress().equals(local.getLocalSocketAddress()))throw new IOException();
            local.setTcpNoDelay(true);relay.setTcpNoDelay(true);
            channels.put(id,relay);emit(START,id,null,0);
            final Socket pipe=relay;
            new Thread(()->forward(id,pipe),"Pi-USB-send").start();
            return local;
        }catch(IOException e){
            channels.remove(id);local.close();if(relay!=null)relay.close();throw e;
        }
    }
    void forward(int id,Socket pipe){
        try{
            byte[] data=new byte[MAX];int n;
            InputStream in=pipe.getInputStream();
            while((n=in.read(data))>0&&channels.get(id)==pipe)emit(DATA,id,data,n);
        }catch(IOException ignored){}
        finally{
            if(channels.remove(id,pipe))try{emit(END,id,null,0);}catch(IOException ignored){}
            try{pipe.close();}catch(IOException ignored){}
        }
    }
    void receive(){
        byte[] chunk=new byte[16384];Parser parser=new Parser();
        try{
            int n;
            while(!closed.get()&&(n=input.read(chunk))>0){
                parser.feed(chunk,n,(type,id,data)->{
                    if(type==START)throw new IOException();
                    Socket pipe=channels.get(id);if(pipe==null)return;
                    try{
                        if(type==END){channels.remove(id,pipe);pipe.close();}
                        else pipe.getOutputStream().write(data);
                    }catch(IOException e){channels.remove(id,pipe);try{pipe.close();}catch(IOException ignored){}}
                });
            }
        }catch(IOException ignored){}
        finally{close();}
    }
    @Override public void close(){
        if(closed.getAndSet(true))return;
        try{device.close();}catch(IOException ignored){}
        for(Socket s:channels.values())try{s.close();}catch(IOException ignored){}
        channels.clear();
    }
}
