"""Read only the app's LCD counters from stdin. Discard all other journal entries."""
import re,sys
from collections import defaultdict
rx=re.compile(r'^lcd view=([a-z]+) limit_mhz=(\d+) elapsed_ms=(\d+) updates=(\d+) full=(\d+) bytes=(\d+) windows=(\d+) writes=(\d+) send_us=(\d+)$')
a=defaultdict(lambda:[0]*7)
for l in sys.stdin:
    m=rx.match(l.strip())
    if not m:continue
    page,hz=m.group(1,2)
    for i,x in enumerate(m.groups()[2:]):a[(page,hz)][i]+=int(x)
print('view,mhz,seconds,updates,updates_per_s,full_frames,bytes,windows,writes,mean_send_ms')
for (page,hz),(ms,count,full,size,areas,writes,us) in sorted(a.items()):
    if not ms or not count:continue
    print(f'{page},{hz},{ms/1000:.3f},{count},{count*1000/ms:.2f},{full},{size},{areas},{writes},{us/count/1000:.3f}')
