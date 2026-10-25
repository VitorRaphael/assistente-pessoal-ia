import sys
pc=15400  # 154.00 MHz em 10 kHz
ha,hb,hfp,hsw=1920,160,48,32
va,vb,vfp,vsw=1200,35,3,6
d=bytearray(128)
d[0:8]=bytes([0,255,255,255,255,255,255,0])
mid=((ord('J')-64)<<10)|((ord('R')-64)<<5)|(ord('V')-64)
d[8]=mid>>8; d[9]=mid&255
d[10]=1; d[11]=0
d[12:16]=(1).to_bytes(4,'little')
d[16]=1; d[17]=34          # semana 1, 2024
d[18]=1; d[19]=4           # EDID 1.4
d[20]=0xA5                 # digital, 8 bits, DisplayPort
d[21]=34; d[22]=21         # 34x21 cm
d[23]=120                  # gama 2.2
d[24]=0x0A                 # RGB, preferred timing no 1o descritor
# cromaticidade sRGB
d[25:35]=bytes([0xEE,0x91,0xA3,0x54,0x4C,0x99,0x26,0x0F,0x50,0x54])
# established/standard timings: nenhum
for i in range(38,54,2): d[i]=1; d[i+1]=1
o=54
d[o]=pc&255; d[o+1]=pc>>8
d[o+2]=ha&255; d[o+3]=hb&255; d[o+4]=((ha>>8)<<4)|(hb>>8)
d[o+5]=va&255; d[o+6]=vb&255; d[o+7]=((va>>8)<<4)|(vb>>8)
d[o+8]=hfp&255; d[o+9]=hsw&255; d[o+10]=((vfp&15)<<4)|(vsw&15)
d[o+11]=((hfp>>8)<<6)|((hsw>>8)<<4)|((vfp>>4)<<2)|(vsw>>4)
d[o+12]=34; d[o+13]=21; d[o+14]=0   # mm
d[o+17]=0x1A               # digital sync, H+ V-... (RB: H+ V-)
d[o+17]=0x1A
def text(tag,s):
    b=bytearray(18); b[3]=tag; s=(s+"\n").ljust(13)[:13]; b[5:18]=s.encode(); return b
d[72:90]=text(0xFC,"JarvisTablet")
rng=bytearray(18); rng[3]=0xFD; rng[5:10]=bytes([50,75,30,80,17]); rng[10]=0x0A; rng[11:18]=b'    \n '[:0]+bytes([0x20]*6+[0x20]); rng[11]=0x0A; rng[12:18]=bytes([0x20]*6)
d[90:108]=rng
d[108:126]=text(0xFE,"Virtual DP-1")
d[126]=0
d[127]=(-sum(d[:127]))&255
open(sys.argv[1],'wb').write(d)
