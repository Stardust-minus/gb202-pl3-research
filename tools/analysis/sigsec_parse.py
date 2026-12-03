#!/usr/bin/env python3
"""Parse BF16 SIGD/S0..S3/TB lines from a dmesg into sigsec.bin and summarize."""
import re, sys, collections

DM = sys.argv[1]
buf = bytearray(0x1000)
seen = set()
pat = re.compile(r'BF16: (S[0-3]|TB) ([0-9a-f]{3}): ([0-9a-f ]+)')
for line in open(DM, errors='replace'):
    m = pat.search(line)
    if not m:
        continue
    off = int(m.group(2), 16)
    for i, w in enumerate(m.group(3).split()):
        try:
            v = int(w, 16)
        except ValueError:
            continue
        o = off + 4*i
        buf[o:o+4] = v.to_bytes(4, 'little')
        seen.add(o)
print('bytes covered:', len(seen)*4)
open('/root/research/gb202/sigsec_live.bin', 'wb').write(buf)
hdr = buf[:0x14]
print('header:', hdr.hex())
for name, base in (('S0',0x14),('S1',0x214),('S2',0x414),('S3',0x614)):
    rec = buf[base:base+0x180]
    nz = sum(1 for b in rec if b)
    print(name, 'nonzero', nz, 'first32', rec[:32].hex())
    # candidate 04-prefixed key positions
    for i in range(0, len(rec)-97, 1):
        if rec[i] == 4 and i < 260:
            print(' ', name, 'possible key at rec+0x%x' % i)
            break
print('table:', buf[0x814:0x8ac].hex())
