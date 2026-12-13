from pathlib import Path
from PIL import Image
import hashlib
for d in ['arm','zig','armfinal']:
 if not Path('validation/'+d).exists():continue
 files=list(Path('validation/'+d).glob('*.ppm'))
 bad=[]
 for p in files:
  with Image.open(p) as im, Image.open(Path('p91/pi3ui/previews',p.stem+'.png')) as ref:
   if im.size!=ref.size or im.convert('RGB').tobytes()!=ref.convert('RGB').tobytes():bad.append(p.name)
 print(d,len(files),'frames, differences',len(bad),bad[:5])
