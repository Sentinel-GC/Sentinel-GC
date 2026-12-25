"""Part of Sentinel GC (see README.md). usage: options:  env: -"""


import struct, sys, collections
def load_elf(p):
    d=open(p,'rb').read()
    shoff,=struct.unpack('>I',d[0x20:0x24]); shnum,shstrndx=struct.unpack('>HH',d[0x30:0x34])
    secs=[struct.unpack('>10I',d[shoff+i*40:shoff+i*40+40]) for i in range(shnum)]
    strt=secs[shstrndx]; names=d[strt[4]:strt[4]+strt[5]]
    out=[]
    for s in secs:
        n=names[s[0]:names.index(b'\0',s[0])].decode()
        if s[1]==1 and (s[2]&4): out.append((n,s[3],d[s[4]:s[4]+s[5]]))
    return out
def load_dol(p):
    d=open(p,'rb').read(); h=struct.unpack('>18I18I18I',d[:0xD8])
    out=[]
    for i in range(7):
        off,addr,sz=h[i],h[18+i],h[36+i]
        if sz: out.append((f'text{i}',addr,d[off:off+sz]))
    return out
def scan(name,secs):
    st=collections.Counter(); calls=set(); prolog=0; words=0
    lo=min(a for _,a,_ in secs); hi=max(a+len(b) for _,a,b in secs)
    for n,base,b in secs:
        for i in range(0,len(b)-3,4):
            w,=struct.unpack('>I',b[i:i+4]); pc=base+i; op=w>>26; words+=1
            if op==18:
                li=w&0x03FFFFFC
                if li&0x02000000: li-=0x04000000
                tgt=li if w&2 else pc+li
                if w&1:
                    st['bl']+=1
                    if lo<=tgt<hi: calls.add(tgt)
            elif op==37 and ((w>>21)&31)==1 and ((w>>16)&31)==1 and (w&0x8000): prolog+=1
            elif op==19:
                xo=(w>>1)&0x3FF
                if xo==16 and w==0x4E800020: st['blr']+=1
                if xo==528: st['bctrl (indirect call)' if w&1 else 'bctr (jump table/tail)']+=1
            elif op==4:
                xo5=(w>>1)&31; xo10=(w>>1)&0x3FF
                if xo5 in (10,11,12,13,14,15,18,20,21,23,24,25,26,28,29,30,31) or xo10 in (0,32,40,64,72,136,264,528,560,592,624,6,7,38,39): st['paired-single ops']+=1
            elif op in (56,57,60,61): st['psq load/store']+=1
            elif op==31:
                xo=(w>>1)&0x3FF
                if xo==982: st['icbi (cache invalidate)']+=1
                if xo==467 and ((w>>11)&0x3FF) in (0x110,0x111,0x112,0x113): pass
                if xo==339 or xo==467:
                    spr=((w>>16)&31)|(((w>>11)&31)<<5)
                    if spr>=912 and spr<=1023: st['Gekko SPR access (HID/GQR/WPAR)']+=1
            elif op==46: st['lmw']+=1
            elif op==47: st['stmw']+=1
    print(f'## {name}\n code size: {words*4/1024:.0f} KB ({words} instrs)\n call targets (≈functions reached by bl): {len(calls)}\n stack-frame prologues: {prolog}')
    for k,v in sorted(st.items()): print(f' {k}: {v}')
import os as _o_; sys.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
import clierr as _ce_; _ce_.guard(__doc__)
if not sys.argv[1:] or any(x in ('-h', '--help') for x in sys.argv[1:]):
    print(__doc__); sys.exit(0)
for p in sys.argv[1:]:
    if not __import__('os').path.exists(p):
        sys.stderr.write(f'feasibility_scan.py: error: No such file or directory: {p}\n'); sys.exit(1)
    secs=load_dol(p) if p.endswith('.dol') else load_elf(p)
    scan(p.split('/')[-1],secs)
