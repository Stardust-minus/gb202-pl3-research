#!/usr/bin/env python3
import mmap, os, struct, sys
bdf=sys.argv[1] if len(sys.argv)>1 else "0000:01:00.0"
path=f"/sys/bus/pci/devices/{bdf}/resource0"
f=os.open(path, os.O_RDONLY|os.O_SYNC)
mm=mmap.mmap(f, 0x4000000, mmap.MAP_SHARED, mmap.PROT_READ)
def r(o):
    mm.seek(o); return struct.unpack("<I", mm.read(4))[0]
groups={
 "SEC2 regs 0x840000": range(0x840000,0x840100,4),
 "SEC2 AINCR 0x8401c0": [0x8401c0,0x8401c4,0x8401c8,0x8401cc],
 "SEC2 IMEM 0x841000": range(0x841000,0x841040,4),
 "SEC2 IMEM 0x84f000": range(0x84f000,0x84f040,4),
 "SEC2 DMEM 0x842000": range(0x842000,0x842040,4),
 "GSP 0x110000": [0x110000,0x1100f4,0x110100,0x110104,0x11010c],
}
for name,offs in groups.items():
    print("==",name)
    vals=[]
    for o in offs:
        try: v=r(o); vals.append(f"{o:06x}={v:08x}")
        except Exception as e: vals.append(f"{o:06x}=ERR")
    print(" ".join(vals))
