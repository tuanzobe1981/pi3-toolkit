package vn.quoctuan.piconnect;

import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.security.*;
import java.security.cert.*;
import java.util.*;
import javax.net.ssl.*;

/** One request per pinned socket. Never follow redirects, attach a platform proxy or retry writes. */
final class Wire {
    static final long MAX = 8L << 30;
    static final int PORT = 9443;
    static final String AOA="AOA";
    interface Dial { Socket open() throws Exception; }
    interface Progress { void transferred(long done,long total); }
    static final class NotReady extends IOException {
        NotReady(){super("Pi chưa xác nhận đủ điều kiện lưu tệp. Chưa gửi dữ liệu. Kiểm tra phiên bản 09.1 và đường kết nối.");}
    }
    static final class Response {
        final int status;
        final String type;
        final byte[] data;
        Response(int s,String t,byte[] d){status=s;type=t;data=d;}
        String text(){return new String(data,StandardCharsets.UTF_8);}
    }
    static String digest(byte[] bytes) throws GeneralSecurityException {
        byte[] raw=MessageDigest.getInstance("SHA-256").digest(bytes);
        StringBuilder b=new StringBuilder(64);
        for(byte v:raw)b.append(String.format(Locale.ROOT,"%02X",v&255));
        return b.toString();
    }
    static boolean local(String ip) {
        if(ip==null||!ip.matches("[0-9]{1,3}(\\.[0-9]{1,3}){3}"))return false;
        String[] p=ip.split("\\.");
        for(String v:p)if(v.length()>1&&v.startsWith("0")||Integer.parseInt(v)>255)return false;
        int a=Integer.parseInt(p[0]),b=Integer.parseInt(p[1]);
        return a==10||a==172&&b>=16&&b<=31||a==192&&b==168||a==169&&b==254;
    }
    static boolean path(String target){
        if(target==null||target.length()>4096||!target.matches("/v1/[A-Za-z0-9_/-]+(\\?[!-~]+)?"))return false;
        return !target.contains("//")&&!target.contains("#")&&!target.contains("\\")
                &&!target.startsWith("/v1/pair/")&&!target.contains("..");
    }
    static class Pin extends X509ExtendedTrustManager {
        final String expected;
        String found;
        Pin(String key){expected=key;}
        @Override public void checkServerTrusted(X509Certificate[] chain,String auth) throws CertificateException{
            if(chain==null||chain.length==0)throw new CertificateException();
            try{
                String actual=digest(chain[0].getEncoded());
                found=actual;
                if(expected==null||!actual.equals(expected))throw new CertificateException("Sai dấu xác thực.");
                chain[0].checkValidity();
            }catch(GeneralSecurityException e){throw new CertificateException(e);}
        }
        @Override public void checkClientTrusted(X509Certificate[] chain,String auth)throws CertificateException{throw new CertificateException();}
        @Override public void checkServerTrusted(X509Certificate[] c,String a,Socket s)throws CertificateException{checkServerTrusted(c,a);}
        @Override public void checkClientTrusted(X509Certificate[] c,String a,Socket s)throws CertificateException{throw new CertificateException();}
        @Override public void checkServerTrusted(X509Certificate[] c,String a,SSLEngine e)throws CertificateException{checkServerTrusted(c,a);}
        @Override public void checkClientTrusted(X509Certificate[] c,String a,SSLEngine e)throws CertificateException{throw new CertificateException();}
        @Override public X509Certificate[] getAcceptedIssuers(){return new X509Certificate[0];}
    }
    static SSLSocket secure(Socket raw,String ip,Pin pin) throws Exception{
        SSLContext c=SSLContext.getInstance("TLS");
        c.init(null,new TrustManager[]{pin},null);
        String host=AOA.equals(ip)?"127.0.0.1":ip;
        SSLSocket socket=(SSLSocket)c.getSocketFactory().createSocket(raw,host,PORT,true);
        try{
            socket.setSoTimeout(6500);
            List<String> protocols=new ArrayList<>();
            for(String s:socket.getSupportedProtocols())if(s.equals("TLSv1.2")||s.equals("TLSv1.3"))protocols.add(s);
            socket.setEnabledProtocols(protocols.toArray(new String[0]));
            socket.startHandshake();
            if(pin.expected==null||!pin.expected.equals(digest(socket.getSession().getPeerCertificates()[0].getEncoded())))
                throw new SSLPeerUnverifiedException("Sai chứng chỉ.");
            socket.setSoTimeout(45000);
            return socket;
        }catch(Exception e){try{socket.close();}catch(Exception ignored){}throw e;}
    }
    // Capture only the offered fingerprint. The unpinned handshake always fails before any HTTP data.
    static String fingerprint(String ip,Dial dial) throws Exception{
        Pin pin=new Pin(null);
        try(Socket raw=dial.open()){
            try(SSLSocket ignored=secure(raw,ip,pin)){throw new CertificateException();}
            catch(SSLException e){if(pin.found!=null)return pin.found;throw e;}
        }
    }
    static Response call(String ip,String key,String token,Dial dial,String method,String path,
                         InputStream body,long length,OutputStream file,Progress progress)throws Exception{
        boolean pairing=path.equals("/v1/pair/start")||path.equals("/v1/pair/finish");
        if(!(local(ip)||AOA.equals(ip))||key==null||!key.matches("[A-F0-9]{64}")||
            !method.matches("GET|POST|PUT")||length<0||length>MAX||length>0&&body==null||
            !(pairing?token==null&&"POST".equals(method):path(path)&&token!=null&&token.matches("[A-Za-z0-9._~+/=-]{16,512}")))
            throw new IOException("Yêu cầu không hợp lệ.");
        String host=AOA.equals(ip)?"127.0.0.1":ip;
        boolean upload=method.equals("PUT");
        if(upload&&!path.startsWith("/v1/upload?"))throw new IOException("Sai yêu cầu tải lên.");
        boolean expect=upload&&length>0;
        String headers=method+" "+path+" HTTP/1.1\r\nHost: "+host+":"+PORT+"\r\nConnection: close\r\n"+
            "Accept-Encoding: identity\r\n"+(pairing?"":"Authorization: Bearer "+token+"\r\n")+
            "Content-Type: "+(method.equals("PUT")?"application/octet-stream":"application/json")+"\r\n"+
            (expect?"Expect: 100-continue\r\n":"")+"Content-Length: "+length+"\r\n\r\n";
        try(Socket raw=dial.open();SSLSocket tls=secure(raw,ip,new Pin(key))){
            OutputStream out=tls.getOutputStream();
            BufferedInputStream in=new BufferedInputStream(tls.getInputStream());
            out.write(headers.getBytes(StandardCharsets.US_ASCII));
            if(expect){
                try{
                    out.flush();
                    tls.setSoTimeout(10000);
                    Response error=permission(in);
                    if(error!=null)return error;
                    tls.setSoTimeout(45000);
                }catch(IOException e){throw new NotReady();}
            }
            if(body!=null)copy(body,out,length,progress);
            out.flush();
            return read(in,file,progress);
        }
    }
    static String line(InputStream in)throws IOException{
        StringBuilder b=new StringBuilder();
        while(b.length()<8192){
            int x=in.read();if(x<0)throw new EOFException();
            if(x=='\r'){if(in.read()!='\n')throw new IOException();return b.toString();}
            if(x<32||x>=127)throw new IOException();
            b.append((char)x);
        }
        throw new IOException();
    }
    // A single bare 100 Continue is the only response that authorizes the body.
    // A timeout, EOF or an old server is never a reason to resend the request.
    static Response permission(InputStream in)throws IOException{
        String first=line(in);
        if(first.equals("HTTP/1.1 100 Continue")){
            if(!line(in).isEmpty())throw new IOException();
            return null;
        }
        if(!first.matches("HTTP/1\\.[01] [45][0-9]{2}( .*)?"))throw new IOException();
        return readFinal(in,first,null,null);
    }
    static Response read(InputStream in,OutputStream file,Progress progress)throws IOException{
        return readFinal(in,line(in),file,progress);
    }
    private static Response readFinal(InputStream in,String first,OutputStream file,Progress progress)throws IOException{
        if(!first.matches("HTTP/1\\.[01] [2-5][0-9]{2}( .*)?"))throw new IOException();
        int code=Integer.parseInt(first.substring(9,12));
        String type="";
        long size=-1; int count=0;
        for(;;){
            if(++count>80)throw new IOException();
            String line=line(in);
            if(line.isEmpty())break;
            int sep=line.indexOf(':');if(sep<1)throw new IOException();
            String field=line.substring(0,sep).toLowerCase(Locale.ROOT);
            String val=line.substring(sep+1).trim();
            switch(field){
                case "content-type":type=val.split(";",2)[0].toLowerCase(Locale.ROOT);break;
                case "content-length":
                    if(size!=-1||!val.matches("[0-9]{1,12}"))throw new IOException();
                    size=Long.parseLong(val);break;
                case "transfer-encoding":throw new IOException();
            }
        }
        if(code==204&&size<0)size=0;
        if(size<0||size>MAX)throw new IOException();
        if(file!=null&&code==200){
            copy(in,file,size,progress);file.flush();
            return new Response(code,"application/json",("{\"size\":"+size+"}").getBytes(StandardCharsets.UTF_8));
        }
        if(size>(6L<<20))throw new IOException();
        ByteArrayOutputStream buf=new ByteArrayOutputStream((int)size);
        copy(in,buf,size,null);
        return new Response(code,type,buf.toByteArray());
    }
    static void copy(InputStream in,OutputStream out,long size,Progress progress)throws IOException{
        byte[] block=new byte[65536];long written=0,next=0;
        while(written<size){
            if(Thread.currentThread().isInterrupted())throw new InterruptedIOException();
            int n=in.read(block,0,(int)Math.min(block.length,size-written));
            if(n<1)throw new EOFException();
            out.write(block,0,n);written+=n;
            if(progress!=null&&(written==size||System.nanoTime()>next)){
                progress.transferred(written,size);next=System.nanoTime()+200000000L;
            }
        }
    }
}
