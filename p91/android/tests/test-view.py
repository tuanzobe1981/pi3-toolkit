"""Local WebView assets only. Chromium + Playwright. No APK or phone required."""
import os, sys, shutil, base64
from pathlib import Path
from playwright.sync_api import sync_playwright
base=Path(__file__).resolve().parents[1]/'app/src/main'
out=Path(sys.argv[1]) if len(sys.argv)>1 else None
if out:out.mkdir(parents=True,exist_ok=True)
fake="""window.control=true;window.changes=[];window.frameReads=0;window.locked=false;window.uploads=[];
window.urls=[];window.Pi={openBrowser(url){window.urls.push(url);return true},
  ready(){},fullscreen(){},vibrate(){},home(){},pick(){},preview(id){piReply(id,200,'data:image/jpeg;base64,/9j/2Q==')},
  upload(id,file,path){
    window.uploads.push(file);
    const answer=file==='one'?[200,{}]:[507,{error:'Không đủ chỗ. Pi cần giữ 2 GiB trống.'}];
    setTimeout(()=>piReply(id,answer[0],JSON.stringify(answer[1])),1);
  },
  info(){return JSON.stringify({method:'Wi-Fi',ip:'192.0.2.2',tag:'LAB90',name:'Máy công cụ'})},
  request(id,method,path,body){
    if(path==='/v1/frame')window.frameReads++;
    if(path.startsWith('/v1/web'))throw Error('No web requests on Pi');
    const data={
    state:{control:window.control,usb:[{name:'SSD',kind:'storage',label:'Ổ lưu trữ',port:'1-1',driver:'usb-storage',vid:'1234',pid:'0001'}],camera:{status:'hint',ip:'192.168.10.64'},screen:{locked:window.locked,page:'Trang chính',camera:'ip',ip:'192.168.10.64'},network:[{role:'builtin_lan',ifname:'eth0',link:true,ipv4:['192.168.10.250/24']},{role:'usb_wifi',ifname:'wlan1',link:true,selected:true,ipv4:['192.0.2.27/24']}],route:'wlan1',internet:'full',conflicts:[],system:{cpu_pct:12,ram_available_mib:486,temp_c:47},ai:true,connected:1},
    tasks:[{state:'running',id:'1',title:'Chép vào USB',device:'Pi',started:1797087600,done:1800000,total:3200000,note:'Đang thực hiện'}],
    files:{roots:[{id:'pi',name:'Pi'},{id:'usb1',name:'USB'}],files:[{name:'Ảnh công trình',dir:true},{name:'Tài liệu.pdf',size:95000,dir:false}],count:2},
    paper:{printers:[],jobs:[],scanner:false,cups:false},network:{profiles:[{mode:'ap',ifname:'wlan0',ssid:'Pi-TEST',active:true,remember:true}]},'camera/profiles':[],
    frame:window.tftHome?'data:image/png;base64,HOME_IMAGE':'data:image/png;base64,MENU_IMAGE'
    }[path.slice(4).split('?')[0]];
    if(method!=='GET')window.changes.push(JSON.parse(body));
    setTimeout(()=>piReply(id,200,typeof data==='string'?data:JSON.stringify(data||{ok:true})),1)
  }};"""
menu=base.parents[3]/'pi3ui/previews/menu.png'
for key,image in [('MENU_IMAGE',menu),('HOME_IMAGE',menu.with_name('home.png'))]:
    fake=fake.replace(key,base64.b64encode(image.read_bytes()).decode())
def route(r):
    name=r.request.url.split('/')[-1]
    if name not in ('index.html','app.js','style.css','qt.webp'):return r.abort()
    r.fulfill(path=str(base/('res/drawable-nodpi' if name=='qt.webp' else 'assets')/name))
with sync_playwright() as pw:
    chrome=base.parents[4]/'host-tools/chrometest/usr/lib/chromium/chromium-headless-shell'
    browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM') or (str(chrome) if chrome.exists() else shutil.which('chromium')))
    for w,h in [(390,844),(844,390),(320,640)]:
        p=browser.new_page(viewport={'width':w,'height':h},has_touch=True)
        errors=[]
        p.on('pageerror',lambda e:errors.append(str(e)))
        p.route('**/*',route);p.add_init_script(fake)
        p.goto('https://pi.invalid/index.html')
        p.set_default_timeout(4000)
        p.wait_for_selector('.launcher')
        assert p.evaluate("page==='apps'&&changes.length===0&&!frameReads&&!document.querySelector('.hero')")
        for tab in ('apps','devices','extras'):
            p.locator('#nav [data-go="'+tab+'"]').tap()
            p.wait_for_selector('.app')
            assert p.locator('.app').count()==8
            widths=p.locator('.app').evaluate_all('(buttons)=>buttons.map(b=>[b.offsetLeft,b.offsetTop,b.offsetWidth,b.offsetHeight])')
            assert len(set(x[0] for x in widths))==(4 if w>h else 2),widths
            assert min(x[2] for x in widths)>=135 and min(x[3] for x in widths)>=92
            assert p.evaluate('document.documentElement.scrollWidth')<=w
            if out:p.screenshot(path=str(out/('Android-%s-%d.png'%(tab,w))))
        assert p.evaluate("changes.length===0&&!frameReads")
        p.locator('[data-go=calendar]').tap()
        p.wait_for_selector('.month')
        assert p.evaluate("lunarDate(1985,1,21)")==[1985,1,1,False]
        assert p.evaluate("lunarDate(2025,7,25)")==[2025,6,1,True]
        assert p.evaluate("lunarDate(2026,2,17)")==[2026,1,1,False]
        assert p.evaluate("lunarDate(2033,12,22)")==[2033,11,1,True]
        p.evaluate('piBack()')
        p.locator('[data-go=calc]').tap()
        for key in ['7','×','8','=']:
            p.locator('[data-do=digit][data-v="'+key+'"]').tap()
        assert p.locator('#digits').inner_text()=='56'
        p.evaluate('piBack()')
        p.locator('[data-v=smb]').tap()
        p.wait_for_selector('#host')
        assert p.evaluate('!changes.length&&!frameReads')
        p.evaluate('piBack()')
        # One tap to join the current TFT. The other display can switch
        # applications without any navigation command originating here.
        p.locator('#shareScreen').tap()
        p.wait_for_selector('#mirror')
        assert p.evaluate('frameReads>0 && !changes.length')
        p.evaluate("window.centerPixel=()=>$('mirror').getContext('2d').getImageData(240,160,1,1).data.join(',')")
        assert p.evaluate('centerPixel()')=='0,16,32,255'
        p.evaluate('window.tftHome=true')
        p.wait_for_function("centerPixel()==='8,36,74,255'")
        assert p.evaluate('!changes.length && frameReads>=2')
        p.locator('.pad [data-go=apps]').tap()
        p.wait_for_selector('.launcher')
        assert p.evaluate("page==='apps' && !full && !changes.length")
        p.evaluate('window.tftHome=false')
        p.locator('.app[data-go=lan]').tap()
        p.wait_for_function("page==='lan'")
        p.locator('#shareScreen').tap()
        p.wait_for_selector('#mirror')
        assert p.evaluate("!changes.length && centerPixel()==='0,16,32,255'")
        p.locator('.pad [data-go=apps]').tap()
        p.locator('#nav [data-go=extras]').tap()
        p.locator('.app[data-go=screen]').tap()
        p.wait_for_selector('#mirror')
        if out:p.screenshot(path=str(out/('Android-screen-%d.png'%w)))
        box=p.locator('#mirror').bounding_box()
        assert box['width']>=w*.85 and box['height']>=h*(.82 if w>h else .62),box
        assert p.evaluate("""()=>{
           const a=$('mirror').getBoundingClientRect(),b=document.querySelector('.pad').getBoundingClientRect();
           return a.bottom<=b.top||a.right<=b.left
        }""")
        p.touchscreen.tap(box['x']+box['width']*.25,box['y']+box['height']*.75)
        p.wait_for_function("changes.length===1")
        assert p.evaluate("changes[0].op==='tap' && Math.abs(changes[0].x-120)<=1 && Math.abs(changes[0].y-240)<=1")
        p.wait_for_selector('#keyboard:enabled')
        p.locator('#keyboard').tap()
        p.fill('#inputText','192.0.2.30');p.locator('[data-do=sendText]').tap()
        p.wait_for_function("changes.length===2&&changes[1].text==='192.0.2.30'")
        p.evaluate("window.locked=true;refresh()")
        p.wait_for_selector('#mirror',state='hidden')
        p.touchscreen.tap(box['x']+box['width']*.25,box['y']+box['height']*.75)
        assert p.evaluate("changes.length===2")
        p.evaluate("window.locked=false;refresh()")
        p.wait_for_selector('#mirror')
        p.evaluate('window.piBack()')
        assert p.evaluate("page==='extras'&&!full")
        p.locator('#nav [data-go=apps]').tap()
        p.locator('.app[data-v=ipscan]').tap()
        p.wait_for_selector('#mirror')
        assert p.evaluate("changes.length===3 && changes[2].op==='open' && changes[2].page==='ipscan'")
        p.evaluate("piBack();window.changes=[]")
        p.locator('.app[data-go=web]').tap()
        p.wait_for_selector('#url')
        assert p.evaluate('document.documentElement.scrollWidth<=innerWidth&&$("welcome").scrollWidth<=innerWidth')
        assert p.locator('#ipOpen').bounding_box()['y']+p.locator('#ipOpen').bounding_box()['height']<=h
        if out and w in (390,844):p.screenshot(path=str(out/('Web-Android-%d.png'%w)))
        p.fill('#url','https://example.org/test?a=hidden')
        p.locator('[data-do=webGo]').tap()
        assert p.evaluate("!changes.length&&urls[0]==='https://example.org/test?a=hidden'&&!$('recentSites').textContent.includes('hidden')")
        p.locator('#recentSites button').first.tap()
        assert p.evaluate("urls[1]==='https://example.org/'")
        for i,kind in enumerate(['','isch','vid']):
            p.locator('[data-mode="%d"]'%i).tap()
            p.fill('#url','Mạng LAN máy tính')
            p.press('#url','Enter')
            assert p.evaluate("""kind=>{const u=new URL(urls.at(-1));return u.hostname==='www.google.com'&&(u.searchParams.get('tbm')||'')===kind&&u.searchParams.get('q')==='Mạng LAN máy tính'}""",kind)
        p.locator('[data-link="2"]').tap()
        assert p.evaluate("urls.at(-1)==='https://www.youtube.com/'")
        p.locator('#ipOpen').tap()
        assert p.input_value('#url')=='http://'
        p.fill('#url','192.168.1.20:8080')
        p.press('#url','Enter')
        assert p.evaluate("urls.at(-1)==='http://192.168.1.20:8080/'&&!changes.length")
        if out and w==390:
            p.fill('#url','');p.evaluate("$('url').blur()");p.screenshot(path=str(out/'Web-Android-recent.png'))
        before=p.evaluate('urls.length')
        for value in ['javascript:alert(1)','file:///secret','https://user:p@host.test','intent://example.org/']:
            p.fill('#url',value);p.press('#url','Enter')
        assert p.evaluate('urls.length')==before
        p.evaluate("$('toast').textContent=''")
        p.locator('#forgetSites').tap()
        assert p.locator('#recents').is_hidden()
        p.evaluate('piBack()')
        assert p.evaluate("page==='apps'&&!full&&!document.body.classList.contains('mirroring')&&!changes.length")
        p.evaluate("show('tools')")
        assert not p.locator('[data-do=open][data-v=web]').count()
        p.evaluate("window.changes=[]")
        p.evaluate("show('home')")
        p.wait_for_selector('.hero');p.wait_for_function("document.querySelector('.hero img').naturalWidth>0")
        for k in 'home files tasks tools camera ai usb paper screen network'.split():
            if k in ['files','tasks','camera']:p.locator('#nav [data-go="'+k+'"]').tap()
            else:p.evaluate('k=>show(k)',k)
            p.wait_for_timeout(95)
            a=p.evaluate('()=>[page,document.documentElement.scrollWidth,root.innerText.slice(0,65),document.getElementById("toast").innerText]')
            assert a[0]==k and a[1]<=w and a[2] and 'Đang tải' not in a[2] and not a[3] and not errors,(w,k,a,errors)
            if k=='ai':
                p.evaluate("piVoice('Hỗ trợ máy in')")
                assert p.locator('#question').input_value()=='Hỗ trợ máy in'
                p.locator('[data-do=picture][data-v=file]').tap()
                p.evaluate("piFiles([{id:'fixture'}])")
                assert p.evaluate("attach.startsWith('data:image/jpeg;')")
                p.locator('[data-do=dropPic]').tap()
                assert p.evaluate("!attach && !document.getElementById('preview')")
            if out and ((w==390 and k in ('home','ai','network','tools','files')) or (w==844 and k=='camera')):
                p.screenshot(path=str(out/('Android-%s-%d.png'%(k,w))))
        p.once('dialog',lambda d:d.dismiss());p.locator('[data-do=netForget]').tap()
        assert not p.evaluate('changes')
        p.once('dialog',lambda d:d.accept());p.locator('[data-do=netForget]').tap()
        p.wait_for_function('changes.length===1')
        assert p.evaluate("changes[0].forget && changes[0].ifname==='wlan0' && changes[0].op==='stop'")
        p.evaluate("show('files')")
        p.wait_for_selector('#incoming',state='attached')
        p.evaluate("piFiles([{id:'one',name:'A.pdf'},{id:'two',name:'B.pdf'},{id:'three',name:'C.pdf'}])")
        p.locator('[data-do=upload]').tap()
        p.wait_for_function("document.getElementById('meter').textContent.includes('2 GiB')")
        assert p.evaluate("uploads.join()==='one,two' && picked.map(i=>i.id).join()==='two,three'")
        assert 'Đã lưu 1 tệp.' in p.locator('#meter').inner_text()
        assert 'A.pdf' not in p.locator('#incoming').inner_text()
        p.evaluate("async()=>{show('home');window.control=false;await refresh();show('tools')}")
        p.wait_for_timeout(60)
        assert p.evaluate("page==='home'&&$('shareScreen').hidden") and not errors
        p.evaluate("window.control=true;refresh()")
        p.wait_for_selector('.launcher')
        assert p.evaluate("page==='apps'") and not errors
        print('PASS',w,h,'launcher, shared TFT follows physical changes with zero phone commands, 24 tiles, calendar, calculator, SMB shortcut, TFT tap, text, protected page, open, external Android web/image/video search, LAN, URL rejection, recent origins, zero Pi browser calls, auto-grant, 10 pages, no horizontal overflow, mock voice input + attach/remove, cancel/confirm forget, 507 stops batch and retains pending items, read-only mode')
        p.close()
    browser.close()
