"""Generate the gallery example 480×320 RGB565 texture for a fresh device, no external photos."""
import math,random,struct
from pathlib import Path
import cairosvg,io
from PIL import Image
p=Path(__file__).resolve().parents[1]/'assets'
r=random.Random(65)
svg=['''<svg viewBox="0 0 480 320" width="480" height="320" xmlns="http://www.w3.org/2000/svg"><defs>
<linearGradient id="d" x2="0" y2="1"><stop stop-color="#061333"/><stop offset=".38" stop-color="#22618c"/><stop offset=".75" stop-color="#fd9985"/><stop offset="1" stop-color="#ffce8d"/></linearGradient>
<linearGradient id="w" x2="0" y2="1"><stop stop-color="#ffb692"/><stop offset=".38" stop-color="#4278a3"/><stop offset="1" stop-color="#071b36"/></linearGradient>
<radialGradient id="sun"><stop stop-color="#ffbf68"/><stop offset="1" stop-color="#ff7654" stop-opacity="0"/></radialGradient></defs>
<rect width="480" height="192" fill="url(#d)"/><circle cx="285" cy="133" r="124" fill="url(#sun)"/>
<circle cx="285" cy="133" r="33" fill="#ffecb1"/>''']
def add(s):svg.append(s)
for i in range(72):
 x,y=r.randrange(480),r.randrange(4,83)
 add(f'<circle cx="{x}" cy="{y}" r="{r.uniform(.15,.82)}" fill="#fff" opacity="{r.uniform(.2,.76)}"/>')
for i in range(26):
 x,y=r.uniform(-50,465),r.randrange(85,148)
 add(f'<ellipse cx="{x}" cy="{y}" rx="{r.randrange(12,69)}" ry="{r.uniform(.3,1.9)}" fill="#ffdec3" opacity="{r.uniform(.06,.35)}"/>')
for x,y,z in [(198,84,1.2),(174,94,.8),(209,73,.55),(229,87,.52),(155,80,.46)]:
 add(f'<path d="M-7,-2 Q-1,-2 0,2 Q3,-2 8,-3 Q3,-1 0,4 Q-3,0 -7,-2" fill="#182144" transform="translate({x} {y}) scale({z})"/>')
def poly(pts,color,opacity=1):
 add('<polygon fill="'+color+'" opacity="'+str(opacity)+'" points="'+' '.join('%g,%g'%pt for pt in pts)+'"/>')
def ridge(y,c):
 def yy(x):
  j=min(11,x//40)
  return y[j]+(y[j+1]-y[j])*(x/40.-j)+1.3*math.sin(x*.2)+1.8*math.sin(x*.31)+r.uniform(-1.4,1.4)
 pts=[(x,yy(x)) for x in range(481)]
 poly(pts+[(480,191),(0,191)],c)
 return pts
ridges=[]
for y,c in [([122,140,105,141,150,133,157,166,149,136,149,117,84],'#906585'),([94,116,138,143,161,158,173,169,157,161,128,145,133],'#5b557d'),([122,133,152,164,172,181,178,177,175,159,150,112,127],'#304c70'),([109,145,157,161,174,182,186,188,181,177,166,156,133],'#143c57')]:
 ridges.append((ridge(y,c),c))
add('<rect x="0" y="190" width="480" height="130" fill="url(#w)"/>')
for pts,c in ridges:poly([(x,380-y+r.random()*3) for x,y in pts]+[(480,189),(0,189)],c,.35)
for i in range(300):
 y=r.uniform(190,307); x=r.uniform(0,480)
 if i<126:y=r.uniform(191,257);x=r.gauss(285,7+(y-190)*.37)
 add(f'<path d="M{x},{y} h{r.uniform(2,25)}" stroke="{"#ffde91" if i<126 else "#96b7c5"}" opacity="{r.uniform(.08,.6)}" stroke-width="{r.uniform(.3,1.1)}"/>')
def pine(x,y,h,color):
 for i in range(9):
  t=i/10; k=h*(.04+.17*t)
  poly([(x,y-h+t*h*.78),(x-k*r.uniform(.7,1.1),y-h+(t+.28)*h*.89),(x,y-h+(t+.24)*h*.8),(x+k,y-h+(t+.31)*h*.89)],color)
 poly([(x-h*.018,y),(x,y-h*.91),(x+h*.018,y)],color)
for j,side in enumerate([1,-1]):
 c=['#07263d','#0a2941'][j]
 ys=[]
 for k in range(145):
  x=k if side>0 else 480-k;y=(180 if j else 166)+k*.3+math.sin(k*.12)*2;ys.append((x,y));pine(x,y,r.uniform(5,22)*(1-k/150),c)
 poly(ys+[(ys[0][0],ys[-1][1])],c)
for i in range(2):
 c=['#0c2540','#06172c'][i]
 pts=[]
 for k in range(480):
  y=255+24*i+math.sin(.024*k)*6+43*math.sin(k/480*math.pi)
  pts.append((k,y))
  if k<104 or k>399:pine(k,y,r.uniform(9,48),c)
 poly(pts+[(480,320),(0,320)],c)
for x,y,h in [(25,290,184),(61,290,129),(82,295,95),(443,295,135),(469,297,167)]:pine(x,y,h,'#04182c')
add('</svg>')
data=cairosvg.svg2png(bytestring=''.join(svg).encode(),output_width=960,output_height=640)
im=Image.open(io.BytesIO(data)).convert('RGB').resize((480,320),Image.Resampling.LANCZOS)
(p/'lake.raw').write_bytes(b''.join(struct.pack('<H',(a>>3)<<11|(b>>2)<<5|c>>3) for a,b,c in im.getdata()))
