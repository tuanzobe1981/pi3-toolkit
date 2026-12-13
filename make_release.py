from pathlib import Path
import importlib.util,hashlib,zipfile,json,shutil,sys
ROOT=Path(__file__).resolve().parent
def calc(b):return hashlib.sha256(b).hexdigest()
def sums(d):return ''.join(calc(d[n])+'  '+n+'\n' for n in sorted(d)).encode()
def writezip(dest,records):
    dest.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(dest,'w') as z:
        for rel,body in sorted(records.items()):
            if rel.endswith('.py'):compile(body,rel,'exec')
            info=zipfile.ZipInfo(rel,(2026,12,13,12,0,0))
            info.create_system=3
            info.external_attr=0o100644<<16
            z.writestr(info,body,zipfile.ZIP_DEFLATED,compresslevel=6)
    with zipfile.ZipFile(dest) as z:assert not z.testzip()
    print(dest,dest.stat().st_size,calc(dest.read_bytes()))
def build():
    base=ROOT/'p91'
    spec=importlib.util.spec_from_file_location('installer',base/'install.py')
    i=importlib.util.module_from_spec(spec);spec.loader.exec_module(i)
    files=['install.py','verify_local.py','observe.py','connect/api.py']
    data={k:(base/k).read_bytes() for k in files}
    import runpy
    apk=(ROOT/'dist/android-unsigned.apk').read_bytes()
    runpy.run_path(str(ROOT/'win/signapk.py'))['_payload'](apk,True)
    import io
    with zipfile.ZipFile(io.BytesIO(apk)) as z:
        for name in ('app.js','index.html','style.css'):
            if z.read('assets/'+name)!=(base/'android/app/src/main/assets'/name).read_bytes():
                raise ValueError('Stale APK asset: '+name)
    data['android-unsigned.apk']=apk
    data[i.NATIVE]=(ROOT/'pi-ui-gnu').read_bytes()
    i.armhf(data[i.NATIVE])
    pins={k:calc(v) for k,v in sorted(data.items())}
    if pins['connect/api.py']==runpy.run_path(str(ROOT/'pack/baseline.py'))['PINS']['connect/api.py']:
        raise ValueError('R4 requires the API with the Pi browser removed')
    if pins[i.NATIVE]==runpy.run_path(str(ROOT/'pack/baseline.py'))['UI_PIN']:
        raise ValueError('R4 must have a different native UI binary from R3')
    (ROOT/'pack/pins.py').write_text("RELEASE='09.1-R4'\nUI_PIN="+repr(pins[i.NATIVE])+"\nPINS="+json.dumps(pins,indent=2,sort_keys=True)+"\n")
    payload={'data/'+k:v for k,v in data.items()}
    payload.update({k:(ROOT/'pack'/k).read_bytes() for k in ['pins.py','ship.py','__main__.py','baseline.py','unweb.py']})
    payload['signapk.py']=(ROOT/'win/signapk.py').read_bytes()
    payload['deliver.py']=(ROOT/'win/deliver.py').read_bytes()
    writezip(ROOT/'dist/PI3-09.1-R4.zip',payload)
if __name__=='__main__':build()
