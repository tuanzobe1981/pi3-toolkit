.section .rodata
.balign 16
.global images
images:
.incbin "assets/default-wall.raw"
.balign 16
.global qtMask
qtMask:
.incbin "assets/qt-glow.raw"
.balign 16
.global lakeExample
lakeExample:
.incbin "assets/lake.raw"
.balign 16
.global natureAtlas
natureAtlas:
.incbin "assets/nature.raw"
.balign 16
.global fontdata
fontdata:
.incbin "assets/font.raw"
.section .note.GNU-stack,"",%progbits
