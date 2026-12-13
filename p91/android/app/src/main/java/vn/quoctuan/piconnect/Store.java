package vn.quoctuan.piconnect;

import android.content.*;
import android.security.keystore.*;
import android.util.Base64;

import org.json.*;
import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import java.util.*;
import javax.crypto.*;
import javax.crypto.spec.GCMParameterSpec;

final class Store {
    static final class Pi {
        final String name,pin,token,ip,method;
        Pi(String name,String pin,String token,String ip,String method){
            this.name=name;this.pin=pin;this.token=token;this.ip=ip;this.method=method;
            if(!pin.matches("[A-F0-9]{64}")||!token.matches("[A-Za-z0-9._~+/=-]{16,512}")||
                    !method.matches("WIFI|LAN|USB|AOA")||
                    !(Wire.local(ip)||ip.equals(Wire.AOA))||ip.equals(Wire.AOA)!=method.equals(Wire.AOA))
                throw new IllegalArgumentException();
        }
        Pi at(String address,String route){return new Pi(name,pin,token,address,route);}
        String label(){return pin.substring(0,16);}
        JSONObject json(boolean secret)throws JSONException{
            JSONObject info=new JSONObject().put("name",name).put("tag",label()).put("ip",ip).put("method",method);
            if(secret)info.put("pin",pin).put("token",token);
            return info;
        }
    }
    private static final String ALIAS="vn.quoctuan.piconnect.storage.v1";
    private final SharedPreferences prefs;
    private final Map<String,Pi> memory=new LinkedHashMap<>();
    private String last="";
    Store(Context context){prefs=context.getSharedPreferences("devices",Context.MODE_PRIVATE);}
    private SecretKey key()throws Exception{
        KeyStore ks=KeyStore.getInstance("AndroidKeyStore");ks.load(null);
        if(ks.containsAlias(ALIAS))return (SecretKey)ks.getKey(ALIAS,null);
        KeyGenerator g=KeyGenerator.getInstance("AES","AndroidKeyStore");
        g.init(new KeyGenParameterSpec.Builder(ALIAS,KeyProperties.PURPOSE_ENCRYPT|KeyProperties.PURPOSE_DECRYPT)
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
            .setKeySize(256).build());
        return g.generateKey();
    }
    synchronized void load()throws Exception{
        String blob=prefs.getString("v1",null);
        if(blob==null)return;
        byte[] value=Base64.decode(blob,Base64.NO_WRAP);
        Cipher c=Cipher.getInstance("AES/GCM/NoPadding");
        c.init(Cipher.DECRYPT_MODE,key(),new GCMParameterSpec(128,value,0,12));
        JSONObject data=new JSONObject(new String(c.doFinal(value,12,value.length-12),StandardCharsets.UTF_8));
        JSONArray list=data.getJSONArray("devices");
        Map<String,Pi> updated=new LinkedHashMap<>();
        for(int i=0;i<list.length();i++){
            JSONObject p=list.getJSONObject(i);
            Pi pi=new Pi(p.getString("name"),p.getString("pin"),p.getString("token"),p.getString("ip"),p.getString("method"));
            updated.put(pi.pin,pi);
        }
        memory.clear();memory.putAll(updated);last=data.optString("last","");
    }
    synchronized Pi find(String pin){return memory.get(pin);}
    synchronized Pi last(){return find(last);}
    synchronized List<Pi> list(){return new ArrayList<>(memory.values());}
    synchronized void set(Pi pi,String remove,boolean automatic)throws Exception{
        LinkedHashMap<String,Pi> next=new LinkedHashMap<>(memory);
        String auto=last;
        if(remove!=null){next.remove(remove);if(remove.equals(auto))auto="";}
        if(pi!=null){
            next.put(pi.pin,pi);
            if(automatic)auto=pi.pin;else if(auto.equals(pi.pin))auto="";
        }
        JSONArray data=new JSONArray();
        for(Pi p:next.values())data.put(p.json(true));
        byte[] bytes=new JSONObject().put("devices",data).put("last",auto).toString().getBytes(StandardCharsets.UTF_8);
        Cipher c=Cipher.getInstance("AES/GCM/NoPadding");
        c.init(Cipher.ENCRYPT_MODE,key());
        if(c.getIV().length!=12)throw new java.io.IOException();
        byte[] encrypted=c.doFinal(bytes);
        byte[] value=Arrays.copyOf(c.getIV(),12+encrypted.length);
        System.arraycopy(encrypted,0,value,12,encrypted.length);
        if(!prefs.edit().putString("v1",Base64.encodeToString(value,Base64.NO_WRAP)).commit())throw new java.io.IOException();
        memory.clear();memory.putAll(next);last=auto;
    }
    synchronized void clear(){
        prefs.edit().clear().apply();memory.clear();last="";
    }
}
