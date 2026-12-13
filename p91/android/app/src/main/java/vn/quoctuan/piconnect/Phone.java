package vn.quoctuan.piconnect;

import android.app.Activity;
import android.content.*;
import android.database.Cursor;
import android.graphics.*;
import android.net.Uri;
import android.os.Build;
import android.provider.*;
import android.speech.RecognizerIntent;
import android.speech.tts.TextToSpeech;

import org.json.*;
import java.io.*;
import java.util.*;
import java.security.DigestInputStream;
import java.security.MessageDigest;
import java.util.concurrent.*;

/** URI grants are scoped to the activity. Neither raw content URIs nor Android keys enter JavaScript. */
final class Phone implements Closeable {
    static final int PICK=11,CAMERA=12,VOICE=13,SAVE=14;
    static final class Failure extends IOException{Failure(String text){super(text);}}
    static final class Item{
        String id=UUID.randomUUID().toString(),name,type;
        long size=-1;
        Uri uri;
        byte[] small;
    }
    final MainActivity host;
    final ContentResolver resolver;
    final Map<String,Item> items=Collections.synchronizedMap(new LinkedHashMap<>());
    final ExecutorService meta=Executors.newSingleThreadExecutor();
    Bridge view;
    boolean sharePending;
    private TextToSpeech tts;
    private boolean ttsReady,closed;
    private String play;
    private Uri photo;
    private String downloadId,source;
    private Bridge pending;
    private int active;
    Phone(MainActivity owner){
        host=owner;resolver=host.getContentResolver();
        File[] old=host.getCacheDir().listFiles((dir,n)->n.startsWith("piconnect-")&&n.endsWith(".part"));
        if(old!=null)for(File f:old)if(System.currentTimeMillis()-f.lastModified()>86400000L)f.delete();
    }
    void share(Intent intent){
        if(intent==null)return;
        try{
            String action=intent.getAction();
            if(Intent.ACTION_SEND.equals(action)||Intent.ACTION_SEND_MULTIPLE.equals(action)){
                // Only act on explicitly granted data. No automatic network transfer on launch.
                if((intent.getFlags()&Intent.FLAG_GRANT_READ_URI_PERMISSION)==0){
                    host.message("Ứng dụng chưa cấp quyền đọc. Hãy chọn lại tệp qua Trình chọn tệp.");return;
                }
                List<Uri> values=new ArrayList<>();
                if(Intent.ACTION_SEND.equals(action))values.add((Uri)intent.getParcelableExtra(Intent.EXTRA_STREAM));
                else{
                    ArrayList<Uri> uris=intent.getParcelableArrayListExtra(Intent.EXTRA_STREAM);
                    if(uris!=null)values.addAll(uris);
                }
                collect(values,true);
            }
        }catch(RuntimeException e){host.message("Không nhận được tệp chia sẻ.");}
    }
    private void collect(List<Uri> uris,boolean fromShare){
        Bridge selectedIn=view;
        List<Uri> list=new ArrayList<>();
        for(Uri uri:uris)if(uri!=null&&"content".equals(uri.getScheme())&&list.size()<32&&!list.contains(uri))list.add(uri);
        if(list.isEmpty()){host.message("Hãy chọn tệp từ bộ nhớ hoặc nhà cung cấp tài liệu.");return;}
        meta.execute(()->{
            List<Item> accepted=new ArrayList<>();
            for(Uri uri:list){
                Item i=new Item();i.uri=uri;
                i.name="Tai-lieu-"+i.id.substring(0,8);i.type="application/octet-stream";
                try(Cursor c=resolver.query(uri,new String[]{OpenableColumns.DISPLAY_NAME,OpenableColumns.SIZE},null,null,null)){
                    if(c!=null&&c.moveToFirst()){
                        int name=c.getColumnIndex(OpenableColumns.DISPLAY_NAME),size=c.getColumnIndex(OpenableColumns.SIZE);
                        if(name>=0&&!c.isNull(name))i.name=MainActivity.clean(c.getString(name),160).replace('/','_').replace('\\','_');
                        if(size>=0&&!c.isNull(size))i.size=c.getLong(size);
                    }
                }catch(RuntimeException ignored){}
                try{String t=resolver.getType(uri);if(t!=null)i.type=MainActivity.clean(t,80);}catch(RuntimeException ignored){}
                if(i.size<=Wire.MAX)accepted.add(i);
            }
            host.runOnUiThread(()->{
                if(closed||!fromShare&&selectedIn!=view)return;
                sharePending=fromShare;
                items.clear();for(Item i:accepted)items.put(i.id,i);
                if(view!=null)view.files();
                else host.message("Đã nhận "+accepted.size()+" tệp. Chọn Pi và nơi lưu để gửi.");
            });
        });
    }
    JSONArray list(){
        JSONArray a=new JSONArray();
        synchronized(items){
            for(Item i:items.values()){
                try{a.put(new JSONObject().put("id",i.id).put("name",i.name).put("size",i.size).put("type",i.type));}
                catch(JSONException ignored){}
            }
        }
        return a;
    }
    private boolean launch(Intent intent,int operation){
        if(active!=0||view==null)return false;
        try{
            pending=view;active=operation;host.startActivityForResult(intent,operation);return true;
        }catch(RuntimeException e){active=0;pending=null;host.message("Không có ứng dụng phù hợp hoặc chưa đủ quyền.");return false;}
    }
    void pick(){
        launch(new Intent(Intent.ACTION_OPEN_DOCUMENT).setType("*/*").addCategory(Intent.CATEGORY_OPENABLE)
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION).putExtra(Intent.EXTRA_ALLOW_MULTIPLE,true),PICK);
    }
    void voice(){
        launch(new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL,RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE,"vi-VN")
            .putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE,true)
            .putExtra(RecognizerIntent.EXTRA_PROMPT,"Nói yêu cầu cho Pi"),VOICE);
    }
    void speak(String text){
        play=MainActivity.clean(text,3600);
        if(play.isEmpty()){if(tts!=null)tts.stop();return;}
        if(tts==null){
            tts=new TextToSpeech(host.getApplicationContext(),status->host.runOnUiThread(()->{
                if(tts==null||closed)return;
                ttsReady=status==TextToSpeech.SUCCESS&&tts.setLanguage(new Locale("vi","VN"))>=0;
                if(ttsReady)tts.speak(play,TextToSpeech.QUEUE_FLUSH,null,"pi");
                else host.message("Cần giọng đọc tiếng Việt trên điện thoại.");
            }));
        }else if(ttsReady)tts.speak(play,TextToSpeech.QUEUE_FLUSH,null,"pi");
        else host.message("Chưa có giọng đọc tiếng Việt.");
    }
    void stop(){play="";if(tts!=null)tts.stop();}
    void shot(){
        if(active!=0)return;
        Intent camera=new Intent(MediaStore.ACTION_IMAGE_CAPTURE);
        try{
            if(Build.VERSION.SDK_INT>=29){
                ContentValues values=new ContentValues();
                values.put(MediaStore.Images.Media.DISPLAY_NAME,"Pi-"+System.currentTimeMillis()+".jpg");
                values.put(MediaStore.Images.Media.MIME_TYPE,"image/jpeg");
                values.put(MediaStore.Images.Media.IS_PENDING,1);
                photo=resolver.insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI,values);
                if(photo==null)throw new IOException();
                camera.putExtra(MediaStore.EXTRA_OUTPUT,photo)
                    .setClipData(ClipData.newRawUri("Pi",photo));
                camera.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION|Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
            }
            if(!launch(camera,CAMERA))deletePhoto();
        }catch(Exception e){deletePhoto();host.message("Không tạo được ảnh. Hãy dùng trình chọn ảnh.");}
    }
    private void deletePhoto(){
        if(photo!=null){try{resolver.delete(photo,null,null);}catch(Exception ignored){}photo=null;}
    }
    void save(String id,String path,String name){
        String n=MainActivity.clean(name,160).replace('/','_').replace('\\','_');
        Intent i=new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
            .setType("application/octet-stream").putExtra(Intent.EXTRA_TITLE,n.isEmpty()?"Pi":n);
        if(!launch(i,SAVE)){if(view!=null)view.fail(id,"Trình lưu tệp chưa sẵn sàng.");return;}
        downloadId=id;source=path;
    }
    void result(int action,int status,Intent data){
        if(action!=active)return;
        Bridge b=pending;pending=null;active=0;
        if(status!=Activity.RESULT_OK||b==null||b!=view){
            if(action==CAMERA)deletePhoto();
            if(b!=null&&b==view&&action==SAVE)b.fail(downloadId,"Đã hủy lưu tệp.");
            return;
        }
        try{
            if(action==PICK){
                List<Uri> chosen=new ArrayList<>();
                if(data!=null&&data.getClipData()!=null){
                    ClipData clip=data.getClipData();
                    for(int i=0;i<Math.min(32,clip.getItemCount());i++)chosen.add(clip.getItemAt(i).getUri());
                }else if(data!=null)chosen.add(data.getData());
                collect(chosen,false);
            }else if(action==CAMERA){
                if(photo!=null){
                    ContentValues v=new ContentValues();v.put(MediaStore.Images.Media.IS_PENDING,0);
                    if(resolver.update(photo,v,null,null)<1)throw new IOException();
                    collect(Collections.singletonList(photo),false);photo=null;
                }else if(data!=null&&data.getExtras()!=null){
                    Bitmap bmp=(Bitmap)data.getExtras().get("data");if(bmp==null)throw new IOException();
                    Item item=new Item();ByteArrayOutputStream out=new ByteArrayOutputStream();
                    if(!bmp.compress(Bitmap.CompressFormat.JPEG,90,out))throw new IOException();
                    item.small=out.toByteArray();item.size=item.small.length;item.type="image/jpeg";
                    item.name="Pi-"+System.currentTimeMillis()+".jpg";
                    items.clear();items.put(item.id,item);b.files();
                }
            }else if(action==VOICE&&data!=null){
                List<String> lines=data.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS);
                if(lines!=null&&!lines.isEmpty())b.event("piVoice",MainActivity.clean(lines.get(0),1800));
            }else if(action==SAVE){
                Uri uri=data==null?null:data.getData();
                if(uri==null||!"content".equals(uri.getScheme()))throw new IOException();
                String id=downloadId,path=source;
                b.task(id,()->{
                    // A provider can refuse deletion. Never remove a document solely
                    // because it was returned by an external Android application.
                    try(OutputStream output=resolver.openOutputStream(uri,"wt")){
                        if(output==null)throw new Failure("Không thể mở nơi lưu.");
                        return host.request(b.device,"GET",path,null,0,output,
                            (done,total)->b.event("piProgress",id,done,total));
                    }catch(IOException e){throw new Failure("Tải xuống chưa hoàn tất. Kiểm tra tệp dở trên điện thoại.");}
                });
            }
        }catch(Exception e){
            if(action==CAMERA)deletePhoto();
            if(action==SAVE)b.fail(downloadId,"Không mở được nơi lưu.");
            else host.message("Điện thoại chưa trả về dữ liệu hợp lệ.");
        }
    }
    private Item get(String key)throws Failure{
        Item item=items.get(key);if(item==null)throw new Failure("Hãy chọn lại tệp.");return item;
    }
    private InputStream stream(Item item)throws IOException{
        if(item.small!=null)return new ByteArrayInputStream(item.small);
        InputStream input=resolver.openInputStream(item.uri);
        if(input==null)throw new Failure("Quyền mở tệp đã hết.");
        return input;
    }
    Wire.Response upload(Bridge b,String id,String key,String path)throws Exception{
        Item item=get(key);
        File temp=null;
        try{
            if(item.size<0){
                File root=host.getCacheDir();
                long cap=Math.min(Wire.MAX,root.getUsableSpace()-(128L<<20));
                temp=File.createTempFile("piconnect-",".part",root);
                try(InputStream in=stream(item);OutputStream out=new FileOutputStream(temp)){
                    byte[] buf=new byte[65536];long done=0;int n;
                    while((n=in.read(buf))>0){
                        done+=n;
                        if(done>cap)throw new Failure("Không đủ chỗ tạm cho tệp chưa rõ dung lượng.");
                        if(Thread.currentThread().isInterrupted())throw new InterruptedIOException();
                        out.write(buf,0,n);
                    }
                }
            }
            long len=temp!=null?temp.length():item.size;
            MessageDigest hash=MessageDigest.getInstance("SHA-256");
            try(DigestInputStream in=new DigestInputStream(temp==null?stream(item):new FileInputStream(temp),hash)){
                Wire.Response r=host.request(b.device,"PUT",path,in,len,null,(done,total)->b.event("piProgress",id,done,total));
                if(r.status==200){
                    StringBuilder hex=new StringBuilder(64);
                    for(byte part:hash.digest())hex.append(String.format(Locale.ROOT,"%02x",part&255));
                    JSONObject result=new JSONObject(r.text());
                    if(!hex.toString().equals(result.optString("sha256"))||result.optLong("bytes",-1)!=len||in.read()!=-1)
                        throw new Failure("Tệp nguồn đã đổi hoặc bản gửi chưa khớp. Kiểm tra trên Pi.");
                }
                return r;
            }
        }finally{if(temp!=null)temp.delete();}
    }
    Wire.Response preview(String key)throws IOException{
        Item item=get(key);
        BitmapFactory.Options options=new BitmapFactory.Options();options.inJustDecodeBounds=true;
        try(InputStream in=stream(item)){BitmapFactory.decodeStream(in,null,options);}
        if(options.outWidth<1||options.outHeight<1||Math.max(options.outWidth,options.outHeight)>60000)
            throw new Failure("Không nhận diện được ảnh.");
        options.inJustDecodeBounds=false;options.inSampleSize=1;
        while(Math.max(options.outWidth,options.outHeight)/options.inSampleSize>1536)options.inSampleSize*=2;
        try(InputStream in=stream(item)){
            Bitmap bmp=BitmapFactory.decodeStream(in,null,options);
            if(bmp==null)throw new Failure("Không giải mã được ảnh.");
            try{
                ByteArrayOutputStream out=new ByteArrayOutputStream();
                if(!bmp.compress(Bitmap.CompressFormat.JPEG,85,out))throw new Failure("Không đọc được ảnh.");
                return new Wire.Response(200,"image/jpeg",out.toByteArray());
            }finally{bmp.recycle();}
        }
    }
    @Override public void close(){
        closed=true;stop();if(tts!=null)tts.shutdown();
        deletePhoto();items.clear();meta.shutdownNow();view=null;
    }
}
