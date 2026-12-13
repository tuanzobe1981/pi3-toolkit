"""Offline asset compiler. The app has no dependency on Pillow or on files at run time."""
from PIL import ImageFont
from pathlib import Path
a=Path(__file__).resolve().parents[1]/'assets'
assert (a/"default-wall.raw").stat().st_size == 480 * 320 * 2
chars=sorted(set([*range(32,127),*range(192,256),*range(0x1ea0,0x1efa),*map(ord,'°·–…ĐđƠơƯưĂăĨĩŨũŸỳÝý‘’“”→—•×')]))
table=['#pragma once','struct Glyph {unsigned int off; unsigned char w,h,adv; signed char left,top;};', 'static constexpr unsigned codes[]={'+','.join(map(str,chars))+'};','static constexpr Glyph glyphs[]['+str(len(chars))+']={']
alpha=bytearray()
for px,bold in [(11,False),(12,True),(13,False),(14,True),(16,False),(16,True),(19,True),(22,True),(27,True),(32,True),(42,True)]:
    ft=ImageFont.truetype(str(a/('Inter_700Bold.ttf' if bold else 'Inter_400Regular.ttf')),px)
    table.append('{')
    for c in chars:
        mask, (x,y) = ft.getmask2(chr(c),mode="L",anchor='ls')
        w,h=mask.size
        table.append('{%d,%d,%d,%d,%d,%d},'%(len(alpha),w,h,round(ft.getlength(chr(c))),x,y))
        alpha+=bytes(mask)
    table.append('},')
table.append('};')
(a/'font.h').write_text('\n'.join(table)+'\n')
(a/'font.raw').write_bytes(alpha)
