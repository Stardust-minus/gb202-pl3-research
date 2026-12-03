#!/usr/bin/env python3
# Analyze the dumped 1MB FRTS sysmem buffer.
import sys, math, collections, struct
p = sys.argv[1] if len(sys.argv) > 1 else '/tmp/frts.bin'
d = open(p, 'rb').read()
print('size', len(d))
print('hdr dwords:', ' '.join('%08x' % struct.unpack_from('<I', d, i)[0] for i in range(0, min(64, len(d)), 4)))
magics = [
    (b'GFWI', 'GFWI'), (b'\x7fELF', 'ELF'), (b'\x03\x04\x48\x00', 'FMC'),
    (b'FSP', 'FSP'), (b'FMC', 'FMC'), (b'GFW', 'GFW'), (b'NVIDIA', 'NVIDIA'),
    (b'RISC-V', 'RISCV'), (b'FEAT', 'FEAT'), (b'PLM', 'PLM'), (b'SHA', 'SHA'),
    (b'AES', 'AES'), (b'NV', 'NV'),
]
for m, name in magics:
    idx = []; start = 0
    while True:
        i = d.find(m, start)
        if i < 0 or len(idx) >= 12:
            break
        idx.append(i); start = i + 1
    print('magic %-8s' % name, [hex(x) for x in idx])
const16 = bytes.fromhex('e81dc86198216d8b803e54719e870bdf')
print('const16 at', [hex(i) for i in [d.find(const16)] if i >= 0])
for pat, name in [(bytes.fromhex('048bf118'), 'prodkey48b'), (bytes.fromhex('97e8965f'), 'efivar97e8')]:
    print(name, [hex(i) for i in [d.find(pat)] if i >= 0])

for blk in range(len(d) // 4096):
    b = d[blk*4096:(blk+1)*4096]
    nz = sum(1 for x in b if x)
    if nz == 0:
        continue
    c = collections.Counter(b)
    ent = -sum((v/4096.0) * math.log(v/4096.0, 2) for v in c.values())
    print('blk%03d off=%05x nz=%4d ent=%.2f head=%s' % (blk, blk*0x1000, nz, ent, b[:16].hex()))

# printable strings >=8
strings = []
cur = []
for i, x in enumerate(d):
    if 32 <= x < 127:
        cur.append(chr(x))
    else:
        if len(cur) >= 8:
            strings.append((i-len(cur), ''.join(cur)))
        cur = []
if len(cur) >= 8:
    strings.append((len(d)-len(cur), ''.join(cur)))
print('strings>=8:', len(strings))
for off, s in strings[:120]:
    print('STR %05x %s' % (off, s))
