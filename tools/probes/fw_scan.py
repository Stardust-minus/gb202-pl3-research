import sys, struct

path = sys.argv[1]
data = open(path, "rb").read()
print(f"file {path} size 0x{len(data):x}")

# .fwimage is the first section at file 0x40 (see readelf)
base = 0x40
hits = []
pos = base
while True:
    pos = data.find(b"\x7fELF", pos)
    if pos < 0:
        break
    hits.append(pos)
    pos += 4

print(f"ELF hits: {len(hits)}")
for off in hits:
    if off + 64 > len(data):
        continue
    e = data[off:off+64]
    (e_type, e_machine, e_version, e_entry, e_phoff, e_shoff, e_flags,
     e_ehsize, e_phentsize, e_phnum, e_shentsize, e_shnum, e_shstrndx) = struct.unpack_from("<HHIQQQIHHHHHH", e, 16)
    print(f"\nELF @ file 0x{off:x} (fwimage+0x{off-base:x})")
    print(f"  type={e_type} machine={e_machine} entry=0x{e_entry:x} phoff=0x{e_phoff:x} phnum={e_phnum} phentsize={e_phentsize} shoff=0x{e_shoff:x} shnum={e_shnum}")
    for i in range(min(e_phnum, 8)):
        po = off + e_phoff + i * e_phentsize
        if po + 56 > len(data):
            break
        (p_type, p_flags, p_offset, p_vaddr, p_paddr, p_filesz, p_memsz, p_align) = struct.unpack_from("<IIQQQQQQ", data, po)
        print(f"    ph[{i}] type={p_type} off=0x{p_offset:x} vaddr=0x{p_vaddr:x} filesz=0x{p_filesz:x} memsz=0x{p_memsz:x} align=0x{p_align:x}")
