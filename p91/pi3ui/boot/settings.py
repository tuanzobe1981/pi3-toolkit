"""Guarded file operations shared by the Pi setup helpers."""
from pathlib import Path
import os, json, hashlib, tempfile, stat, time, shutil
from datetime import datetime
def base(path):
    top=Path(path).resolve()
    if not top.is_dir(): raise SystemExit('Root folder does not exist')
    return top
def dest(top,name):
    p=top/name.lstrip('/')
    if p.is_symlink() or top not in p.resolve().parents or (p.exists() and not p.is_file()):
        raise SystemExit('Unexpected path: '+str(p))
    return p
def atomic(p,data,mode=0o644):
    p.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix='.pi3ui-',dir=p.parent)
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        try:os.chmod(tmp,mode)
        except PermissionError:
            if '/boot/' not in str(p):raise
        os.replace(tmp,p)
    finally:
        Path(tmp).unlink(missing_ok=True)
def digest(data):return hashlib.sha256(data).hexdigest()
def update(top,changes,kind,apply):
    todo={}
    for name,data in changes.items():
        p=dest(top,name)
        if p.exists() and p.read_bytes()==data:continue
        todo[name]=data
        print(('Update ' if p.exists() else 'Create ')+str(p))
    if not apply:
        print('Dry run. Pass --apply to write.')
        return
    if not todo:
        print('Files unchanged.')
        return
    if top==Path('/') and os.geteuid()!=0:raise SystemExit('Apply needs root on the Pi.')
    root=top/'var/backups/pi3ui'
    if top not in root.resolve().parents:raise SystemExit('Invalid backup path')
    root.mkdir(parents=True,exist_ok=True)
    folder=Path(tempfile.mkdtemp(prefix=kind+'-'+datetime.now().strftime('%Y%m%d-%H%M%S-'),dir=root))
    items={}
    for i,(name,data) in enumerate(todo.items()):
        p=dest(top,name)
        entry={'after':digest(data),'copy':None,'mode':0o644}
        if p.is_file():
            entry.update(copy=str(i),mode=stat.S_IMODE(p.stat().st_mode),before=digest(p.read_bytes()))
            shutil.copyfile(p,folder/str(i))
        items[name]=entry
    (folder/'manifest.json').write_text(json.dumps({'kind':kind,'items':items},indent=2))
    print('Backup:',folder)
    for name,data in todo.items():
        atomic(dest(top,name),data,items[name]['mode'])
def restore(top,where,kind,allowed,apply):
    folder=Path(where).resolve()
    if folder.parent!=(top/'var/backups/pi3ui').resolve():raise SystemExit('Use a backup directory created by this tool.')
    info=json.loads((folder/'manifest.json').read_text())
    if info['kind']!=kind:raise SystemExit('Wrong backup type')
    todo=[]
    for name,e in info['items'].items():
        if name not in allowed:raise SystemExit('Unexpected backup target')
        p=dest(top,name)
        data=None
        if e['copy'] is not None:
            if not e['copy'].isdigit():raise SystemExit('Invalid backup index')
            data=(folder/e['copy']).read_bytes()
            if digest(data)!=e['before']:raise SystemExit('Damaged backup')
        if not p.exists() and data is None:continue
        if p.exists() and p.read_bytes()==data:continue
        if not p.exists() or digest(p.read_bytes())!=e['after']:
            raise SystemExit('Refusing to overwrite later edits: '+str(p))
        print('Restore',p)
        todo.append((p,data,e['mode']&0o777))
    if not apply:
        print('Dry run. Pass --apply to restore.')
        return
    for p,data,mode in todo:
        if data is None:p.unlink()
        else:atomic(p,data,mode)
