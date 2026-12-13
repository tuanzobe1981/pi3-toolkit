package vn.quoctuan.piconnect;

import android.annotation.SuppressLint;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.res.*;
import android.graphics.*;
import android.net.Uri;
import android.os.*;
import android.util.Base64;
import android.view.*;
import android.webkit.*;
import org.json.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;

final class Bridge implements Closeable {
    private static final String ORIGIN="https://appassets.androidplatform.net/";
    private static final String CSP="default-src 'none'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; script-src 'self'; media-src blob:; connect-src 'none'; frame-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'";
    final MainActivity activity;
    final Phone phone;
    final WebView web;
    volatile Store.Pi device;
    final ThreadPoolExecutor pool=new ThreadPoolExecutor(4,4,30,TimeUnit.SECONDS,new ArrayBlockingQueue<>(18));
    private final ConcurrentMap<String,FutureTask<Void>> pending=new ConcurrentHashMap<>();
    private volatile boolean closed,ready,foreground=true;
    private final AtomicBoolean launchingBrowser=new AtomicBoolean();
    private boolean recovering;
    private long lastRecovery;
    @SuppressLint("SetJavaScriptEnabled")
    Bridge(MainActivity owner,Phone phone,Store.Pi initial){
        activity=owner;this.phone=phone;device=initial;
        web=new WebView(owner);
        web.setBackgroundColor(0xff051521);
        WebSettings s=web.getSettings();
        s.setAllowFileAccess(false);s.setAllowContentAccess(false);
        s.setAllowFileAccessFromFileURLs(false);s.setAllowUniversalAccessFromFileURLs(false);
        s.setSupportMultipleWindows(false);s.setJavaScriptCanOpenWindowsAutomatically(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setCacheMode(WebSettings.LOAD_NO_CACHE);s.setDomStorageEnabled(true);
        s.setGeolocationEnabled(false);
        s.setJavaScriptEnabled(true);s.setBuiltInZoomControls(true);s.setDisplayZoomControls(false);
        s.setMediaPlaybackRequiresUserGesture(true);
        web.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS);
        CookieManager.getInstance().setAcceptCookie(false);
        WebView.setWebContentsDebuggingEnabled(false);
        web.setWebViewClient(new WebViewClient(){
            @Override public boolean shouldOverrideUrlLoading(WebView v,WebResourceRequest request){return true;}
            @Override public boolean shouldOverrideUrlLoading(WebView v,String url){return true;}
            @Override public WebResourceResponse shouldInterceptRequest(WebView v,WebResourceRequest req){
                String url=req.getUrl().toString();
                if(!closed&&"GET".equals(req.getMethod())&&url.startsWith(ORIGIN)){
                    String rel=url.substring(ORIGIN.length());
                    if(!rel.contains("..")&&rel.matches("[a-zA-Z0-9_./-]+")){
                        String type=rel.equals("index.html")?"text/html":rel.endsWith(".js")?"application/javascript":
                                    rel.endsWith(".css")?"text/css":rel.endsWith(".webp")?"image/webp":
                                    rel.endsWith(".png")?"image/png":rel.endsWith(".svg")?"image/svg+xml":"";
                        if(!type.isEmpty())try{
                            InputStream body=rel.equals("qt.webp")?owner.getResources().openRawResource(R.drawable.qt):
                                              owner.getAssets().open(rel);
                            Map<String,String> headers=new HashMap<>();
                            headers.put("Content-Security-Policy",CSP);headers.put("Cache-Control","no-store");
                            headers.put("X-Content-Type-Options","nosniff");
                            return new WebResourceResponse(type,"UTF-8",200,"OK",headers,body);
                        }catch(IOException ignored){}
                    }
                }
                return new WebResourceResponse("text/plain","UTF-8",403,"Blocked",Collections.emptyMap(),new ByteArrayInputStream(new byte[0]));
            }
            @Override public boolean onRenderProcessGone(WebView v,RenderProcessGoneDetail details){
                owner.home("Phần hiển thị đã đóng. Có thể tiếp tục phiên đã ghép.");
                return true;
            }
        });
        web.setWebChromeClient(new WebChromeClient(){
            @Override public void onPermissionRequest(PermissionRequest req){req.deny();}
            @Override public boolean onJsConfirm(WebView w,String url,String msg,JsResult r){
                if(!url.startsWith(ORIGIN)){r.cancel();return true;}
                new android.app.AlertDialog.Builder(activity).setTitle("Xác nhận")
                    .setMessage(MainActivity.clean(msg,420))
                    .setPositiveButton("Đồng ý",(d,i)->r.confirm()).setNegativeButton("Hủy",(d,i)->r.cancel())
                    .setOnCancelListener(d->r.cancel()).show();return true;
            }
        });
        web.addJavascriptInterface(new Api(),"Pi");
    }
    void start(){web.loadUrl(ORIGIN+"index.html");}
    void visible(boolean active){
        foreground=active;
        if(active){launchingBrowser.set(false);web.onResume();}else web.onPause();
    }
    // Keep the authenticated WebView on its local assets. The external browser
    // receives a new browsing intent only, never a Pi token, cookie or file grant.
    private boolean launch(Uri destination, String browserPackage){
        Intent intent=new Intent(Intent.ACTION_VIEW,destination).addCategory(Intent.CATEGORY_BROWSABLE);
        if(browserPackage!=null)intent.setPackage(browserPackage);
        try{activity.startActivity(intent);return true;}
        catch(ActivityNotFoundException | SecurityException unavailable){return false;}
    }
    void ui(Runnable task){activity.runOnUiThread(()->{if(!closed)task.run();});}
    void back(){
        web.evaluateJavascript("typeof window.piBack==='function' ? (window.piBack(),true) : false",
                result->{if(!closed&&!"true".equals(result))activity.home(null);});
    }
    void event(String name,Object...args){
        JSONArray params=new JSONArray();
        for(Object a:args)params.put(a);
        String literals=params.toString().replace("\u2028","\\u2028").replace("\u2029","\\u2029");
        ui(()->web.evaluateJavascript("typeof window."+name+"==='function' && window."+name+".apply(null,"+literals+")",null));
    }
    void files(){if(ready){phone.sharePending=false;event("piFiles",phone.list());}}
    void fail(String id,String text){event("piReply",id,0,"{\"error\":"+JSONObject.quote(text)+"}");}
    private void send(String id,Wire.Response r){
        String value;
        if(r.type.equals("image/jpeg")||r.type.equals("image/png")||r.type.equals("image/webp"))
            value="data:"+r.type+";base64,"+Base64.encodeToString(r.data,Base64.NO_WRAP);
        else value=r.text();
        event("piReply",id,r.status,value);
    }
    interface Call{Wire.Response run()throws Exception;}
    void task(String id,Call action){
        if(closed||id==null||id.length()>100)return;
        FutureTask<Void> job=new FutureTask<Void>(()->{
            try{
                Wire.Response r=action.run();
                if(!Thread.currentThread().isInterrupted())send(id,r);
            }catch(Phone.Failure|Wire.NotReady x){fail(id,x.getMessage());}
            catch(Exception e){
                if(!Thread.currentThread().isInterrupted()){
                    fail(id,"Kết nối bị gián đoạn. Kiểm tra kết quả trên Pi trước khi thử lại.");
                    ui(()->activity.recover(this));
                }
            }
            return null;
        }){@Override protected void done(){
            pending.remove(id,this);
            if(isCancelled())fail(id,"Đã dừng chờ. Kiểm tra kết quả trên Pi.");
        }};
        if(pending.putIfAbsent(id,job)!=null)return;
        try{pool.execute(job);}catch(RejectedExecutionException e){pending.remove(id,job);fail(id,"Pi đang bận.");}
    }
    void switchTo(String ip,String mode){
        if(closed||recovering)return;
        recoverCandidate(Collections.singletonList(device.at(ip,mode)),true);
    }
    void recover(List<String> hosts){
        long now=SystemClock.elapsedRealtime();
        if(recovering||now-lastRecovery<10000)return;
        lastRecovery=now;
        List<Store.Pi> candidates=new ArrayList<>();
        for(String host:hosts)if(!host.equals(device.ip)&&candidates.size()<5)candidates.add(device.at(host,"LAN"));
        if(!candidates.isEmpty())recoverCandidate(candidates,false);
    }
    private void recoverCandidate(List<Store.Pi> candidates,boolean explicit){
        recovering=true;
        try{pool.execute(()->{
            try{
                for(Store.Pi other:candidates){
                    if(closed)return;
                    try{
                        if(activity.request(other,"GET","/v1/state",null,0,null,null).status==200){
                            device=other;
                            ui(()->{activity.message("Đã nối lại qua "+other.method);event("piRoute",other.ip,other.method);});
                            return;
                        }
                    }catch(Exception ignored){}
                }
                if(explicit)ui(()->activity.message("Không xác thực được đường kết nối mới."));
            }finally{ui(()->recovering=false);}
        });}catch(RejectedExecutionException e){recovering=false;}
    }
    public final class Api {
        // Called only by the bundled launcher's explicit submit or tap.
        @JavascriptInterface public boolean openBrowser(String url){
            String target=BrowserTarget.checked(url);
            if(target==null||closed||!ready||!foreground||!launchingBrowser.compareAndSet(false,true))return false;
            ui(()->{
                try{
                    if(!foreground||activity.isFinishing()||activity.isDestroyed()||!web.isShown())return;
                    Uri destination=Uri.parse(target);
                    if(!launch(destination,"com.android.chrome")&&!launch(destination,null))
                        activity.message("Điện thoại chưa có trình duyệt để mở trang này.");
                }catch(RuntimeException failed){
                    activity.message("Không mở được trình duyệt. Hãy thử lại.");
                }finally{
                    launchingBrowser.set(false);
                }
            });
            return true;
        }
        @JavascriptInterface public String info(){
            try{return device.json(false).toString();}catch(JSONException ignored){return "{}";}
        }
        @JavascriptInterface public void ready(){ready=true;ui(()->{if(phone.sharePending&&!phone.items.isEmpty())files();});}
        @JavascriptInterface public void request(String id,String method,String path,String json){
            if(!Wire.path(path)||!("GET".equals(method)||"POST".equals(method))||json!=null&&json.length()>(5<<20)){
                fail(id,"Đường dẫn hoặc dữ liệu không hợp lệ.");return;
            }
            task(id,()->{
                byte[] payload=method.equals("POST")?(json==null?"{}":json).getBytes(StandardCharsets.UTF_8):new byte[0];
                return activity.request(device,method,path,new ByteArrayInputStream(payload),payload.length,null,null);
            });
        }
        @JavascriptInterface public void pick(){ui(phone::pick);}
        @JavascriptInterface public void shot(){ui(phone::shot);}
        @JavascriptInterface public void upload(String id,String fileId,String path){
            if(!Wire.path(path)||!path.startsWith("/v1/upload?")){fail(id,"Sai nơi lưu tệp.");return;}
            task(id,()->phone.upload(Bridge.this,id,fileId,path));
        }
        @JavascriptInterface public void preview(String id,String fileId){task(id,()->phone.preview(fileId));}
        @JavascriptInterface public void download(String id,String path,String name){
            if(!Wire.path(path)||!path.startsWith("/v1/download?")){fail(id,"Sai địa chỉ tệp.");return;}
            ui(()->phone.save(id,path,name));
        }
        @JavascriptInterface public void voice(){ui(phone::voice);}
        @JavascriptInterface public void speak(String text){ui(()->phone.speak(text));}
        @JavascriptInterface public void vibrate(){ui(()->{
            Vibrator vib=activity.getSystemService(Vibrator.class);
            if(vib!=null&&vib.hasVibrator())vib.vibrate(VibrationEffect.createOneShot(40,VibrationEffect.DEFAULT_AMPLITUDE));
        });}
        @JavascriptInterface public void cancel(String id){if(id!=null){Future<?> f=pending.get(id);if(f!=null)f.cancel(true);}}
        @JavascriptInterface public void fullscreen(boolean on){ui(()->activity.full(on));}
        @JavascriptInterface public void home(){ui(()->activity.home(null));}
        @JavascriptInterface public void route(String ip,String mode){
            if("AOA".equals(mode))ui(()->activity.routeUsb());
            else if(Wire.local(ip)&&mode!=null&&mode.matches("USB|WIFI|LAN"))ui(()->switchTo(ip,mode));
        }
    }
    @Override public void close(){
        closed=true;
        for(Future<?> f:pending.values())f.cancel(true);
        pool.shutdownNow();
        if(phone.view==this){phone.view=null;if(!phone.sharePending)phone.items.clear();}
        web.removeJavascriptInterface("Pi");web.stopLoading();
        ViewParent parent=web.getParent();
        if(parent instanceof ViewGroup)((ViewGroup)parent).removeView(web);
        web.destroy();
    }
}
