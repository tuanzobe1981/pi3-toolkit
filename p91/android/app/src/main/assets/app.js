'use strict';
const $=id=>document.getElementById(id), root=$('view');
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const labels={web:'Web trên điện thoại',apps:'Ứng dụng',devices:'Thiết bị',extras:'Tiện ích',settings:'Cài đặt',lan:'Cáp LAN',calendar:'Lịch âm dương',calc:'Máy tính cầm tay',home:'Tổng quan',camera:'Camera IP',files:'Tệp',tasks:'Tác vụ',tools:'Công cụ',network:'Kết nối',usb:'Thiết bị USB',paper:'In và quét',ai:'Trợ lý kỹ thuật',screen:'Màn hình 3,5″'};
const shapes={
keyboard:'M2 5H22V19H2ZM6 9h.1M10 9h.1M14 9h.1M18 9h.1M6 12h.1M10 12h.1M14 12h.1M18 12h.1M9 15h6',
lamp:'M8 16Q8 14 6 12A7 7 0 1 1 18 12Q16 14 16 16ZM9 19H15M10 22H14',
home:'M3 11 12 3 21 11V21H14V14H10V21H3Z',camera:'M3 7H6L8 4H16L18 7H21V20H3Z M16 13 A4 4 0 1 1 8 13 A4 4 0 1 1 16 13',
files:'M3 5H10L12 8H21V20H3ZM3 10H21',tasks:'M3 6L5 8 9 4M12 6H21M3 13L5 15 9 11M12 13H21M3 20H21',
network:'M2 9Q12 0 22 9M5 13Q12 6 19 13M8 17Q12 13 16 17M12 20h.2',
usb:'M8 4V1M16 4V1M6 5H18V12Q18 16 12 16Q6 16 6 12ZM12 16V22M10 9H14',
paper:'M6 8V3H18V8M6 17H3V8H21V17H18M6 14H18V21H6ZM17 11H18',
screen:'M2 4H22V17H2ZM12 17V21M7 21H17M10 8l5 3-5 3z',
tools:'M3 3H10V10H3ZM14 3H21V10H14ZM3 14H10V21H3ZM14 14H21V21H14Z',
ai:'M12 2Q12 12 22 12Q12 12 12 22Q12 12 2 12Q12 12 12 2ZM20 2V6M18 4H22'};
const icon=k=>'<svg aria-hidden="true" viewBox="0 0 24 24"><path d="'+shapes[k]+'"/></svg>';
const btn=(a,b,c='',v='')=>'<button class="'+c+'" data-do="'+a+'" data-v="'+esc(v)+'">'+esc(b)+'</button>';
const go=(k,title=labels[k],c='')=>'<button class="'+c+'" data-go="'+k+'">'+esc(title)+'</button>';
const fld=(id,label,val='',type='text')=>'<label>'+esc(label)+'<input id="'+id+'" type="'+type+'" autocomplete="off" value="'+esc(val)+'"></label>';
const sel=(id,label,list)=>'<label>'+esc(label)+'<select id="'+id+'">'+list.map(a=>'<option value="'+esc(a[0])+'">'+esc(a[1])+'</option>').join('')+'</select></label>';
const ck=(id,text)=>'<label class="check"><input id="'+id+'" type="checkbox">'+esc(text)+'</label>';
const card=s=>'<section class="card">'+s+'</section>',actions=(...c)=>'<div class="actions">'+c.join('')+'</div>',grid=x=>'<div class="grid">'+x+'</div>',split=(...x)=>'<div class="split">'+x.join('')+'</div>';
const section=s=>'<h2 class="section">'+esc(s)+'</h2>',sub=s=>'<p class="sub">'+esc(s)+'</p>';
const tile=(k,s,c)=>'<button class="tile" style="--c:'+c+'" data-go="'+k+'"><span class="art">'+icon(k)+'</span><b>'+labels[k]+'</b><small>'+esc(s)+'</small></button>';
const rnd=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,'0')).join('');
const pend=new Map(),query=obj=>new URLSearchParams(obj).toString(),wait=ms=>new Promise(r=>setTimeout(r,ms));
let toastTimer,page='home',epoch=0,hw,active,info=JSON.parse(Pi.info()),connected=false,full=false,mirror=null,routeId=0;
let files=[],picked=[],clip=null,where={root:'pi',path:'',offset:0,q:''},toPrint=null,answer='',attach='',aiPick=false;
function toast(m){clearTimeout(toastTimer);$('toast').textContent=m;toastTimer=setTimeout(()=>$('toast').textContent='',4100)}
function call(f,ms=50000){
 const id=rnd();return new Promise((resolve,reject)=>{
 const timer=setTimeout(()=>{pend.delete(id);reject(Error('Chưa có phản hồi. Xem trạng thái trước khi thử lại.'))},ms);
 pend.set(id,{resolve,reject,timer});try{f(id)}catch(e){pend.delete(id);clearTimeout(timer);reject(e)}
 })
}
window.piReply=(id,status,raw)=>{
 let t=pend.get(id);if(!t)return;pend.delete(id);clearTimeout(t.timer);
 let data;try{data=raw.startsWith('data:image/')?raw:JSON.parse(raw)}catch{t.reject(Error('Phản hồi không hợp lệ.'));return}
 if(status===200)t.resolve(data);else t.reject(Object.assign(Error(data.error||'Không thể liên lạc với Pi.'),{status}))
};
const get=p=>call(id=>Pi.request(id,'GET','/v1/'+p,'')),post=(p,d)=>call(id=>Pi.request(id,'POST','/v1/'+p,JSON.stringify({...d,rid:id})));
const val=k=>$(k).value,yes=k=>$(k).checked;
const size=n=>n==null?'—':n>=1073741824?(n/1073741824).toFixed(2)+' GiB':n>=1048576?(n/1048576).toFixed(1)+' MiB':n>=1024?Math.ceil(n/1024)+' KiB':n+' B';
const add=(p,n)=>(p?p+'/':'')+n;
function fullscreen(b){full=b;Pi.fullscreen(b);document.body.classList.toggle('full',b)}
function frame(s){root.innerHTML='<div class="stack">'+s+'</div>'}
const hubs=['apps','devices','extras'];
let hub='apps',opening=false;
Object.assign(shapes,{
 apps:shapes.tools,extras:'M4 4H11V11H4ZM15 4H20V9H15ZM4 15H9V20H4ZM13 16H21M17 12V20',
 devices:'M3 4H21V16H3ZM9 20H15M12 16V20M7 8H11M7 12H15',
 lan:'M4 3H20V17H16V21H8V17H4ZM8 7V10M12 7V10M16 7V10M8 17H16',
 scan:'M3 8V3H8M16 3H21V8M3 16V21H8M16 21H21V16M2 12H22M9 8H15M9 16H15',
 gallery:'M3 4H21V20H3ZM3 16L9 10L15 16L18 13L21 16M17 8A1 1 0 1 1 15 8A1 1 0 1 1 17 8',
 settings:'M3 6H7M11 6H21M3 12H14M18 12H21M3 18H7M11 18H21M7 4H11V8H7ZM14 10H18V14H14ZM7 16H11V20H7Z',
 web:'M2 12A10 10 0 1 0 22 12A10 10 0 1 0 2 12M2 12H22M12 2C6 6 6 18 12 22C18 18 18 6 12 2',
 upload:'M12 16V3M6 9L12 3L18 9M4 16V21H20V16',
 terminal:'M3 4H21V20H3ZM7 9L10 12L7 15M13 15H17',
 audio:'M3 9H7L12 5V19L7 15H3ZM16 9Q19 12 16 15M19 6Q24 12 19 18',
 clock:'M12 2A10 10 0 1 1 2 12A10 10 0 0 1 12 2M12 6V12L16 14',
 calendar:'M3 5H21V21H3ZM7 3V7M17 3V7M3 10H21M7 14H8M12 14H13M17 14H18M7 17H8M12 17H13',
 calc:'M5 2H19V22H5ZM8 5H16V9H8ZM9 13H9.2M12 13H12.2M15 13H15.2M9 17H9.2M12 17H12.2M15 17H15.2',
 share:'M9 4H15V10H9ZM3 16H9V21H3ZM15 16H21V21H15ZM12 10V13M6 16V13H18V16',
 health:'M2 13H6L10 4L14 20L18 11H22'
});
const launch={
 apps:[
  ['lan','Cáp LAN','lan'],['network','Wi-Fi','network'],['camera','Camera IP','camera'],['scan','IP Scanner','@ipscan'],
  ['devices','Máy tính PC','@pc'],['files','Quản lý tệp','files'],['gallery','Thư viện ảnh','@photo'],['web','Web trên điện thoại','web']
 ],
 devices:[
  ['health','Hệ thống','home'],['settings','Cài đặt','settings'],['audio','Thử jack','@audio'],['usb','Thiết bị USB','usb'],
  ['paper','In và quét','paper'],['clock','Máy chấm công','@attendance'],['upload','Tải tệp lên',':upload'],['scan','Tìm IP camera','@camip']
 ],
 extras:[
  ['share','Thư mục mạng',':smb'],['tasks','Tác vụ','tasks'],['calendar','Lịch âm dương','calendar'],['calc','Máy tính cầm tay','calc'],
  ['ai','Trợ lý AI','ai'],['terminal','Terminal','@terminal'],['screen','Màn hình 3,5″','screen'],['tools','Menu trên Pi','tools']
 ],
 settings:[
  ['network','Wi-Fi và điểm phát','network'],['lamp','Độ sáng','@display'],['audio','Âm thanh','@audio'],['health','Tốc độ màn hình','@speed'],
  ['screen','Màn hình 3,5″','screen'],['devices','Pi Connect','@connect']
 ]
};
function launcher(){
 const entries=launch[page];
 root.innerHTML='<div class="launcher">'+entries.map(([glyph,title,route])=>{
  const tft=route[0]==='@',data=tft?'data-do="open" data-v="'+route.slice(1)+'"':route[0]===':'?'data-do="shortcut" data-v="'+route.slice(1)+'"':'data-go="'+route+'"';
  return '<button class="app" '+data+'><span class="glyph">'+icon(glyph)+'</span><strong>'+title+'</strong>'+
   (tft?'<small>'+icon('screen')+' Trên Pi</small>':'')+'</button>'
 }).join('')+'</div>';
}
function lan(){
 const lines=hw.network.filter(v=>['builtin_lan','usb_lan'].includes(v.role)||v.ifname.startsWith('eth'));
 frame(section('Cổng mạng trên Pi')+split(...lines.map(d=>card('<div class="row">'+icon('lan')+'<b>'+esc(d.ifname)+'</b></div>'+
  '<h2 class="'+(d.link?'ok':'warn')+'">'+(d.link?'Đã cắm cáp':'Chưa có tín hiệu')+'</h2>'+sub(d.ipv4?.join(' · ')||'Chưa có địa chỉ IPv4')+sub(d.mac||''))))+
  (!lines.length?sub('Chưa nhận diện cổng Ethernet.'):'')+
  actions(go('network','Cấu hình mạng'),go('camera','Camera IP'))+btn('open','Kiểm tra cáp trên Pi','','network'))
}
function nav(){
 const tab=hubs.includes(page),allow=!!hw?.control;
 if(tab)hub=page;
 $('shareScreen').hidden=!allow;
 document.body.classList.toggle('launching',tab);
 $('back').textContent=tab||!allow?'☰':'‹';
 $('back').setAttribute('aria-label',tab||!allow?'Chọn Pi':'Quay lại');
 $('title').textContent=page==='apps'?'Ứng dụng Pi':labels[page];
 const tabs=allow?(tab?[...hubs,'home']:['apps','camera','files','tasks','home']):['home','tasks'];
 $('nav').innerHTML=tabs.map(k=>'<button class="'+(page===k?'on':'')+'" data-go="'+k+'">'+icon(k)+labels[k]+'</button>').join('')
}
function show(k,fileAction=''){
 if(!(k in labels))k='home';
 if(k!=='home'&&!hw?.control&&k!=='tasks'){toast('Pi chưa cấp quyền điều khiển.');return}
 if(mirror){mirror.stop();mirror=null}
 if(page==='web')document.body.classList.remove('mirroring')
 if(full)fullscreen(false);
 let prev=page;page=k;++epoch;active=null;nav();window.scrollTo(0,0);
 if(prev==='camera'&&k!=='camera'&&streaming){streaming=false;post('camera/close',{}).catch(()=>{})}
 if(prev==='ai'&&k!=='ai'){attach='';answer='';aiPick=false}

 const fn={web,apps:launcher,devices:launcher,extras:launcher,settings:launcher,lan,calendar,calc,home:home,camera:camera,files:()=>browser(fileAction),tasks:tasks,network:network,usb:usb,paper:paper,ai:ai,screen:screenPi,tools:tools};
 frame('<small>Đang tải…</small>');const n=epoch;Promise.resolve().then(()=>{if(n===epoch)return fn[k]()} ).catch(e=>{if(n===epoch)fail(e)})
}
function fail(e){toast(e.message||'Thao tác bị gián đoạn.');if(root.textContent==='Đang tải…')frame(card(sub(e.message)+btn('reload','Thử lại')))}
function back(){if(page==='web')show(hub);else if(mirror){if(mirror.editing())mirror.edit(false);else show(hub)}else if(full)fullscreen(false);else if(hw?.control&&!hubs.includes(page))show(hub);else if(page==='tasks')show('home');else Pi.home()}
function reconnect(){
 ++routeId;connected=false;
 if(mirror)mirror.pause('Đang nối lại…');
 if(!document.hidden)refresh()
}
window.piBack=back;window.piRoute=(ip,method)=>{info.ip=ip;info.method=method;reconnect()};
function stat(a,b){return '<div><small>'+esc(a)+'</small><b>'+esc(b)+'</b></div>'}
function home(){
 const system=hw.system,route=hw.route||'Mạng nội bộ',cam=hw.screen.camera||'none';
 const note={none:'Chưa nhận diện',video:'Gợi ý ONVIF',checking:'Đang nhận diện…',ip:'Có IP cần kiểm tra',known:'Khớp hồ sơ camera'}[cam];
 const on={full:'Có Internet',none:'Ngoại tuyến',limited:'Mạng giới hạn',portal:'Cần đăng nhập',unknown:'Chưa xác minh Internet'}[hw.internet];
 let items=['<section class="hero"><div class="row"><div><span class="chip">Pi 3B+ · '+esc(info.method)+'</span><h2>'+esc(info.name||'Máy công cụ')+'</h2><small>'+esc(route+' · '+on)+'</small></div><img alt="Quốc Tuấn" src="./qt.webp"></div>',
 '<div class="stats">'+stat('CPU',system.cpu_pct==null?'—':system.cpu_pct+'%')+stat('RAM trống',(system.ram_available_mib??'—')+' MiB')+stat('Nhiệt độ',(system.temp_c??'—')+'°C')+'</div></section>'];
 if(!hw.control)items.push(card('<h3>Chế độ xem trạng thái</h3>'+sub('Trên Pi, mở danh sách điện thoại đã ghép và chọn Cho điều khiển.')));
 else{
 if(hw.conflicts.length)items.push(go('network','Có dải IP trùng nhau · Kiểm tra','warn'));
 if(hw.camera.status==='hint'||cam!=='none')items.push(go('camera','Camera · '+(hw.camera.ip||note),'primary'));
 items.push(section('Truy cập nhanh')+grid(tile('camera',note,'#42ecda')+tile('files','Pi · USB · NAS','#ffd178')+tile('usb',hw.usb.length+' thiết bị','#70befe')+tile('paper','Máy in và máy quét','#cba7ff')));
 items.push(card('<div class="row">'+icon('screen')+'<div><h3>Màn hình Pi</h3><small>'+esc(hw.screen.locked?'Trang riêng tư':hw.screen.page||'TFT chưa kết nối')+'</small></div>'+go('screen','Mở','primary')+'</div>'));
 }
 items.push(section('Tình trạng kết nối')+card('<div class="row">'+icon('network')+'<div>'+esc(hw.usb.length+' USB · '+hw.connected+' điện thoại')+'<br><small>'+esc(hw.ai?'Dịch vụ AI đang chạy':'AI chưa sẵn sàng')+'</small></div>'+go('network','Chi tiết')+'</div>'));
 frame(items.join(''))
}
function tools(){
 const old={home:'Trang chính',menu:'Ứng dụng',utilities:'Thiết bị',extras:'Tiện ích',camera:'Camera IP',wifi:'Cài đặt Wi-Fi',speed:'Tốc độ màn hình',import:'Nhận tệp',ai:'Tùy chọn AI',terminal:'Terminal',share:'Thư mục mạng',connect:'Pi Connect',calendar:'Lịch âm dương',calc:'Máy tính',ipscan:'IP Scanner',photo:'Thư viện ảnh',attendance:'Máy chấm công',printer:'Máy in',pc:'Máy tính PC',network:'LAN','wifi-test':'Wi-Fi',system:'Hệ thống',display:'Đèn nền',settings:'Cài đặt',audio:'Âm thanh',files:'Quản lý tệp',camip:'Tìm IP camera'};
 frame(grid(tile('network','Wi-Fi · LAN · USB','#4fe6df')+tile('screen','Xem và điều khiển','#89bfff')+tile('usb','Driver · Serial','#ffd778')+tile('ai','Nói hoặc nhập chữ','#d4aaff'))+section('Mở trên Pi')+grid(Object.entries(old).map(([k,v])=>btn('open',v,'',k)).join(''))+sub('Dùng chung mở đúng trang trên Pi. Trong Terminal, chạm ô lệnh, nhập chữ rồi chạm Chạy. Sau khi Pi cho phép điều khiển, có thể quản lý thiết bị đã ghép ngay trong Dùng chung.'))
}
async function refresh(){
 if(document.hidden||refresh.busy)return;refresh.busy=true;const route=routeId
 try{
 let h=await call(id=>Pi.request(id,'GET','/v1/state',''),12000);
 if(route!==routeId||document.hidden)return;
 const first=!hw,was=connected,gained=h.control&&!hw?.control,lost=!h.control&&hw?.control;
 connected=true;
 const changed=hw&&JSON.stringify(h.usb)!==JSON.stringify(hw.usb);
 if(changed){Pi.vibrate();toast('Danh sách USB vừa thay đổi')}
 hw=h;$('connection').textContent='● '+(info.method||'LAN')+' · '+(info.ip||h.tag);$('connection').className='ok'
 if(first||gained||lost){show(hw.control?'apps':'home');if(first)Pi.ready()}
 else if(mirror)mirror.state();
 else if(page==='lan')lan();else if(page==='home')home();else if(page==='tasks')tasks().catch(fail);else if(page==='usb'&&changed)usb();
 if(!was&&!first&&!mirror)toast('Đã kết nối lại. Không gửi lại lệnh cũ.')
 }catch(e){
 if(route!==routeId)return;
 connected=false;
 if(mirror)mirror.pause(e.status===401?'Phiên đã hết. Chọn Đổi Pi để ghép lại.':'Đang nối lại…');
 $('connection').className='warn';$('connection').textContent='● Đang nối lại…';if(!hw)frame(card(sub(e.message)+actions(btn('retry','Kết nối lại'),btn('exit','Đổi Pi'))))}
 finally{refresh.busy=false;if(route!==routeId&&!document.hidden)refresh()}
}
function usb(){
 frame(section('Thiết bị đang gắn')+btn('retry','Cập nhật')+split(...hw.usb.map((d,i)=>card('<h3>'+esc(d.label)+'</h3><p>'+esc(d.name||'')+'</p>'+sub([d.maker,'USB '+d.port,[d.vid,d.pid].join(':'),d.driver||'Chưa có driver',d.serial?'S/N '+d.serial:'',d.power==='self'?'Khai báo tự cấp nguồn':'',d.error].filter(Boolean).join(' · '))+
 (d.kind==='printer'||d.kind==='scanner'?go('paper'):d.kind==='storage'?go('files'):['wifi','ethernet'].includes(d.kind)?go('network'):'')+
 (d.serial_nodes?.length?sel('baud'+i,'Baud',[[115200,115200],[9600,9600],[57600,57600],[19200,19200],[38400,38400]])+d.serial_nodes.map(n=>btn('serial','Đọc 1 giây · '+n,'',i+':'+n)).join('')+'<p class="pre" id="rx'+i+'"></p>':''))))+(!hw.usb.length?sub('Chưa có thiết bị USB ngoài được nhận diện.'):'')+sub('Điện áp thấp · '+(hw.system.undervoltage==null?'không có số đo':hw.system.undervoltage?'có':'không phát hiện')))
}
async function tasks(){
 const n=epoch,r=await get('tasks');if(n!==epoch)return;
 const names={running:'Đang chạy',paused:'Tạm dừng',queued:'Chờ',done:'Hoàn tất',interrupted:'Gián đoạn',failed:'Lỗi',cancelled:'Đã hủy'};
 frame(sub('Tác vụ trên Pi tiếp tục khi điện thoại mất kết nối. Giao dịch dùng dữ liệu điện thoại cần giữ kết nối.')+
 (r.length?r.map(t=>card('<div class="row"><div><h3>'+esc(t.title)+'</h3>'+sub(t.device+' · '+new Date(t.started*1000).toLocaleTimeString('vi-VN'))+'</div><b class="accent">'+esc(names[t.state])+'</b></div>'+
 (t.total?'<progress value="'+t.done+'" max="'+t.total+'"></progress>'+sub(size(t.done)+' / '+size(t.total)+(t.bps?' · '+size(t.bps)+'/s · còn khoảng '+t.eta+' giây':'')):'')+sub(t.note)+
 (['running','queued','paused'].includes(t.state)?actions(btn('job',t.state==='paused'?'Tiếp tục':'Tạm dừng','',t.id+':'+(t.state==='paused'?'resume':'pause')),btn('job','Hủy','danger',t.id+':cancel')):''))).join(''):card('Chưa có tác vụ nào.')))
}
function screenPi(){
 const session=epoch;
 fullscreen(true);document.body.classList.add('mirroring');
 $('toast').textContent='';
 const tool=(key,label,data)=>'<button '+data+'>'+icon(key)+'<span>'+label+'</span></button>';
 root.innerHTML='<div id="remote">'+
 '<div id="display"><canvas id="mirror" width="480" height="320" aria-label="Màn hình cảm ứng Pi" hidden></canvas>'+
 '<div id="pending">'+icon('screen')+'<p id="feedback" role="status">Đang mở màn hình Pi…</p>'+btn('exit','Đổi Pi')+'</div></div>'+
 '<div class="pad">'+tool('apps','Ứng dụng','data-go="apps"')+tool('keyboard','Bàn phím','id="keyboard" data-do="keyboard"')+
 tool('lamp','Bật đèn','id="lamp" data-do="light"')+
 tool('home','Trang chính','id="piHome"')+tool('devices','Menu Pi','id="piMenu"')+tool('screen','Đúng tỉ lệ','id="piFit"')+'</div>'+
 '<div id="entry" hidden>'+btn('closeKeyboard','Đóng')+
 '<input id="inputText" aria-label="Gõ vào ô đang chọn trên Pi" placeholder="Nhập vào Pi" maxlength="80" enterkeyhint="send" autocomplete="off" autocorrect="off" autocapitalize="none" spellcheck="false">'+
 btn('sendText','Gửi','primary')+'</div></div>';
 const panel=$('remote'),box=$('display'),canvas=$('mirror'),ctx=canvas.getContext('2d',{alpha:false});
 const pending=$('pending'),feedback=$('feedback'),keyboard=$('keyboard'),lamp=$('lamp'),entry=$('entry'),input=$('inputText');
 let generation=0,revision=0,updated=0,latest='',pointer=null,sending=false,fetching=null,timer,expiry;
 const current=()=>session===epoch&&!document.hidden&&connected&&hw.control;
 const fresh=()=>current()&&!sending&&latest&&performance.now()-updated<1800;
 const editing=()=>!entry.hidden;
 function edit(open){
  if(open&&!fresh())return;
  panel.classList.toggle('typing',open);entry.hidden=!open;
  if(open)input.focus();else{input.blur();input.value=''}
 }
 function resize(){
  pointer=null;
  const {width,height}=box.getBoundingClientRect(),fit=panel.classList.contains('fit'),scale=Math.min(width/480,height/320);
  canvas.style.width=(fit?480*scale:width)+'px';canvas.style.height=(fit?320*scale:height)+'px'
 }
 const observer=new ResizeObserver(resize);observer.observe(box);resize();
 function clear(msg){
  ++revision;pointer=null;updated=0;latest='';clearTimeout(expiry);
  canvas.hidden=true;ctx.clearRect(0,0,480,320);pending.hidden=false;feedback.textContent=msg;
  keyboard.disabled=true;lamp.disabled=!current()||!!hw.screen.locked;
  if(editing())edit(false)
 }
 function pause(msg){++generation;clearTimeout(timer);fetching=null;sending=false;clear(msg)}
 function stop(){pause('');observer.disconnect();document.body.classList.remove('mirroring')}
 function schedule(ms){
  clearTimeout(timer);
  if(current()&&!sending&&!fetching&&!hw.screen.locked)timer=setTimeout(capture,ms)
 }
 async function capture(){
  if(!current()||fetching||sending)return;
  const token=generation;
  const read=async()=>{
   try{
    const raw=await call(id=>Pi.request(id,'GET','/v1/frame',''),5500);
    if(!current()||token!==generation)return;
    if(typeof raw!=='string'||!raw.startsWith('data:image/png;base64,'))throw Error('Ảnh Pi không hợp lệ.');
    if(latest!==raw){
     const image=new Image();image.src=raw;await image.decode();
     if(!current()||token!==generation)return;
     if(image.naturalWidth!==480||image.naturalHeight!==320)throw Error('Ảnh Pi sai kích thước.');
     ++revision;latest=raw;ctx.drawImage(image,0,0);canvas.hidden=false;pending.hidden=true;
     keyboard.disabled=false
    }
    updated=performance.now();clearTimeout(expiry);
    expiry=setTimeout(()=>clear('Đang chờ ảnh mới…'),1800)
   }catch(e){
    if(current()&&token===generation){
     clear(hw.screen.asleep?'Màn hình đang ngủ. Chọn Bật đèn.':e.message);
     if(e.status===401)refresh()
    }
   }
  };
  fetching=read();await fetching;
  if(token===generation){fetching=null;schedule(latest?440:1100)}
 }
 function state(){
  lamp.querySelector('span').textContent=hw.screen.asleep?'Bật đèn':'Tắt đèn';
  if(hw.screen.locked){pause('Trang riêng tư. Tiếp tục trên Pi rồi quay lại.');return}
  lamp.disabled=!current();
  if(!latest)schedule(0)
 }
 async function send(data){
  const light=data.op==='light',token=generation,seen=revision;
  if(!current()||sending||hw.screen.locked||(!light&&!fresh()))return;
  // FRAME and TAP share a single server gate. A delayed touch may only land
  // on the identical page that was visible when the finger went down.
  sending=true;clearTimeout(timer);
  try{
   if(fetching)await fetching;
   if(token!==generation||!current()||(!light&&(revision!==seen||!latest||performance.now()-updated>=1800)))return;
   await post('screen',data);
   if(token!==generation||!current())return;
   if(data.op==='text')edit(false);
   if(light){hw.screen.asleep=!data.on;state()}
  }catch(e){
   if(token===generation&&current())toast(e.message)
  }finally{
   if(token===generation&&session===epoch){
    sending=false;updated=0;pointer=null;keyboard.disabled=true;
    // Require a complete post-action capture even for an unchanged PNG.
    latest='';schedule(35)
   }
  }
 }
 canvas.onpointerdown=e=>{
  pointer=null;
  if(e.isPrimary&&e.button===0&&fresh()){
   canvas.setPointerCapture(e.pointerId);
   pointer={id:e.pointerId,rev:revision,x:e.clientX,y:e.clientY,at:performance.now()}
  }
 };
 canvas.onpointercancel=()=>{pointer=null};
 canvas.onpointerup=e=>{
  const p=pointer;pointer=null;
  if(!p||p.id!==e.pointerId||p.rev!==revision||!fresh()||performance.now()-p.at>650||
     Math.hypot(e.clientX-p.x,e.clientY-p.y)>10)return;
  const r=canvas.getBoundingClientRect();
  if(!r.width||!r.height||e.clientX<r.left||e.clientX>=r.right||e.clientY<r.top||e.clientY>=r.bottom)return;
  send({op:'tap',x:Math.floor((e.clientX-r.left)*480/r.width),y:Math.floor((e.clientY-r.top)*320/r.height)})
 };
 function text(){
  if(!editing())return;
  if(!/^[ -~]{1,80}$/.test(input.value))return toast('Dùng 1–80 ký tự không dấu.');
  send({op:'text',text:input.value})
 }
 input.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();text()}};
 $('piHome').onclick=()=>send({op:'open',page:'home'});
 $('piMenu').onclick=()=>send({op:'open',page:'menu'});
 $('piFit').onclick=()=>{
  $('piFit').querySelector('span').textContent=panel.classList.toggle('fit')?'Mở rộng':'Đúng tỉ lệ';resize()
 };
 mirror={state,pause,stop,edit,editing,text,light:()=>send({op:'light',on:!!hw.screen.asleep})};
 clear('Đang mở màn hình Pi…');state()
}
let streaming=false,grabbing=false;
function gesture(){
 const s=$('stage'),pic=$('video'),pts=new Map();let x=0,y=0,z=1,delta=0;
 function redraw(){x=Math.max(-s.clientWidth*(z-1)/2,Math.min(s.clientWidth*(z-1)/2,x));y=Math.max(-s.clientHeight*(z-1)/2,Math.min(s.clientHeight*(z-1)/2,y));pic.style.transform='translate('+x+'px,'+y+'px) scale('+z+')'}
 s.onpointerdown=e=>{s.setPointerCapture(e.pointerId);pts.set(e.pointerId,[e.clientX,e.clientY]);delta=0};
 s.onpointerup=s.onpointercancel=e=>{pts.delete(e.pointerId);delta=0};
 s.onpointermove=e=>{
 let a=pts.get(e.pointerId);if(!a)return;pts.set(e.pointerId,[e.clientX,e.clientY]);
 if(pts.size===2){const [p,q]=Array.from(pts.values()),d=Math.hypot(p[0]-q[0],p[1]-q[1]);if(delta)z=Math.max(1,Math.min(5,z*d/delta));delta=d}
 else{x+=e.clientX-a[0];y+=e.clientY-a[1]}redraw()
 };
 s.ondblclick=()=>{z=z>1?1:2;x=y=0;redraw()}
}
function camera(){
 const hint=hw.screen.ip&&hw.screen.ip!=='-'?hw.screen.ip:hw.camera.ip||'';
 frame('<div class="viewport"><div id="stage" class="stage"><img id="video" alt=""><div class="waiting">'+icon('camera')+'<b>Chưa mở camera</b><small>Chọn camera bên dưới để xem hình</small></div></div></div>'+
 '<div class="actions camBar">'+btn('grid','Lưới')+btn('full','Toàn màn')+btn('shoot','Chụp','','photo')+btn('stopCam','Dừng','danger')+'</div>'+
 '<div class="stack hideFull"><p class="sub" id="fps">Chụm hai ngón để phóng. Kéo để kiểm tra góc.</p>'+
 actions(btn('shoot','Ảnh trước','','before'),btn('shoot','Ảnh sau','','after'),go('files','Xem tệp'))+
 split(card('<h3>Kết nối camera</h3>'+fld('camip','IPv4 camera',hint)+
 sel('brand','Hãng',[[0,'Hikvision'],[1,'Dahua'],[2,'Axis']])+sel('stream','Luồng JPEG',[['main','Chính'],['sub','Phụ (tùy model)']])+
 fld('user','Tài khoản')+fld('pass','Mật khẩu','','password')+ck('remember','Mã hóa và lưu hồ sơ trên Pi')+ck('useTLS','HTTPS có chứng chỉ cho IP')+btn('live','Mở hình ảnh','primary')),
 card('<h3>Chẩn đoán cáp riêng</h3>'+sub('Quan sát LAN · '+({idle:'chưa cắm',listening:'đang chờ thông báo',hint:'có IP gợi ý',conflict:'cổng đang dùng hoặc có xung đột',silent:'thiết bị chưa báo IP'}[hw.camera.status]||'chưa có dữ liệu'))+
 btn('open','Tìm IP trong 60 giây','','camip')+btn('temp','Đặt IP tạm trên Pi')+btn('release','Bỏ IP tạm')+sub('IP tạm chỉ dùng trên eth0 nối riêng. Giữ nguyên địa chỉ của camera.')+'<div id="profiles" class="stack"></div>'))+'</div>')
 gesture();profiles().catch(fail)
}
async function profiles(){
 const r=await get('camera/profiles');if($('profiles'))$('profiles').innerHTML=r.map(p=>actions(btn('savedCam',p.ip,'primary',p.id),btn('dropCam','Quên','',p.id))).join('')
}
async function live(id){
 let c=epoch;if(streaming)return toast('Dừng lượt đang xem trước.');
 let d=id?{id,stream:val('stream')}:{brand:+val('brand'),ip:val('camip').trim(),user:val('user'),password:val('pass'),remember:yes('remember'),stream:val('stream'),https:yes('useTLS')};
 $('pass').value='';$('fps').textContent='Đang kết nối…';
 const meta=await post('camera/open',d);
 if(c!==epoch){post('camera/close',{}).catch(()=>{});return}
 streaming=true;profiles().catch(()=>{});
 let errors=0,count=0,bytes=0,t0=performance.now()
 while(streaming&&epoch===c){
 if(document.hidden||grabbing){await wait(300);continue}
 let start=performance.now();
 try{
 const data=await get('camera/frame');if(epoch!==c||!streaming)return
 $('video').src=data;count++;bytes+=data.length*.75;errors=0;
 const dt=(performance.now()-t0)/1000;
 if(dt>=1){$('fps').textContent='JPEG · '+($('video').naturalWidth||meta.width)+' × '+($('video').naturalHeight||meta.height)+' · '+(count/dt).toFixed(1)+' fps · '+Math.round(bytes*8/1000/dt)+' kb/s · '+Math.round(performance.now()-start)+' ms / yêu cầu';count=bytes=0;t0=performance.now()}
 }catch(e){if(epoch!==c)return;$('fps').textContent=e.message;if(++errors>=4){streaming=false;break}await wait(errors*650)}
 await wait(Math.max(12,1000/(meta.maxFps||4)-(performance.now()-start)))
 }
}
let netPlan,netPending='';
async function network(){
 const c=epoch,ns=await get('network');if(c!==epoch)return;
 netPending=ns.pending||'';
 const roles={builtin_wifi:'Wi-Fi tích hợp',builtin_lan:'Ethernet Pi',usb_wifi:'USB Wi-Fi',usb_lan:'USB LAN',tether:'USB mạng',other:'Kết nối khác'};
 frame(split(...hw.network.map(n=>card('<h3>'+esc(roles[n.role]||n.role)+' · '+esc(n.ifname)+'</h3><b class="'+(n.link?'ok':'warn')+'">'+(n.link?'Có tín hiệu':'Chưa có tín hiệu')+(n.selected?' · Đường ra':'')+'</b>'+sub(n.ipv4.join(' · ')||'Chưa có IPv4')+sub([n.driver,n.mac].filter(Boolean).join(' · ')))))+
 hw.conflicts.map(x=>'<p class="warn">'+esc(x)+'</p>').join('')+
 card('<h3>Đường đến Pi</h3>'+fld('ip','IP của Pi',info.ip||'')+sel('transport','Chuyển kết nối',[['LAN','LAN tự động'],['WIFI','Wi-Fi trực tiếp'],['USB','USB mạng'],['AOA','Cáp phụ kiện AOA']])+btn('route','Chuyển đường')+sub('Chỉ chuyển sau khi xác thực đúng Pi. Lệnh trước đó không được gửi lại.'))+
 card('<h3>Chế độ công trình</h3>'+sub('Bật trạm phát trên Wi-Fi tích hợp hoặc thiết lập đường ra qua USB Wi-Fi. Kiểm tra lại trên đường kết nối mới trước khi giữ cấu hình.')+
 sel('mode','Vai trò',[['ap','Wi-Fi tích hợp phát cho điện thoại'],['uplink','USB Wi-Fi thu Internet']])+fld('ifname','Tên giao diện khi có nhiều bộ thu')+btn('scanWifi','Tìm mạng cho USB Wi-Fi')+'<div id="ssidlist" class="stack"></div>'+fld('ssid','Tên mạng (để trống để Pi tạo trạm)')+fld('pw','Mật khẩu','','password')+
 ck('saveNet','Ghi nhớ sau khi xác nhận')+ck('share','Cho điện thoại dùng Internet qua USB Wi-Fi')+
 btn('plan','Xem trước thay đổi','primary')+'<div id="planResult" class="stack"></div><div class="stack" id="pending">'+(netPending?confirmNetwork(ns):'')+'</div>')+
 ns.profiles.map(p=>card('<b>'+esc(p.ssid)+'</b>'+sub(p.ifname+' · '+(p.active?'đang hoạt động':'đã lưu'))+(p.active?btn('netStop','Dừng','',p.mode+':'+p.ifname):'')+(p.remember?btn('netForget','Quên cấu hình','danger',p.mode+':'+p.ifname):''))).join(''))
}
function confirmNetwork(r){
 netPending=r.pending
 return sub('Sẽ tự hoàn nguyên nếu không xác nhận trong '+r.seconds+' giây kể từ khi áp dụng. Nếu vừa đổi mạng hãy kết nối lại với IP mới.')+actions(btn('netFinish','Giữ cấu hình','primary','confirm'),btn('netFinish','Hoàn nguyên','','rollback'))
}
async function browser(fileAction){
 const c=epoch,r=await get('files?'+query(where));if(c!==epoch)return
 files=r.files;
 const at=r.roots.find(d=>d.id===where.root)
 frame(card(actions(...r.roots.map(v=>btn('rootDir',v.name,v.id===where.root?'primary':'',v.id)))+sub('/'+where.path+(at.free!=null?' · Trống '+size(at.free):''))+
 actions(where.path?btn('up','Lên một cấp'):'',btn('pick','Từ điện thoại'),btn('mkdir','Tạo thư mục'),btn('smb','SMB / NAS'))+
 '<div id="extra" class="stack"></div>'+fld('q','Lọc trong thư mục',where.q)+actions(btn('search','Tìm'),btn('reload','Làm mới'))+
 '<div id="incoming" class="stack"></div><div id="meter"></div>'+
 (clip?actions(btn('paste','Dán '+clip.items.length+' tệp','primary'),btn('clearClip','Bỏ chọn')):'')+
 (where.root.startsWith('usb')?btn('eject','Ngắt USB an toàn'):'')+
 sub(r.count+' mục')+
 r.files.map((f,i)=>f.dir?btn('dir','▸  '+f.name,'',i):'<div class="file"><label class="check"><input type="checkbox" class="item" data-i="'+i+'"><span class="name">'+esc(f.name)+'<br><small>'+size(f.size)+'</small></span></label>'+btn('detail','•••','',i)+'</div>').join('')+
 '<div id="detail" class="stack"></div>'+
 actions(btn('clip','Sao chép','','copy'),btn('clip','Cắt','','move'),btn('zip','Nén ZIP','','zip'),btn('zip','Giải nén','','unzip'))+
 actions(where.offset?btn('prev','Trước'):'',r.count>where.offset+120?btn('next','Sau'):'')))
 renderIncoming()
 if(fileAction==='smb'){await act('smb');$('extra').scrollIntoView({block:'center'})}
 if(fileAction==='upload')Pi.pick()
}
function renderIncoming(){
 if($('incoming'))$('incoming').innerHTML=picked.length?sub('Đã chọn từ Android · '+picked.map(f=>f.name).join(', '))+btn('upload','Gửi '+picked.length+' tệp vào đây','primary'):''
}
function selected(){return Array.from(document.querySelectorAll('input.item:checked')).map(el=>item(+el.dataset.i))}
function item(i){let f=files[i];return {path:add(where.path,f.name),version:f.version}}
let transferId='',uploadStart=0;
window.piProgress=(id,n,total)=>{
 if($('meter')){const speed=n*1000/Math.max(1,Date.now()-uploadStart);$('meter').innerHTML='<progress value="'+n+'" max="'+(total||1)+'"></progress>'+sub(size(n)+' / '+size(total)+' · '+size(speed)+'/s · còn '+Math.ceil((total-n)/Math.max(speed,1))+' s')+btn('cancelIO','Hủy tải','danger',id)}
}
window.piFiles=async list=>{
 if(!list.length)return;
 if(page==='ai'&&aiPick){
  const n=epoch;aiPick=false;attach='';$('attachment').textContent='Đang mở ảnh…';
  try{
   const uri=await call(id=>Pi.preview(id,list[0].id));if(n!==epoch)return;
   if(!uri.startsWith('data:image/jpeg;base64,'))throw Error('Chỉ nhận ảnh JPEG đã xử lý.');
   attach=uri;$('attachment').innerHTML='<img id="preview" alt="Ảnh kèm câu hỏi">'+sub('Chỉ gửi ảnh sau khi xác nhận GPT.')+btn('dropPic','Bỏ ảnh');
   $('preview').src=uri;
  }catch(e){if(n===epoch){$('attachment').textContent='';fail(e)}}
  return
 }
 picked=list;if(page!=='files')show('files');else renderIncoming()
}
async function paper(){
 const c=epoch,r=await get('paper');if(c!==epoch)return
 frame(split(card('<h3>Máy in</h3>'+sub(!r.cups?'CUPS chưa phản hồi':r.printers.length?'Đã thấy hàng đợi. Cần in thực tế để xác minh.':'Chưa có hàng đợi CUPS')+
 (r.printers.length?sel('printer','Hàng đợi',r.printers.map(p=>[p.name,p.name+' · '+p.status]))+sel('paper','Khổ giấy',['A4','A5','Letter'].map(x=>[x,x]))+
 fld('copies','Số bản',1,'number')+ck('color','In màu')+ck('duplex','Hai mặt')+btn('print','In trang thử','','test')+
 (toPrint?btn('print','In '+toPrint.path,'primary','print'):go('files','Chọn PDF hoặc ảnh')):'')+r.jobs.map(t=>btn('printCancel','Hủy '+t.id,'danger',t.id)).join('')),
 card('<h3>Máy quét USB</h3>'+sub(r.scan_message||'Lưu vào Chung trên Pi.')+
 (r.scanner?sel('dpi','Độ phân giải',[150,300,75].map(v=>[v,v+' dpi']))+sel('format','Định dạng',[['png','PNG'],['jpeg','JPEG'],['pdf','PDF']])+btn('scan','Quét về Pi','primary'):'')+go('files','Mở thư mục Chung')))+go('tasks','Theo dõi tác vụ'))
}
function ai(){
 frame(card('<h2>Pi có thể giúp gì?</h2>'+sub('Chẩn đoán từ trạng thái thiết bị hiện tại. Phân tích cục bộ luôn dùng được.')+
 '<textarea id="question" rows="4" maxlength="900" placeholder="Ví dụ, vì sao camera đang bị giật?"></textarea>'+
 actions(btn('voice','Nói tiếng Việt'),btn('picture','Chụp ảnh','','camera'),btn('picture','Chọn ảnh','','file'))+'<small id="attachment"></small>'+
 actions(btn('ask','Kiểm tra tại Pi','primary','local'),btn('ask','Hỏi GPT','ai','online'))+
 '<div id="reply" class="stack"></div>')+section('Gợi ý theo thiết bị')+grid(['Kiểm tra camera LAN','Kiểm tra máy in USB','Kiểm tra Internet','ESP32 ở cổng Serial nào?'].map(x=>btn('suggest',x,'',x)).join('')))
}
window.piVoice=text=>{if($('question'))$('question').value=text.slice(0,900)};

async function act(a,v){
 const idx=+v;
 switch(a){
 case 'retry':await refresh();if(page==='usb')usb();break;
 case 'exit':Pi.home();break;
 case 'reload':show(page);break;
 case 'shortcut':where={root:'pi',path:'',offset:0,q:''};show('files',v);break;
 case 'open':{
  if(opening||!connected||document.hidden)return toast('Đang chờ Pi kết nối.');
  const n=epoch,route=routeId;opening=true;
  try{
   await post('screen',{op:'open',page:v});
   if(n===epoch&&route===routeId&&connected){show('screen');refresh()}
  }finally{opening=false}
  break
 }
 case 'keyboard':if(mirror)mirror.edit(true);break;
 case 'closeKeyboard':if(mirror)mirror.edit(false);break;
 case 'sendText':if(mirror)mirror.text();break;
 case 'light':if(mirror)mirror.light();break;
 case 'live':case 'savedCam':live(v).catch(fail);break;
 case 'dropCam':if(confirm('Quên hồ sơ camera trên Pi?')){await post('camera/forget',{id:v});await profiles()}break;
 case 'stopCam':streaming=false;fullscreen(false);await post('camera/close',{});$('video').removeAttribute('src');$('fps').textContent='Đã dừng.';break;
 case 'grid':$('stage').classList.toggle('gridOn');break;
 case 'full':fullscreen(!full);break;
 case 'shoot':
  if(!streaming)return toast('Mở camera trước.')
  grabbing=true;try{await wait(350);const r=await post('camera/save',{label:v});toast('Đã lưu trên Pi · '+r.name)}finally{grabbing=false}break;
 case 'temp':if(confirm('Chỉ nối một camera vào eth0. Đặt địa chỉ /24 tạm trên Pi tối đa 10 phút?')){let r=await post('camera/ip',{ip:val('camip'),confirm:true});toast('IP tạm của Pi · '+r.ip)}break;
 case 'release':await post('camera/ip',{release:true});toast('Đã yêu cầu bỏ địa chỉ tạm.');break;
 case 'job':{
   const [id,op]=v.split(':');if(op!=='cancel'||confirm('Hủy tác vụ này? Tệp đã hoàn tất vẫn được giữ.')){await post('tasks',{id,op});await tasks()}break
 }
 case 'serial':{
  const [i,port]=v.split(':');if(!confirm('Đọc cổng nối tiếp một giây? Mở cổng có thể làm bo mạch khởi động lại.'))return;
  let r=await get('serial?'+query({baud:val('baud'+i),port}));$('rx'+i).textContent=r.text||'Chưa nhận được dữ liệu.';break
 }
 case 'route':Pi.route(val('transport')==='AOA'?'AOA':val('ip'),val('transport'));break;
 case 'scanWifi':{
  const r=await post('network',{op:'scan',ifname:val('ifname')});$('mode').value='uplink';$('ifname').value=r.ifname;
  $('ssidlist').innerHTML=r.networks.map(s=>btn('ssid',s.ssid+' · '+s.signal+'%','',''+s.ssid)).join('')||sub('Không thấy mạng phù hợp.');break
 }
 case 'ssid':$('ssid').value=v;$('ssidlist').innerHTML='';break;
 case 'plan':{
  const d={op:'plan',mode:val('mode'),ifname:val('ifname'),ssid:val('ssid'),password:val('pw'),share:yes('share'),remember:yes('saveNet')};
  $('pw').value='';netPlan=await post('network',d);
  $('planResult').innerHTML=sub(netPlan.summary)+sub(netPlan.password?'Mật khẩu trạm phát · '+netPlan.password:'')+btn('applyNet','Áp dụng tạm thời','primary');break
 }
 case 'applyNet':if(confirm('Áp dụng và kiểm tra mạng trong 45 giây?')){const r=await post('network',{op:'apply',plan:netPlan.plan});netPlan=null;$('pending').innerHTML=confirmNetwork(r);$('planResult').innerHTML=''}break;
 case 'netFinish':await post('network',{op:v,pending:netPending});toast('Đã xử lý cấu hình.');show(page);break;
 case 'netForget':if(confirm('Dừng và xóa cấu hình mạng đã lưu này?')){const [mode,ifname]=v.split(':');await post('network',{op:'stop',mode,ifname,forget:true});show(page)}break;
 case 'netStop':if(confirm('Dừng cấu hình mạng này?')){const [mode,ifname]=v.split(':');await post('network',{op:'stop',mode,ifname});show(page)}break;
 case 'rootDir':where={root:v,path:'',offset:0,q:''};show('files');break;
 case 'dir':case 'up':
  where.path=a==='up'?where.path.split('/').slice(0,-1).join('/'):add(where.path,files[idx].name);where.q='';where.offset=0;show('files');break;
 case 'next':case 'prev':where.offset=Math.max(0,where.offset+(a==='next'?120:-120));show(page);break;
 case 'search':where.q=val('q');where.offset=0;show(page);break;
 case 'detail':{
  const f=files[idx];$('detail').innerHTML=card('<b>'+esc(f.name)+'</b>'+sub(size(f.size))+
  actions(btn('download','Tải về máy','',v),btn('delete','Xóa','danger',v),btn('pickPrint','Chọn in','',v))+
  fld('rename','Tên mới',f.name)+btn('rename','Đổi tên','',v));$('detail').scrollIntoView({block:'center'});break
 }
 case 'mkdir':$('extra').innerHTML=fld('folder','Tên thư mục')+btn('addDir','Tạo','primary');break;
 case 'addDir':await post('storage',{op:'mkdir',root:where.root,path:where.path,name:val('folder')});show(page);break;
 case 'delete':case 'rename':if(confirm((a==='delete'?'Xóa vĩnh viễn ':'Đổi tên ')+files[idx].name+'?')){
  await post('storage',{op:a,root:where.root,...item(idx),name:val('rename'),confirm:true});show(page)
 }break;
 case 'eject':if(confirm('Ngắt ổ USB? Hãy đóng các tệp đang mở.')){await post('eject',{root:where.root,confirm:true});where={root:'pi',path:'',offset:0,q:''};show(page)}break;
 case 'clip':case 'zip':{
  const items=selected();if(!items.length)return toast('Chọn tệp bằng ô vuông trước.');
  clip={op:v,items,root:where.root};toast('Mở thư mục đích rồi chọn Dán.');show(page);break
 }
 case 'clearClip':clip=null;show(page);break;
 case 'paste':{
  if(!clip)return;if(!confirm('Thực hiện '+({copy:'sao chép',move:'di chuyển và xóa nguồn sau khi đối chiếu',zip:'nén',unzip:'giải nén'}[clip.op])+' vào thư mục đang mở?'))return;
  await post('transfer',{...clip,dest:where.root,folder:where.path,name:'Pi-'+Date.now()+'.zip',confirm:true});clip=null;show('tasks');break
 }
 case 'pick':Pi.pick();break;
 case 'download':{
  const f=files[idx],p='/v1/download?'+query({root:where.root,path:item(idx).path});uploadStart=Date.now();
  await call(id=>Pi.download(id,p,f.name),14400000);toast('Đã tải tệp về điện thoại.');if($('meter'))$('meter').innerHTML='';break
 }
 case 'upload':{
  if(where.root==='Net')return toast('Gửi vào Chung hoặc USB trước, rồi sao chép sang NAS.');
  const dir={...where};let n=0;
  try{for(const f of [...picked]){
   if($('meter'))$('meter').textContent='Đang chờ Pi kiểm tra nơi lưu…';
   uploadStart=Date.now();await call(id=>Pi.upload(id,f.id,'/v1/upload?'+query({root:dir.root,path:dir.path,name:f.name,rid:id})),14400000);
   picked=picked.filter(p=>p.id!==f.id);n++
  }}catch(e){
   if($('meter'))$('meter').textContent=(n?'Đã lưu '+n+' tệp. ':'')+e.message;
   renderIncoming();throw e
  }
  toast('Đã lưu '+n+' tệp.');if(page==='files')show(page);break
 }
 case 'cancelIO':Pi.cancel(v);break;
 case 'smb':$('extra').innerHTML=card(fld('host','IPv4 của NAS hoặc máy Windows')+fld('shareName','Thư mục chia sẻ (nếu biết)')+fld('login','Tài khoản Windows')+fld('pwd','Mật khẩu','','password')+actions(btn('login','Đăng nhập','primary'),btn('logout','Ngắt SMB')));break;
 case 'login':case 'logout':{
  let d=a==='login'?{host:val('host'),user:val('login'),password:val('pwd'),folder:val('shareName')}:{disconnect:true};$('pwd').value='';await post('smb',d);await act('rootDir',a==='login'?'Net':'pi');break
 }
 case 'pickPrint':toPrint={root:where.root,...item(idx)};show('paper');break;
 case 'print':case 'printCancel':case 'scan':{
  if(!confirm(a==='scan'?'Quét tài liệu và lưu vào Pi?':a==='print'?'Gửi tới hàng đợi in đã chọn?':'Hủy tài liệu trong hàng đợi?'))return
  const d=a==='scan'?{op:'scan',dpi:+val('dpi'),format:val('format')}:a==='printCancel'?{op:'cancel',job:v}:
  {...(v==='print'?toPrint:{}),op:v,printer:val('printer'),copies:+val('copies'),paper:val('paper'),duplex:yes('duplex'),color:yes('color')};
  await post('paper',{...d,confirm:true});show(a==='printCancel'?'paper':'tasks');break
 }
 case 'voice':Pi.voice();break;
 case 'dropPic':attach='';aiPick=false;$('attachment').textContent='';break;
 case 'picture':aiPick=true;if(v==='file')Pi.pick();else Pi.shot();break;
 case 'suggest':$('question').value=v;await act('ask','local');break;
 case 'ask':{
  let text=val('question').trim(),online=v==='online';if(!text)return toast('Nhập một câu hỏi hoặc chọn gợi ý.');
  if(online&&!confirm('Gửi câu hỏi, số liệu chẩn đoán đã lọc'+(attach?' và ảnh đã chọn':'')+' tới GPT? Kiểm tra ảnh để tránh chia sẻ dữ liệu riêng.'))return;
  let c=epoch;$('reply').innerHTML=sub('Pi đang kiểm tra…');
  let r=await post('ai',{text,online,confirm:online,image:online?attach:''});if(epoch!==c)return
  answer=[r.local,r.reply,r.warning].filter(Boolean).join('\n\n');
  $('reply').innerHTML='<b>'+esc(r.source)+'</b><p>'+esc(answer)+'</p>'+actions(btn('speak','Đọc kết quả'),go(r.target,labels[r.target],'primary'));break
 }
 case 'speak':Pi.speak(answer);break;
 }
}
document.addEventListener('click',async e=>{
 const b=e.target.closest('button');if(!b||b.disabled)return
 if(b.id==='back'){back();return}
 if(b.dataset.go){show(b.dataset.go);return}
 b.disabled=true;
 try{await act(b.dataset.do,b.dataset.v)}catch(e){fail(e)}finally{b.disabled=false}
});
document.addEventListener('visibilitychange',reconnect);

// Same deterministic UTC+7 lunar calculation as pi3ui/calendar-calc.h.
const lunarDate=(()=>{
 const dayNumber=(year,month,day)=>Date.UTC(year,month-1,day)/86400000+2440588;
// Approximate astronomical events, not a perpetual almanac. Equations from
// Meeus, Astronomical Algorithms (2nd ed., ch. 25 and 49). Delta T uses the
// NASA polynomial estimates. Near midnight, a prediction can differ by a day.
const epoch=2451550.09765,cycle=29.530588853,localMidnight=.5+7./24.;
function sine(deg){return Math.sin(deg*0.017453292519943295);}
function deltaDays(year){
 let t=year-2000,sec;
 if(year<1986){
  let a=year-1975;
  sec=45.45+a*(1.067+a*(-1./260-a/718));
 }else if(year<2005){
  sec=63.86+t*(.3345+t*(-.060374+t*(.0017275+t*(.000651814+t*.00002373599))));
 }else if(year<2050)sec=62.92+.32217*t+.005589*t*t;
 else {
  let u=(year-1820)/100;
  sec=-20+32*u*u-.5628*(2150-year);
 }
 return sec/86400.;
}
function moon(k){
 let t=k/1236.85,t2=t*t,t3=t*t2,t4=t*t3;
 let e=1-.002516*t-.0000074*t2;
 let sun=2.5534+29.10535670*k-.0000014*t2-.00000011*t3;
 let a=201.5643+385.81693528*k+.0107582*t2+.00001238*t3-.000000058*t4;
 let f=160.7108+390.67050284*k-.0016118*t2-.00000227*t3+.000000011*t4;
 let node=124.7746-1.56375580*k+.0020672*t2+.00000215*t3;
 let jde=epoch+cycle*k+.0001337*t2-.000000150*t3+.00000000073*t4;
 let correction=-.40720*sine(a)+.17241*e*sine(sun)+.01608*sine(2*a)+.01039*sine(2*f)
  +.00739*e*sine(a-sun)-.00514*e*sine(a+sun)+.00208*e*e*sine(2*sun)
  -.00111*sine(a-2*f)-.00057*sine(a+2*f)+.00056*e*sine(2*a+sun)
  -.00042*sine(3*a)+.00042*e*sine(sun+2*f)+.00038*e*sine(sun-2*f)
  -.00024*e*sine(2*a-sun)-.00017*sine(node)-.00007*sine(a+2*sun)
  +.00004*(sine(2*a-2*f)+sine(3*sun))+.00003*sine(a+sun-2*f)
  +.00003*sine(2*a+2*f)-.00003*sine(a+sun+2*f)+.00003*sine(a-sun+2*f)
  -.00002*(sine(a-sun-2*f)+sine(3*a+sun))+.00002*sine(4*a);
 const planet=[
  [325,299.77,.107408],[165,251.88,.016321],[164,251.83,26.651886],
  [126,349.42,36.412478],[110,84.66,18.206239],[62,141.74,53.303771],
  [60,207.14,2.453732],[56,154.84,7.306860],[47,34.52,27.261239],
  [42,207.19,.121824],[40,291.34,1.844379],[37,161.72,24.198154],
  [35,239.56,25.513099],[23,331.55,3.592518]
 ];
 for(const p of planet)correction+=p[0]*.000001*sine(p[1]+p[2]*k-(p[0]==325?.009173*t2:0));
 return Math.trunc(Math.floor(jde+correction-deltaDays(2000+t*100)+localMidnight));
}
function sector(day){
 // Solar longitude at local midnight. A change of sector means that
 // the intervening lunar month contains a major solar term (trung khí).
 let d=day-localMidnight-2451545.;
 let t=(d+deltaDays(2000+d/365.2425))/36525.;
 let mean=280.46646+t*(36000.76983+.0003032*t);
 let a=357.52911+t*(35999.05029-.0001537*t);
 let center=(1.914602-t*(.004817+.000014*t))*sine(a)
              +(.019993-.000101*t)*sine(2*a)+.000289*sine(3*a);
 let lng=mean+center-.00569-.00478*sine(125.04-1934.136*t);
 return Math.trunc(Math.floor(lng/30)+12000)%12;
}
function winter(year){
 // Find the lunation containing the December solstice (longitude 270°).
 let k=Math.trunc(Math.floor((dayNumber(year,12,21)-epoch)/cycle));
 for(let i=k-1;i<=k+1;i++)if(sector(moon(i))<9&&sector(moon(i+1))>=9)return i;
 return k;
}
 let start=[],extra,season;
 function build(y){
  season=y;const k=winter(y),count=winter(y+1)-k;
  start=Array.from({length:count+1},(_,i)=>moon(k+i));extra=-1;
  if(count===13)for(let i=1;i<count;i++)if(sector(start[i])===sector(start[i+1])){extra=i;break}
 }
 return (y,m,d)=>{
  const n=dayNumber(y,m,d);
  if(!start.length||n<start[0]||n>=start[start.length-1])build(y-1);
  if(n>=start[start.length-1])build(y);
  let i=0;while(i+1<start.length&&n>=start[i+1])++i;
  const serial=10+i-Number(extra>=0&&i>=extra);
  return [season+Math.floor(serial/12),serial%12+1,n-start[i]+1,i===extra]
 }
})();
function calendar(){
 const now=new Date(Date.now()+7*3600000);
 let y,m,d;
 function today(){y=now.getUTCFullYear();m=now.getUTCMonth()+1;d=now.getUTCDate()}
 function redraw(){
  const count=new Date(Date.UTC(y,m,0)).getUTCDate(),gap=(new Date(Date.UTC(y,m-1,1)).getUTCDay()+6)%7;
  d=Math.min(d,count);
  const [year,month,day,leap]=lunarDate(y,m,d);
  let days=['T2','T3','T4','T5','T6','T7','CN'].map(t=>'<b>'+t+'</b>').join('')+'<span></span>'.repeat(gap);
  for(let i=1;i<=count;i++){
   const [,a,b]=lunarDate(y,m,i);
   days+='<button data-date="'+i+'" class="'+(i===d?'primary':'')+'">'+i+'<small>'+b+(b===1?'/'+a:'')+'</small></button>'
  }
  frame('<div class="row">'+btn('month','‹','','-1')+'<div><h2>Tháng '+m+' / '+y+'</h2></div>'+btn('month','›','','1')+'</div>'+
   '<div class="month">'+days+'</div>'+card('<h3>Ngày '+d+'/'+m+'/'+y+'</h3><p class="ok">Âm lịch '+day+'/'+month+(leap?' nhuận':'')+'/'+year+'</p>'+actions(btn('month','−1 năm','','-12'),btn('month','Hôm nay','','0'),btn('month','+1 năm','','12')))+sub('Lịch Việt · UTC+7 · Ngày âm tính gần đúng.'))
  root.querySelectorAll('[data-date]').forEach(b=>b.onclick=()=>{d=+b.dataset.date;redraw()});
  root.querySelectorAll('[data-do=month]').forEach(b=>b.onclick=()=>{
   if(!+b.dataset.v)today();
   else {const value=Math.max(1970*12,Math.min(2099*12+11,y*12+m-1+Number(b.dataset.v)));m=value%12+1;y=Math.floor(value/12)}
   redraw()
  })
 }
 today();redraw()
}
function calc(){
 let value='0',left=0,op='',waiting=false,issue='';
 const keys=['C','⌫','%','÷','7','8','9','×','4','5','6','−','1','2','3','+','±','0','.', '='];
 frame('<div class="machine">'+card('<small id="formula">Máy tính cầm tay</small><output id="digits">0</output>')+
  '<div class="keys">'+keys.map(key=>btn('digit',key,key==='='?'primary':key==='C'?'danger':'',key)).join('')+'</div></div>');
 function save(n){
  if(!Number.isFinite(n)){issue='Vượt giới hạn';return}
  value=String(Number(n.toPrecision(12)));waiting=true
 }
 function press(k){
  if(k==='C'||issue){left=0;op='';value='0';issue='';waiting=false}
  if(/^[0-9.]$/.test(k)){
   if(waiting){value='0';waiting=false}
   if(k==='.'&&value.includes('.'))return;
   if(value.length<14)value=k!=='.'&&/^-?0$/.test(value)?value.slice(0,-1)+k:value+k
  }else if(k==='±')value=value.startsWith('-')?value.slice(1):'-'+value;
  else if(k==='⌫'){if(!waiting)value=value.length<2||value.slice(0,-1)==='-'?'0':value.slice(0,-1)}
  else if(k==='%'){if(!waiting){save((op==='+'||op==='−'?left:1)*Number(value)/100);waiting=false}}
  else if(k!=='C'){
   const n=Number(value);
   if(op&&!waiting){
    if(op==='÷'&&n===0)issue='Không thể chia cho 0';
    else save(op==='+'?left+n:op==='−'?left-n:op==='×'?left*n:left/n)
   }
   left=Number(value);op=k==='='?'':k;waiting=true
  }
  $('formula').textContent=issue|| (op?left+' '+op:'Máy tính cầm tay');
  $('digits').textContent=issue?'—':value
 }
 root.querySelectorAll('[data-do=digit]').forEach(b=>b.onclick=()=>press(b.dataset.v))
}
// Explicit user navigation leaves this bridge-enabled WebView. Android handles media, history and page rendering.
function web(){
 fullscreen(true);document.body.classList.add('mirroring');
 const paths={
  movie:'M4 5H20V19H4ZM10 9L15 12L10 15Z',photos:'M3 4H21V20H3ZM3 15L9 10L15 16L18 13L21 16M17 9H17.1',

  arrow:'M5 12H19L13 6M19 12L13 18',search:'M18 10.5A7.5 7.5 0 1 1 3 10.5A7.5 7.5 0 1 1 18 10.5M16 16L21 21',
  arrowUp:'M5 19L19 5M5 5H19V19',history:'M3 4V10H9M3.5 10A8.5 8.5 0 1 1 5 17M12 7V12L16 14',
  translate:'M2 6H14M8 3V6M5 8Q7 13 12 15M12 6Q11 13 3 17M12 21L17 10L22 21M14 17H20',
  chip:'M5 5H19V19H5ZM9 9H15V15H9ZM9 2V5M15 2V5M9 19V22M15 19V22M2 9H5M2 15H5M19 9H22M19 15H22'
 };
 const sym=k=>paths[k]?'<svg aria-hidden="true" viewBox="0 0 24 24"><path d="'+paths[k]+'"/></svg>':icon(k);
 const quick=[['Google','search','https://www.google.com/'],['Dịch','translate','https://translate.google.com/'],
              ['YouTube','movie','https://www.youtube.com/'],['Pi Docs','chip','https://www.raspberrypi.com/documentation/']];
 root.innerHTML='<div id="webUI">'+
 '<div class="webBar" id="webTop"><button data-go="apps" aria-label="Ứng dụng Pi">'+icon('apps')+'</button>'+
 '<div class="omni">'+sym('search')+'<input id="url" inputmode="search" autocomplete="off" autocapitalize="none" autocorrect="off" spellcheck="false" maxlength="250" aria-label="Địa chỉ hoặc tìm kiếm" placeholder="Tìm kiếm hoặc nhập địa chỉ" enterkeyhint="go">'+
 '<button data-do="webGo" aria-label="Mở trang">'+sym('arrow')+'</button></div></div>'+
 '<div id="webArea">'+
 '<div id="welcome"><section id="webStart">'+
 '<div class="sky"><svg viewBox="0 0 480 230" preserveAspectRatio="none" aria-hidden="true"><path fill="#22486e" d="M0 138Q85 98 152 150T290 143T480 117V230H0Z"/><path fill="#183552" d="M0 120Q100 135 195 180T354 172T480 140V230H0Z"/><path fill="#10263d" d="M0 164Q73 152 172 194T343 201T480 180V230H0Z"/></svg>'+
 '<span class="orbit" aria-hidden="true"></span><h2>Trình duyệt</h2><small>Chrome trên điện thoại</small></div>'+
 '<div class="webModes" role="group" aria-label="Tìm kiếm">'+['Web','Hình ảnh','Video'].map((t,i)=>'<button data-mode="'+i+'" aria-pressed="'+(i===0)+'">'+sym(['web','photos','movie'][i])+t+'</button>').join('')+'</div>'+
 '<div class="webLinks">' +quick.map(([title,glyph],i)=>'<button data-link="'+i+'"><span>'+sym(glyph)+'</span>'+title+'</button>').join('')+'</div>'+
 '<div id="lanLink"><button id="ipOpen">'+sym('lan')+'<span>Thiết bị nội bộ<small>Nhập địa chỉ IP</small></span>'+sym('arrowUp')+'</button></div>'+
 '<div id="recents" hidden><div class="recentHeader"><strong>Đã mở trong phiên</strong><button id="forgetSites">Xóa</button></div><div id="recentSites"></div></div></section>'+
 '</div></div></div>';
 const url=$('url'),start=$('webStart'),recent=$('recentSites'),list=$('recents');
 let sites=[],mode=0;
 function renderRecent(){
  list.hidden=!sites.length;
  recent.replaceChildren(...sites.map(origin=>{
   const b=document.createElement('button');
   b.innerHTML=sym('history')+'<span></span>'+sym('arrowUp');
   b.querySelector('span').textContent=new URL(origin).host;
   b.onclick=()=>launch(origin);return b
  }))
 }
 // Keep only origins of explicitly opened links until this panel closes.
 function launch(address){
  let u;
  try{
   u=new URL(address);
   if(!['https:','http:'].includes(u.protocol)||u.username||u.password||!u.hostname||u.href.length>2048)throw Error();
  }catch{toast('Kiểm tra lại địa chỉ trang web.');return}
  try{
   if(typeof Pi.openBrowser!=='function'||Pi.openBrowser(u.href)===false)throw Error();
  }catch{toast('Không mở được trình duyệt trên điện thoại.');return}
  sites=[u.origin,...sites.filter(x=>x!==u.origin)].slice(0,8);
  renderRecent();url.blur()
 }
 function choose(i){
  mode=i;url.placeholder=['Tìm kiếm hoặc nhập địa chỉ','Tìm hình ảnh','Tìm video'][i];
  start.querySelectorAll('[data-mode]').forEach(b=>b.setAttribute('aria-pressed',String(+b.dataset.mode===i)))
 }
 start.querySelectorAll('[data-mode]').forEach(b=>b.onclick=()=>{choose(+b.dataset.mode);url.focus()});
 $('forgetSites').onclick=()=>{sites=[];renderRecent()};
 start.querySelectorAll('[data-link]').forEach(b=>b.onclick=()=>launch(quick[+b.dataset.link][2]));
 $('ipOpen').onclick=()=>{choose(0);url.focus();url.value='http://';url.setSelectionRange(7,7)};
 url.onfocus=()=>{if(url.value)url.select()};
 function goWeb(){
  const v=url.value.trim();if(!v)return url.focus();
  // Do not forward malformed addresses, credentials or non-web schemes to search.
  if(/[\\@]/.test(v.split(/[?#]/)[0])||/^[/?#]/.test(v)||/[\x00-\x1f\x7f]/.test(v))return toast('Kiểm tra lại địa chỉ trang web.');
  const explicit=/^https?:\/\/[^/\s]/i.test(v);
  if(!explicit&&v.includes(':')&&!/^[\w.-]+:\d+(?:[/?#]|$)/.test(v))
   return toast('Chỉ mở được địa chỉ HTTP hoặc HTTPS.');
  if(explicit)return launch(v);
  if(!/\s/.test(v)&&(v.includes('.')||v.includes(':')||v.includes('/'))){
   const lan=/^(?:10\.|192\.168\.|172\.(?:1[6-9]|2\d|3[01])\.)\d/.test(v)||/^[\w-]+(?:\.local)?(?:[:/]|$)/i.test(v);
   return launch((lan?'http://':'https://')+v)
  }
  const q=new URL('https://www.google.com/search');
  if(mode)q.searchParams.set('tbm',mode===1?'isch':'vid');
  q.searchParams.set('q',v);launch(q.href)
 }
 url.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();goWeb()}};
 root.querySelector('[data-do=webGo]').onclick=goWeb
}

nav();refresh();setInterval(refresh,4000);
