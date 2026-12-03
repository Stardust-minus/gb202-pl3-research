#!/usr/bin/env python3
# research: try the loader's SEC2 falcon reset sequence from Linux, driver state
import mmap, os, struct, sys, time
bdf = sys.argv[1] if len(sys.argv) > 1 else "0000:01:00.0"
path = f"/sys/bus/pci/devices/{bdf}/resource0"
f = os.open(path, os.O_RDWR | os.O_SYNC)
mm = mmap.mmap(f, 0x4000000, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE)
def r(o):
    mm.seek(o); return struct.unpack("<I", mm.read(4))[0]
def w(o, v):
    mm.seek(o); mm.write(struct.pack("<I", v & 0xffffffff))
def poll(o, mask, want, us):
    t0 = time.time()
    while (time.time() - t0) * 1e6 < us:
        v = r(o)
        if (v & mask) == want: return v, True
    return r(o), False
print("pre  CPUCTL=%08x DMACTL=%08x" % (r(0x8400f4), r(0x84010c)))
v, ok = poll(0x8400f4, 1 << 31, 1 << 31, 1000)
print("pre-halt wait ok=%s CPUCTL=%08x" % (ok, v))
eng = r(0x8403c0)
print("engine 0x8403c0=%08x" % eng)
w(0x8403c0, eng | 1)
for _ in range(10): r(0x8403c0)
w(0x8403c0, eng & ~1 & 0xffffffff)
for _ in range(10): r(0x8403c0)
print("after toggle 0x8403c0=%08x CPUCTL=%08x DMACTL=%08x" % (r(0x8403c0), r(0x8400f4), r(0x84010c)))
v, ok = poll(0x8400f4, 1 << 12, 0, 1000000)
print("scrub wait ok=%s CPUCTL=%08x DMACTL=%08x" % (ok, v, r(0x84010c)))
v, ok = poll(0x84010c, 0x6, 0, 1000)
print("dmactl scrub ok=%s DMACTL=%08x" % (ok, v))
print("hwcfg CPUCTL=%08x BCR 0x840668=%08x chip=%08x" % (r(0x8400f4), r(0x840668), r(0)))
