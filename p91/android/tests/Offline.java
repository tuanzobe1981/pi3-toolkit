package vn.quoctuan.piconnect;

import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.security.*;
import java.util.*;
import java.util.concurrent.*;
import javax.net.ssl.*;
import javax.tools.*;
import javax.xml.parsers.DocumentBuilderFactory;
import com.sun.source.util.JavacTask;

/** Desktop tests. No Android device, USB hardware or network outside loopback. */
public final class Offline {
    interface Check{void run()throws Exception;}
    static int count;
    static void need(boolean yes){count++;if(!yes)throw new AssertionError("Check "+count);}
    static void rejects(Check f)throws Exception{
        try{f.run();}catch(IOException|IllegalArgumentException ok){count++;return;}
        throw new AssertionError("Unexpected acceptance");
    }
    static void syntax(String[] paths)throws Exception{
        JavaCompiler c=ToolProvider.getSystemJavaCompiler();
        DiagnosticCollector<JavaFileObject> log=new DiagnosticCollector<>();
        String[] sources=Arrays.copyOfRange(paths,1,paths.length);
        try(StandardJavaFileManager mgr=c.getStandardFileManager(log,Locale.ROOT,StandardCharsets.UTF_8)){
            JavacTask task=(JavacTask)c.getTask(null,mgr,log,Arrays.asList("-source","8","-proc:none","-Xlint:-options"),
                                                 null,mgr.getJavaFileObjects(sources));
            int n=0;for(Object ignored:task.parse())n++;
            for(Diagnostic<?> item:log.getDiagnostics())if(item.getKind()==Diagnostic.Kind.ERROR)throw new AssertionError(item);
            need(n==sources.length&&n>=7);
            System.out.println("PASS syntax only of "+n+" Java application sources");
        }
        for(String xml:new String[]{"AndroidManifest.xml","res/values/styles.xml","res/xml/accessory_filter.xml"})
            need(DocumentBuilderFactory.newInstance().newDocumentBuilder().parse(new File("app/src/main/"+xml)).getDocumentElement()!=null);
        System.out.println("PASS manifest, styles and accessory filter XML parsing");
    }
    static void routes(){
        for(String ip:new String[]{"192.168.1.70","172.16.0.1","172.31.255.254","10.10.1.2","169.254.6.1"})need(Wire.local(ip));
        for(String ip:new String[]{"127.0.0.1","localhost","0.0.0.0","1.1.1.1","10.0.0.01","172.32.0.3","256.7.1.1","192.168.0.2:9999","::1",null})
            need(!Wire.local(ip));
        for(String path:new String[]{"/v1/state","/v1/file/list?path=demo%2Fsample&root=Pi","/v1/image?camera=1"})
            need(Wire.path(path));
        for(String path:new String[]{"https://example.com","/v1/pair/start","/v1/../other","/v1/x\r\nBad: 1","/v1/x#","/v1/thing?a=hi space","//host","/v1/x?http://host",null})
            need(!Wire.path(path));
        System.out.println("PASS literal private IPv4, API path and header constraints");
    }
    static Wire.Response read(String response,OutputStream out)throws IOException{
        return Wire.read(new ByteArrayInputStream(response.getBytes(StandardCharsets.US_ASCII)),out,null);
    }
    static void bodies()throws Exception{
        String h="HTTP/1.1 200 OK\r\nContent-Type: application/json; charset=utf-8\r\n";
        need(read(h+"Content-Length: 2\r\n\r\n{}",null).text().equals("{}"));
        for(String value:new String[]{"-3","abc","8589934593","9000000","0\r\nContent-Length: 0","2\r\nTransfer-Encoding: chunked","3"})
            rejects(()->read(h+"Content-Length: "+value+"\r\n\r\n{}",null));
        rejects(()->read(h+"\r\n",null));
        ByteArrayOutputStream out=new ByteArrayOutputStream();
        need(read(h+"Content-Length: 4\r\n\r\nmock",out).status==200);
        need(out.toString().equals("mock"));
        need(read("HTTP/1.1 401 Unauthorized\r\nContent-Length: 2\r\n\r\n{}",out).status==401&&out.size()==4);
        final long size=(2L<<30)+128;
        final long[] done={0};
        Wire.copy(new InputStream(){
            public int read(){return -1;}
            public int read(byte[] data,int off,int n){return n;}
        },new OutputStream(){
            public void write(int b){throw new AssertionError();}
            public void write(byte[] data,int off,int n){if(n>65536)throw new AssertionError();done[0]+=n;}
        },size,null);
        need(done[0]==size);
        System.out.println("PASS bounded HTTP framing, 64 KiB writes and simulated >2 GiB transfer counters");
    }
    static InputStream asInput(String s){return new ByteArrayInputStream(s.getBytes(StandardCharsets.US_ASCII));}
    static void permission()throws Exception{
        String accept="HTTP/1.1 100 Continue\r\n\r\n";
        String success="HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\n{}";
        InputStream combined=asInput(accept+success);
        need(Wire.permission(combined)==null&&Wire.read(combined,null,null).status==200);
        for(String input:new String[]{"",success,"HTTP/1.0 100 Continue\r\n\r\n",
                "HTTP/1.1 100 Continue\r\nOther: header\r\n\r\n",
                "HTTP/1.1 103 Early Hints\r\n\r\n","HTTP/1.1 101 Switching Protocols\r\n\r\n",
                "HTTP/1.1 100 Continue\r\n","HTTP/1.1 301 Moved\r\nContent-Length: 0\r\n\r\n",
                "HTTP/1.1 507 Insufficient Storage\r\nContent-Length: 5\r\n\r\n{}"})
            rejects(()->Wire.permission(asInput(input)));
        rejects(()->Wire.permission(new InputStream(){public int read()throws IOException{throw new SocketTimeoutException();}}));
        rejects(()->Wire.read(asInput(accept),null,null));
        for(int code:new int[]{400,401,403,409,413,429,503,507}){
            Wire.Response r=Wire.permission(asInput("HTTP/1.1 "+code+" Refused\r\nContent-Length: 2\r\n\r\n{}"));
            need(r.status==code&&r.text().equals("{}"));
        }
        System.out.println("PASS pre-body check accepts only bare 100 Continue, refuses timeouts, malformed or misleading success");
    }
    static void frames()throws Exception{
        byte[] raw=new byte[8192];new Random(42).nextBytes(raw);
        ByteArrayOutputStream bytes=new ByteArrayOutputStream();
        bytes.write(Mux.frame(1,101,null,0));bytes.write(Mux.frame(2,101,raw,8192));bytes.write(Mux.frame(3,101,null,0));
        for(int block:new int[]{1,5,7,63,512,8192,16384}){
            final List<Integer> events=new ArrayList<>();
            Mux.Parser parser=new Mux.Parser();byte[] data=bytes.toByteArray();
            for(int off=0;off<data.length;off+=block){
                byte[] part=Arrays.copyOfRange(data,off,Math.min(data.length,off+block));
                parser.feed(part,part.length,(type,id,payload)->{
                    need(id==101);events.add(type);if(type==2)need(Arrays.equals(raw,payload));
                });
            }
            need(events.equals(Arrays.asList(1,2,3)));
        }
        for(byte[] bad:new byte[][]{{0,0,0,0,1,0,0},{2,0,0,0,0,0,1},{1,0,0,0,1,0,1},{2,0,0,0,1,32,1},{3,0,0,0,1,0,3}})
            rejects(()->new Mux.Parser().feed(bad,bad.length,(t,i,b)->{}));
        rejects(()->Mux.frame(2,1,new byte[9000],9000));
        System.out.println("PASS AOA fragments, joined packets, length limits and invalid channel rejection");
    }
    static void tunnel()throws Exception{
        PipedInputStream a=new PipedInputStream(32768),b=new PipedInputStream(32768);
        PipedOutputStream pi=new PipedOutputStream(a),phone=new PipedOutputStream(b);
        Mux tunnel=new Mux(a,phone,()->{pi.close();phone.close();});
        Thread reader=new Thread(tunnel::receive);reader.setDaemon(true);reader.start();
        Thread echo=new Thread(()->{
            try{
                Mux.Parser p=new Mux.Parser();byte[] piece=new byte[1500];int n;
                while((n=b.read(piece))>0)p.feed(piece,n,(type,id,payload)->{
                    if(type==2)pi.write(Mux.frame(2,id,payload,payload.length));
                });
            }catch(IOException ignored){}
        });
        echo.setDaemon(true);echo.start();
        try(Mux m=tunnel;Socket first=m.socket();Socket second=m.socket()){
            first.setSoTimeout(4000);second.setSoTimeout(4000);
            first.getOutputStream().write(8);second.getOutputStream().write(13);
            need(second.getInputStream().read()==13&&first.getInputStream().read()==8);
            byte[] data=new byte[100000],back=new byte[data.length];new Random(10).nextBytes(data);
            first.getOutputStream().write(data);
            new DataInputStream(first.getInputStream()).readFully(back);
            need(Arrays.equals(data,back));
        }
        System.out.println("PASS duplex AOA multiplexing on two independent emulated channels");
    }
    static void uploadTls(SSLContext ctx,String expected,String ip,String token)throws Exception{
        try(SSLServerSocket server=(SSLServerSocket)ctx.getServerSocketFactory().createServerSocket(0,4,InetAddress.getLoopbackAddress())){
            server.setSoTimeout(6000);
            String endpoint="/v1/upload?root=pi&name=valid.bin&rid=fixture_upload_once";
            byte[] data=new byte[1048659];new Random(123).nextBytes(data);
            FutureTask<Integer> audit=new FutureTask<>(()->{
                int n=0;
                for(int i=0;i<4;i++)try(SSLSocket socket=(SSLSocket)server.accept()){
                    socket.setSoTimeout(4000);socket.startHandshake();
                    InputStream in=socket.getInputStream();
                    if(!Wire.line(in).equals("PUT "+endpoint+" HTTP/1.1"))throw new IOException("target");
                    String line;int expect=0,size=-1;
                    while(!(line=Wire.line(in)).isEmpty()){
                        if(line.equals("Expect: 100-continue"))expect++;
                        if(line.startsWith("Content-Length: "))size=Integer.parseInt(line.substring(16));
                    }
                    if(size!=(i==3?0:data.length)||expect!=(i==3?0:1))throw new IOException("headers");
                    OutputStream out=socket.getOutputStream();
                    if(i==0){
                        out.write("HTTP/1.1 100 Continue\r\n\r\n".getBytes(StandardCharsets.US_ASCII));out.flush();
                        byte[] received=new byte[size];new DataInputStream(in).readFully(received);
                        if(!Arrays.equals(data,received))throw new IOException("body");
                    }
                    if(i==2){n++;continue;} // early EOF must not trigger a retry or send the file
                    String status=i==1?"507 Insufficient Storage":"200 OK";
                    out.write(("HTTP/1.1 "+status+"\r\nContent-Length: 2\r\n\r\n{}").getBytes(StandardCharsets.US_ASCII));out.flush();
                    if(i==1&&in.read()!=-1)throw new IOException("unexpected body");
                    n++;
                }
                return n;
            });
            Thread loop=new Thread(audit);loop.setDaemon(true);loop.start();
            Wire.Dial dial=()->new Socket(InetAddress.getLoopbackAddress(),server.getLocalPort());
            InputStream neverRead=new InputStream(){public int read(){throw new AssertionError("premature body read");}};
            need(Wire.call(ip,expected,token,dial,"PUT",endpoint,new ByteArrayInputStream(data),data.length,null,null).status==200);
            need(Wire.call(ip,expected,token,dial,"PUT",endpoint,neverRead,data.length,null,null).status==507);
            rejects(()->Wire.call(ip,expected,token,dial,"PUT",endpoint,neverRead,data.length,null,null));
            need(Wire.call(ip,expected,token,dial,"PUT",endpoint,neverRead,0,null,null).status==200);
            need(audit.get(10,TimeUnit.SECONDS)==4);
        }
        System.out.println("PASS TLS Expect with 1048659 B, 507/early EOF before file read, no retry, empty file without Expect");
    }
    static void tls(String path)throws Exception{
        KeyStore keys=KeyStore.getInstance("PKCS12");
        char[] passwd="temporary".toCharArray();
        try(InputStream in=new FileInputStream(path)){keys.load(in,passwd);}
        KeyManagerFactory km=KeyManagerFactory.getInstance(KeyManagerFactory.getDefaultAlgorithm());
        km.init(keys,passwd);
        SSLContext ctx=SSLContext.getInstance("TLS");ctx.init(km.getKeyManagers(),null,null);
        String ip="192.168.1.12",token="test_ABCDEFGHIJKLMNOPQRSTUVWXYZ";
        String expected=Wire.digest(keys.getCertificate("example").getEncoded());
        try(SSLServerSocket server=(SSLServerSocket)ctx.getServerSocketFactory().createServerSocket(0,4,InetAddress.getLoopbackAddress())){
            server.setSoTimeout(6000);
            FutureTask<List<String>> audit=new FutureTask<>(()->{
                List<String> requests=new ArrayList<>();
                for(int i=0;i<4;i++){
                    try(SSLSocket socket=(SSLSocket)server.accept()){
                        socket.setSoTimeout(4000);socket.startHandshake();
                        InputStream in=socket.getInputStream();
                        String start=Wire.line(in),line;int size=0;
                        while(!(line=Wire.line(in)).isEmpty()){
                            if(line.startsWith("Authorization:"))start+="\n"+line;
                            if(line.startsWith("Content-Length: "))size=Integer.parseInt(line.substring(16));
                        }
                        new DataInputStream(in).readFully(new byte[size]);
                        requests.add(start);
                        String result="HTTP/1.0 200 OK\r\nContent-Length: 2\r\nContent-Type: application/json\r\n\r\n{}";
                        socket.getOutputStream().write(result.getBytes(StandardCharsets.US_ASCII));
                    }catch(IOException ignored){}
                }
                return requests;
            });
            Thread loop=new Thread(audit);loop.setDaemon(true);loop.start();
            Wire.Dial dial=()->new Socket(InetAddress.getLoopbackAddress(),server.getLocalPort());
            need(Wire.fingerprint(ip,dial).equals(expected));
            rejects(()->Wire.call(ip,expected.replaceAll(".","0"),token,dial,"GET","/v1/state",null,0,null,null));
            need(Wire.call(ip,expected,null,dial,"POST","/v1/pair/start",new ByteArrayInputStream(new byte[2]),2,null,null).status==200);
            need(Wire.call(ip,expected,token,dial,"GET","/v1/state",null,0,null,null).text().equals("{}"));
            List<String> results=audit.get(10,TimeUnit.SECONDS);
            need(results.size()==2&&results.get(0).equals("POST /v1/pair/start HTTP/1.1"));
            need(results.get(1).equals("GET /v1/state HTTP/1.1\nAuthorization: Bearer "+token));
        }
        uploadTls(ctx,expected,ip,token);
        System.out.println("PASS real loopback TLS discovery, wrong certificate refusal before HTTP, pairing isolation and authenticated GET");
    }
    public static void main(String[] args)throws Exception{
        syntax(args);routes();bodies();permission();frames();tunnel();tls(args[0]);
        System.out.println("PASS "+count+" assertions. Not an APK build or hardware test.");
    }
}
