#!/usr/bin/env python3
# Read a kernel virtual address range via /proc/kcore (ELF core parser).
# usage: kcore_read.py <hex_va> <length> <outfile>
import sys, struct
va = int(sys.argv[1], 16)
n = int(sys.argv[2], 0)
out = sys.argv[3]
f = open('/proc/kcore', 'rb')
hdr = f.read(64)
if hdr[:4] != b'\x7fELF':
    print('not ELF'); sys.exit(1)
e_phoff = struct.unpack_from('<Q', hdr, 0x20)[0]
e_phentsize = struct.unpack_from('<H', hdr, 0x36)[0]
e_phnum = struct.unpack_from('<H', hdr, 0x38)[0]
for i in range(e_phnum):
    f.seek(e_phoff + i * e_phentsize)
    ph = f.read(e_phentsize)
    p_type = struct.unpack_from('<I', ph, 0)[0]
    p_off, p_vaddr, p_paddr, p_filesz, p_memsz = struct.unpack_from('<QQQQQ', ph, 8)
    if p_type == 1 and p_vaddr <= va and va + n <= p_vaddr + p_memsz:
        f.seek(p_off + (va - p_vaddr))
        data = f.read(n)
        open(out, 'wb').write(data)
        print('OK len=%d phoff=%x vaddr=%x filesz=%x memsz=%x' %
              (len(data), p_off, p_vaddr, p_filesz, p_memsz))
        sys.exit(0)
print('VA not found in kcore segments (phnum=%d)' % e_phnum)
sys.exit(1)
