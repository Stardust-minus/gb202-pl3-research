#!/usr/bin/env python3
import sys
FW="/lib/firmware/nvidia/580.178.04/gsp_ga10x.bin"
ORIG=FW+".orig"
SECOFF=74993775; SECLEN=4096
d=bytearray(open(ORIG,"rb").read())
sec=d[SECOFF:SECOFF+SECLEN]
for spec in sys.argv[1:]:
    if spec.startswith("overlay:"):
        sec=bytearray(open(spec[8:],"rb").read())
    elif spec == "reloc":          # slots 0/1 -> 0x414 (0x380 bytes)
        sec[0x414:0x414+0x380]=sec[0x14:0x14+0x380]
    elif spec == "swap":           # halves
        a=bytes(sec[0x414:0x614]); b=bytes(sec[0x614:0x814])
        sec[0x414:0x614]=b; sec[0x614:0x814]=a
    else:
        o,s,v=spec.split(":"); o=int(o,16); s=int(s,16); v=int(v,16)
        sec[o:o+s]=v.to_bytes(s,"little")
d[SECOFF:SECOFF+SECLEN]=sec
open(FW,"wb").write(d)
