package vn.quoctuan.piconnect;

import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.util.regex.*;

/** Talks to the Python Pi Connect server created by test-peer.py, on loopback only. */
public final class PythonPeer {
    static Wire.Dial dial;
    static String pin,token;
    static Wire.Response call(String method,String path,byte[] body,int expected)throws Exception{
        Wire.Response r=Wire.call(Wire.AOA,pin,token,dial,method,path,new ByteArrayInputStream(body),body.length,null,null);
        if(r.status!=expected)throw new IOException("Unexpected status "+r.status);
        return r;
    }
    static Wire.Response reject(String path,int expected)throws Exception{
        InputStream body=new InputStream(){
            public int read(){throw new AssertionError("Pi denied the upload before granting permission");}
        };
        Wire.Response r=Wire.call(Wire.AOA,pin,token,dial,"PUT",path,body,1048659,null,null);
        if(r.status!=expected)throw new IOException("Unexpected early HTTP status "+r.status);
        return r;
    }
    static String value(String body,String field)throws Exception{
        Matcher m=Pattern.compile("\""+field+"\"\\s*:\\s*\"([A-Za-z0-9_-]+)\"").matcher(body);
        if(!m.find())throw new IOException("Missing "+field);
        return m.group(1);
    }
    static byte[] encode(String text){return text.getBytes(StandardCharsets.UTF_8);}
    public static void main(String[] args)throws Exception{
        int port=Integer.parseInt(args[0]);
        dial=()->new Socket(InetAddress.getByName("127.0.0.1"),port);
        pin=Wire.fingerprint(Wire.AOA,dial);
        String start=call("POST","/v1/pair/start",encode("{\"name\":\"Android fixture\",\"method\":\"AOA\"}"),200).text();
        if(!pin.startsWith(value(start,"tag")))throw new IOException("Fingerprint mismatch");
        String id=value(start,"id");
        System.out.println("APPROVE "+id);
        BufferedReader input=new BufferedReader(new InputStreamReader(System.in,StandardCharsets.US_ASCII));
        String code=input.readLine();
        token=value(call("POST","/v1/pair/finish",encode("{\"id\":\""+id+"\",\"code\":\""+code+"\"}"),200).text(),"token");
        if(!call("GET","/v1/state",new byte[0],200).text().contains("\"control\":true"))throw new IOException("No test grant");
        byte[] data=encode("Kiểm tra liên kết Pi với điện thoại.");
        String endpoint="/v1/upload?root=pi&name=Android.txt&rid=peer_upload_once";
        String result=call("PUT",endpoint,data,200).text();
        if(!Wire.digest(data).equalsIgnoreCase(value(result,"sha256")))throw new IOException("File mismatch");
        reject(endpoint,409);
        System.out.println("DISK_LOW");
        if(!"READY".equals(input.readLine()))throw new IOException("Disk fixture");
        Wire.Response full=reject("/v1/upload?root=pi&name=NoSpace.bin&rid=peer_storage_once",507);
        if(!full.text().contains("\"error\""))throw new IOException("Missing explanation");
        System.out.println("DISK_DONE");
        if(!"READY".equals(input.readLine()))throw new IOException("Disk fixture");
        byte[] large=new byte[1048659];new java.util.Random(456).nextBytes(large);
        String receipt=call("PUT","/v1/upload?root=pi&name=Large.bin&rid=peer_large_once",large,200).text();
        if(!Wire.digest(large).equalsIgnoreCase(value(receipt,"sha256")))throw new IOException("Large file mismatch");
        call("PUT","/v1/upload?root=pi&name=Zero.txt&rid=peer_empty_once",new byte[0],200);
        ByteArrayOutputStream bytes=new ByteArrayOutputStream();
        Wire.Response download=Wire.call(Wire.AOA,pin,token,dial,"GET","/v1/download?root=pi&path=Android.txt",
            null,0,bytes,null);
        if(download.status!=200||!java.util.Arrays.equals(bytes.toByteArray(),data))throw new IOException("Download mismatch");
        System.out.println("REVOKE");
        if(!"OK".equals(input.readLine()))throw new IOException("No revoke");
        call("GET","/v1/state",new byte[0],401);
        System.out.println("PASS Java↔Python pinned HTTPS, pairing, state, UTF-8 upload, 409/507 before read, 1048659 B and empty, download, revoke");
    }
}
