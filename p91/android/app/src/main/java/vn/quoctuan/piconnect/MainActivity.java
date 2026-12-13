package vn.quoctuan.piconnect;

import android.app.*;
import android.content.*;
import android.content.res.Configuration;
import android.graphics.*;
import android.graphics.drawable.*;
import android.hardware.usb.UsbManager;
import android.os.*;
import android.text.*;
import android.text.method.*;
import android.view.*;
import android.view.inputmethod.EditorInfo;
import android.widget.*;

import org.json.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.*;
import static android.view.ViewGroup.LayoutParams.*;

/** Trusted, native connection and pairing screens. App assets only become active after authentication. */
public final class MainActivity extends Activity implements Routes.Listener {
    private static final int BG=0xff051521, PANEL=0xff102d42, CYAN=0xff44f2dc,
            TEXT=0xffeef7ff, SUB=0xffabc6d9, GOLD=0xffffcb72, EDGE=0xff26506a;
    private final Handler main=new Handler(Looper.getMainLooper());
    private final ExecutorService work=Executors.newFixedThreadPool(2);
    private final Map<String,String> hosts=new LinkedHashMap<>();
    private final Set<String> tried=new HashSet<>();
    private FrameLayout frame;
    private TextView status;
    private EditText entry;
    private LinearLayout devices, nearby;
    private String preferred="LAN";
    private String selected="";
    private boolean busy, loaded;
    private int epoch;
    private Store store;
    private Routes routes;
    private Phone phone;
    private Bridge bridge;
    private Store.Pi current, resume;
    private AlertDialog dialog;
    private final LinkedHashMap<String,String> names=new LinkedHashMap<>();
    private final List<Button> modes=new ArrayList<>();
    private final Runnable stopSearch=()->routes.stopDiscovery();
    @Override protected void onCreate(Bundle saved){
        super.onCreate(saved);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        frame=new FrameLayout(this);frame.setBackgroundColor(BG);
        frame.setOnApplyWindowInsetsListener((v,w)->{
            if(Build.VERSION.SDK_INT>=30){
                Insets in=w.getInsets(WindowInsets.Type.systemBars()|WindowInsets.Type.displayCutout()|WindowInsets.Type.ime());
                v.setPadding(in.left,in.top,in.right,in.bottom);
            }else v.setPadding(w.getSystemWindowInsetLeft(),w.getSystemWindowInsetTop(),
                              w.getSystemWindowInsetRight(),w.getSystemWindowInsetBottom());
            return w;
        });
        if(Build.VERSION.SDK_INT>=30)getWindow().setDecorFitsSystemWindows(false);
        setContentView(frame);
        if(Build.VERSION.SDK_INT>=33){
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT, this::handleBack);
        }
        store=new Store(this);routes=new Routes(this,this);phone=new Phone(this);
        names.put("LAN","LAN");names.put("WIFI","Wi-Fi");names.put("USB","USB IP");names.put("AOA","USB AOA");
        preferred=getPreferences(0).getString("method","LAN");
        selected=getPreferences(0).getString("address","");
        if(!names.containsKey(preferred))preferred="LAN";
        home(null);
        phone.share(getIntent());
        work.execute(()->{
            try{
                store.load();
                runOnUiThread(()->{
                    if(isDestroyed())return;
                    loaded=true;refresh();
                    if(UsbManager.ACTION_USB_ACCESSORY_ATTACHED.equals(getIntent().getAction()))routes.openUsb(true);
                    else{
                        Store.Pi old=store.last();
                        if(old!=null&&bridge==null&&!busy){
                            if(old.ip.equals(Wire.AOA))routes.openUsb(false);else reconnect(old,true);
                        }else if(bridge==null)message("Mở Ghép điện thoại trên Pi để kết nối lần đầu.");
                    }
                });
            }catch(Exception e){runOnUiThread(()->{
                if(!isDestroyed())new AlertDialog.Builder(this).setTitle("Không đọc được thiết bị đã lưu")
                    .setMessage("Có thể khóa điện thoại đã thay đổi. Bạn có muốn xóa dữ liệu ghép trên điện thoại để ghép lại?")
                    .setPositiveButton("Xóa trên điện thoại",(d,w)->{store.clear();loaded=true;refresh();})
                    .setNegativeButton("Hủy",(d,w)->finish()).setCancelable(false).show();
            });}
        });
    }
    @Override protected void onNewIntent(Intent intent){
        super.onNewIntent(intent);setIntent(intent);
        phone.share(intent);
        if(UsbManager.ACTION_USB_ACCESSORY_ATTACHED.equals(intent.getAction()))routes.openUsb(true);
    }
    @Override protected void onActivityResult(int request,int result,Intent data){
        super.onActivityResult(request,result,data);phone.result(request,result,data);
    }
    @Override protected void onResume(){
        super.onResume();
        if(routes!=null)search();
        if(bridge!=null)bridge.visible(true);
    }
    @Override protected void onPause(){
        if(routes!=null)routes.stopDiscovery();
        if(bridge!=null)bridge.visible(false);
        super.onPause();
    }
    @Override protected void onDestroy(){
        epoch++;main.removeCallbacksAndMessages(null);
        if(dialog!=null)dialog.dismiss();
        if(bridge!=null)bridge.close();
        if(phone!=null)phone.close();
        if(routes!=null)routes.close();
        work.shutdownNow();super.onDestroy();
    }
    @Override public void onBackPressed(){handleBack();}
    private void handleBack(){
        if(dialog!=null&&dialog.isShowing()){dialog.dismiss();return;}
        if(bridge!=null){bridge.back();return;}
        if(busy){epoch++;busy=false;message("Đã dừng chờ. Kiểm tra trạng thái trên Pi.");return;}
        finish();
    }
    @Override public void onConfigurationChanged(Configuration c){
        super.onConfigurationChanged(c);frame.requestApplyInsets();
    }
    void search(){
        routes.discover();main.removeCallbacks(stopSearch);main.postDelayed(stopSearch,35000);
    }
    @Override public void message(String msg){
        if(bridge!=null)Toast.makeText(this,msg,Toast.LENGTH_LONG).show();
        else if(status!=null)status.setText(msg);
    }
    @Override public void found(String name,String ip){
        if(hosts.size()<24)hosts.put(ip,clean(name,38));
        refreshNearby();
        // Only attempt a previous device's pinned TLS handshake. New adverts cannot choose credentials.
        if(resume!=null&&!busy&&bridge==null)tryNext();
    }
    @Override public void onUsb(){
        if(bridge!=null){bridge.switchTo(Wire.AOA,"AOA");return;}
        setMode("AOA");
        if(!loaded||busy)return;
        connect(Wire.AOA,"AOA");
    }
    static String clean(String raw,int max){
        if(raw==null)return "";
        String s=raw.replaceAll("[\\p{Cc}\\p{Cf}]"," ").trim();
        return s.substring(0,Math.min(max,s.length()));
    }
    int px(int n){return Math.round(n*getResources().getDisplayMetrics().density);}
    private GradientDrawable shape(int color,int border,int radius){
        GradientDrawable d=new GradientDrawable();d.setColor(color);d.setCornerRadius(px(radius));
        if(border!=0)d.setStroke(px(1),border);
        return d;
    }
    private LinearLayout box(boolean row){
        LinearLayout layout=new LinearLayout(this);
        layout.setOrientation(row?LinearLayout.HORIZONTAL:LinearLayout.VERTICAL);
        layout.setGravity(Gravity.CENTER_VERTICAL);return layout;
    }
    private <T extends View> T put(LinearLayout parent,T child,int margin){
        LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(MATCH_PARENT,WRAP_CONTENT);
        p.topMargin=px(margin);parent.addView(child,p);return child;
    }
    private TextView text(String content,int size,int color,boolean bold){
        TextView t=new TextView(this);t.setText(content);t.setTextSize(size);t.setTextColor(color);
        t.setLineSpacing(px(2),1);if(bold)t.setTypeface(Typeface.DEFAULT_BOLD);return t;
    }
    private Button button(String title,boolean primary,View.OnClickListener listener){
        Button b=new Button(this);b.setAllCaps(false);b.setText(title);b.setTextSize(15);
        b.setTypeface(Typeface.DEFAULT_BOLD);b.setMinWidth(0);b.setMinimumWidth(0);
        b.setPadding(px(8),px(11),px(8),px(11));b.setMinHeight(px(48));b.setMinimumHeight(px(48));
        b.setOnClickListener(listener);b.setStateListAnimator(null);paint(b,primary);
        return b;
    }
    private void paint(Button b,boolean primary){
        b.setTextColor(primary?BG:TEXT);
        b.setBackground(new RippleDrawable(android.content.res.ColorStateList.valueOf(0x5031f7ea),
                shape(primary?CYAN:PANEL,primary?0:EDGE,13),null));
    }
    private EditText input(String hint){
        EditText v=new EditText(this);v.setSingleLine(true);
        v.setPadding(px(15),px(12),px(12),px(12));v.setMinHeight(px(54));
        v.setHint(hint);v.setTextColor(TEXT);v.setHintTextColor(SUB);v.setTextSize(19);
        v.setBackground(shape(0xff061d2d,EDGE,12));v.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        return v;
    }
    void full(boolean active){
        if(Build.VERSION.SDK_INT>=30){
            WindowInsetsController c=getWindow().getInsetsController();
            if(c!=null){
                c.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
                if(active)c.hide(WindowInsets.Type.systemBars());else c.show(WindowInsets.Type.systemBars());
            }
        }else frame.setSystemUiVisibility(active?View.SYSTEM_UI_FLAG_FULLSCREEN|View.SYSTEM_UI_FLAG_HIDE_NAVIGATION|
                View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY:View.SYSTEM_UI_FLAG_VISIBLE);
    }
    void home(String reason){
        epoch++;resume=null;busy=false;
        if(dialog!=null){dialog.dismiss();dialog=null;}
        if(bridge!=null){
            current=bridge.device;
            bridge.close();bridge=null;
            phone.stop();full(false);
        }
        frame.removeAllViews();
        ScrollView scroll=new ScrollView(this);scroll.setFillViewport(true);
        frame.addView(scroll,new FrameLayout.LayoutParams(MATCH_PARENT,MATCH_PARENT));
        LinearLayout body=box(false);body.setGravity(Gravity.TOP);body.setPadding(px(20),px(30),px(20),px(32));
        FrameLayout inner=new FrameLayout(this);
        inner.addView(body,new FrameLayout.LayoutParams(MATCH_PARENT,WRAP_CONTENT,Gravity.CENTER_HORIZONTAL));
        inner.addOnLayoutChangeListener((v,a,b,c,d,z,x,y,w)->{
            int width=Math.min(px(610),v.getWidth());
            if(width!=body.getLayoutParams().width&&width>0){
                ViewGroup.LayoutParams p=body.getLayoutParams();p.width=width;body.setLayoutParams(p);
            }
        });
        scroll.addView(inner);
        LinearLayout heading=put(body,box(true),0);
        ImageView mark=new ImageView(this);mark.setBackground(shape(Color.WHITE,0,15));
        mark.setClipToOutline(true);mark.setContentDescription("Quốc Tuấn");mark.setImageResource(R.drawable.qt);
        heading.addView(mark,new LinearLayout.LayoutParams(px(70),px(70)));
        LinearLayout titles=box(false);titles.setPadding(px(15),0,0,0);heading.addView(titles);
        put(titles,text("Pi Connect",30,TEXT,true),0);
        put(titles,text("Công cụ kỹ thuật  ·  Pi 3B+",14,SUB,false),0);
        put(body,text("Đường kết nối",18,TEXT,true),26);
        LinearLayout row=put(body,box(true),10);
        modes.clear();
        for(String m:names.keySet()){
            Button b=button(names.get(m),false,v->setMode(m));modes.add(b);
            b.setTextSize(13);b.setPadding(px(2),px(10),px(2),px(10));
            LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(0,WRAP_CONTENT,1);
            if(modes.size()>1)p.leftMargin=px(5);row.addView(b,p);
        }
        entry=put(body,input("Nhập địa chỉ IPv4 của Pi"),16);entry.setText(selected);
        entry.setKeyListener(DigitsKeyListener.getInstance("0123456789."));
        entry.setFilters(new InputFilter[]{new InputFilter.LengthFilter(15)});
        entry.setImeOptions(EditorInfo.IME_ACTION_GO);
        entry.setOnEditorActionListener((v,id,e)->{if(id==EditorInfo.IME_ACTION_GO){go();return true;}return false;});
        put(body,button("Kết nối với Pi",true,v->go()),11);
        status=put(body,text("",14,SUB,false),14);status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        status.setMinLines(2);setMode(preferred);
        put(body,text("Pi của tôi",19,TEXT,true),20);
        devices=put(body,box(false),3);
        LinearLayout find=put(body,box(true),21);
        find.addView(text("Trong mạng",18,TEXT,true),new LinearLayout.LayoutParams(0,WRAP_CONTENT,1));
        find.addView(button("Tìm lại",false,v->{
            hosts.clear();refreshNearby();routes.stopDiscovery();main.postDelayed(this::search,550);
        }),new LinearLayout.LayoutParams(px(104),WRAP_CONTENT));
        nearby=put(body,box(false),5);
        refresh();if(reason!=null)message(reason);search();
    }
    private void go(){
        if(!loaded||busy)return;
        if("AOA".equals(preferred)){routes.openUsb(true);return;}
        connect(entry.getText().toString().trim(),preferred);
    }
    private void setMode(String mode){
        if(resume!=null){resume=null;epoch++;busy=false;}
        preferred=mode;int k=0;
        for(String s:names.keySet())paint(modes.get(k++),s.equals(mode));
        entry.setVisibility(mode.equals("AOA")?View.GONE:View.VISIBLE);
        String hint=mode.equals("AOA")?"Dùng cáp truyền dữ liệu. Bật phụ kiện AOA trên Pi rồi cấp quyền USB.":
                mode.equals("USB")?"Bật Chia sẻ kết nối USB trên điện thoại. Dùng IP của cổng USB hiển thị trên Pi.":
                mode.equals("WIFI")?"Vào Wi-Fi do Pi phát. Chọn giữ kết nối ngay cả khi Wi-Fi không có Internet.":
                "Dùng cùng mạng với Pi. Lần đầu, chọn Ghép điện thoại trên màn hình Pi.";
        message(hint);
    }
    private void refreshNearby(){
        if(nearby==null||bridge!=null)return;
        nearby.removeAllViews();
        if(hosts.isEmpty())put(nearby,text("Nếu Pi chưa hiện, nhập địa chỉ ở trên.",14,SUB,false),5);
        for(Map.Entry<String,String> item:hosts.entrySet()){
            String ip=item.getKey(),name=item.getValue();
            put(nearby,button(name+"  ·  "+ip,false,v->{
                if(preferred.equals("AOA"))setMode("LAN");
                entry.setText(ip);connect(ip,preferred);
            }),7);
        }
    }
    private void refresh(){
        if(bridge!=null)return;
        devices.removeAllViews();refreshNearby();
        if(current!=null&&store.find(current.pin)==null){
            Store.Pi previous=current;
            put(devices,button("Tiếp tục phiên  ·  "+previous.name,false,v->reconnect(previous,false)),7);
        }
        List<Store.Pi> saved=store.list();
        if(saved.isEmpty()&&current==null)put(devices,text("Chưa lưu Pi nào trên điện thoại.",14,SUB,false),7);
        for(Store.Pi pi:saved){
            LinearLayout row=put(devices,box(true),8);
            String label=pi.name+"  ·  "+pi.ip+(pi==store.last()?"\nTự kết nối":"");
            Button b=button(label,false,v->reconnect(pi,false));
            row.addView(b,new LinearLayout.LayoutParams(0,WRAP_CONTENT,1));
            LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(px(58),WRAP_CONTENT);p.leftMargin=px(6);
            Button more=button("•••",false,v->settings(pi));more.setContentDescription("Thiết lập "+pi.name);row.addView(more,p);
        }
    }
    private void settings(Store.Pi pi){
        boolean auto=pi==store.last();
        new AlertDialog.Builder(this).setTitle(pi.name+"\n"+pi.label()).setItems(
            new String[]{auto?"Tắt tự kết nối":"Tự kết nối khi mở ứng dụng","Quên trên điện thoại"},(d,k)->{
                if(k==0)persist(pi,null,!auto);
                else new AlertDialog.Builder(this).setTitle("Quên Pi trên điện thoại?")
                    .setMessage("Để thu hồi quyền hoàn toàn, hãy xóa điện thoại trong danh sách trên Pi.")
                    .setNegativeButton("Hủy",null).setPositiveButton("Quên",(q,w)->{
                        if(current!=null&&pi.pin.equals(current.pin))current=null;
                        persist(null,pi.pin,false);
                    }).show();
            }).show();
    }
    private void persist(Store.Pi pi,String remove,boolean auto){
        work.execute(()->{
            try{store.set(pi,remove,auto);runOnUiThread(()->{if(!isDestroyed())refresh();});}
            catch(Exception e){runOnUiThread(()->{if(!isDestroyed())message("Không lưu được khóa. Có thể phải ghép lại.");});}
        });
    }
    private void submit(String msg,Callable<Runnable> action){
        if(!loaded||busy)return;
        busy=true;message(msg);int ticket=++epoch;
        work.execute(()->{
            Runnable pending;
            try{pending=action.call();}
            catch(Exception e){pending=()->{
                if(resume!=null){tryNext();return;}
                message("Không kết nối được. Kiểm tra cáp, địa chỉ, thời gian trên Pi và mã nhận diện.");
                if(dialog!=null&&dialog.isShowing())Toast.makeText(this,"Kết nối gián đoạn. Kiểm tra Pi.",Toast.LENGTH_SHORT).show();
            };}
            Runnable done=pending;
            runOnUiThread(()->{if(epoch==ticket&&!isDestroyed()){busy=false;done.run();}});
        });
    }
    private void tryNext(){
        if(resume==null||busy)return;
        for(String ip:hosts.keySet())if(tried.size()<8&&tried.add(ip)){
            probe(resume.at(ip,"LAN"));return;
        }
        message("Pi chưa phản hồi. Có thể chọn đường kết nối khác hoặc nhập địa chỉ mới.");
    }
    private void reconnect(Store.Pi pi,boolean automatic){
        if(busy||!loaded)return;
        if(pi.ip.equals(Wire.AOA)){routes.openUsb(true);return;}
        resume=automatic?pi:null;tried.clear();tried.add(pi.ip);
        probe(pi);
    }
    private void probe(Store.Pi pi){
        submit("Đang kết nối lại với "+pi.name+"…",()->{
            Wire.Response r=request(pi,"GET","/v1/state",null,0,null,null);
            return ()->{resume=null;if(r.status==200)open(pi);
                else message(r.status==401?"Quyền đã hết hạn. Hãy quên Pi rồi ghép lại.":"Pi chưa nhận kết nối.");};
        });
    }
    private void connect(String ip,String mode){
        if(busy||!loaded)return;
        resume=null;
        if(!Wire.local(ip)&&!ip.equals(Wire.AOA)){message("Nhập địa chỉ IPv4 riêng đang hiển thị trên Pi.");return;}
        submit("Đang đối chiếu mã nhận diện…",()->{
            String key=Wire.fingerprint(ip,()->routes.dial(ip,mode));
            Store.Pi known=store.find(key);
            if(known!=null)return ()->probe(known.at(ip,mode));
            for(Store.Pi old:store.list())if(old.ip.equals(ip)&&!ip.equals(Wire.AOA)){
                return ()->new AlertDialog.Builder(this).setTitle("Địa chỉ này đã đổi chứng chỉ")
                    .setMessage("Không gửi khóa cũ. Chỉ ghép riêng nếu bạn đang đứng trước đúng Pi.")
                    .setPositiveButton("Ghép Pi mới",(d,w)->start(ip,mode,key)).setNegativeButton("Hủy",null).show();
            }
            return ()->start(ip,mode,key);
        });
    }
    Wire.Response request(Store.Pi device,String method,String path,InputStream stream,long length,OutputStream file,Wire.Progress progress)throws Exception{
        return Wire.call(device.ip,device.pin,device.token,()->routes.dial(device.ip,device.method),
                         method,path,stream,length,file,progress);
    }
    private Wire.Response pair(String ip,String mode,String key,String stage,JSONObject body)throws Exception{
        byte[] data=body.toString().getBytes(StandardCharsets.UTF_8);
        return Wire.call(ip,key,null,()->routes.dial(ip,mode),"POST","/v1/pair/"+stage,new ByteArrayInputStream(data),data.length,null,null);
    }
    private void start(String ip,String mode,String key){
        submit("Đang gửi yêu cầu ghép đôi…",()->{
            Wire.Response reply=pair(ip,mode,key,"start",new JSONObject().put("name",Build.MODEL).put("method",mode));
            if(reply.status/100!=2)return ()->message(reply.status==409?"Pi đang ghép thiết bị khác. Kiểm tra màn hình Pi.":"Hãy mở Ghép điện thoại trên Pi và thử lại.");
            JSONObject data=new JSONObject(reply.text());
            String id=data.getString("id");
            if(!key.substring(0,16).equalsIgnoreCase(data.getString("tag")))throw new IOException();
            return ()->challenge(ip,mode,key,id);
        });
    }
    private void challenge(String ip,String mode,String key,String id){
        LinearLayout content=box(false);content.setPadding(px(22),px(8),px(22),px(8));
        put(content,text("So sánh mã bên dưới với màn hình Pi. Nếu khớp, bấm Chấp nhận trên Pi.",15,SUB,false),4);
        TextView pin=put(content,text(key.substring(0,16),23,CYAN,true),8);
        pin.setTypeface(Typeface.MONOSPACE);pin.setGravity(Gravity.CENTER);
        CheckBox check=put(content,new CheckBox(this),8);check.setText("Hai mã nhận diện trùng nhau");
        EditText code=put(content,input("8 số trên Pi"),10);
        code.setInputType(InputType.TYPE_CLASS_NUMBER|InputType.TYPE_NUMBER_VARIATION_PASSWORD);
        code.setFilters(new InputFilter[]{new InputFilter.LengthFilter(8)});
        TextView hint=put(content,text("",14,GOLD,false),7);
        ScrollView sc=new ScrollView(this);sc.addView(content);
        AlertDialog ask=new AlertDialog.Builder(this).setTitle("Ghép điện thoại").setView(sc)
            .setPositiveButton("Xác nhận",null).setNegativeButton("Hủy",null).create();
        dialog=ask;ask.setOnDismissListener(d->{if(dialog==ask){dialog=null;busy=false;epoch++;}});
        ask.show();
        ask.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v->{
            if(busy)return;
            String entered=code.getText().toString();
            if(!check.isChecked()||!entered.matches("[0-9]{8}")){hint.setText("So sánh hai mã rồi nhập đủ 8 số.");return;}
            code.setText("");hint.setText("Đang xác thực…");
            submit("Đang ghép điện thoại…",()->{
                Wire.Response r=pair(ip,mode,key,"finish",new JSONObject().put("code",entered).put("id",id));
                if(r.status/100!=2)return ()->hint.setText(r.status==409?"Cần chấp nhận trên Pi.":"Kiểm tra mã hoặc bắt đầu ghép lại trên Pi.");
                JSONObject data=new JSONObject(r.text());
                Store.Pi pi=new Store.Pi(clean(data.getString("name"),40),key,data.getString("token"),ip,mode);
                boolean remember=data.optBoolean("remember",false);
                return ()->{ask.dismiss();if(remember)persist(pi,null,true);open(pi);};
            });
        });
    }
    private void open(Store.Pi pi){
        resume=null;current=pi;selected=pi.ip.equals(Wire.AOA)?"":pi.ip;preferred=pi.method;
        Store.Pi old=store.find(pi.pin);
        if(old!=null&&(!old.ip.equals(pi.ip)||!old.method.equals(pi.method)))persist(pi,null,old==store.last());
        getPreferences(0).edit().putString("method",pi.method).putString("address",selected).apply();
        frame.removeAllViews();
        bridge=new Bridge(this,phone,pi);
        frame.addView(bridge.web,new FrameLayout.LayoutParams(MATCH_PARENT,MATCH_PARENT));
        phone.view=bridge;
        bridge.start();search();
    }
    void routeUsb(){routes.openUsb(true);}
    void recover(Bridge requester){
        if(requester!=bridge||isDestroyed())return;
        search();requester.recover(new ArrayList<>(hosts.keySet()));
    }
}
