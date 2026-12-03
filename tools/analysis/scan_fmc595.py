#!/usr/bin/env python3
# Scan driver binaries for FMC containers (magic 03 04 48 00) and verify the
# 0xF8-byte signed envelope immediately in front: pkey[97] pad[7] sig[96] hash[48].
import sys, struct, hashlib, os


def find_hits(path):
    d = open(path, 'rb').read()
    magic = b'\x03\x04\x48\x00'
    hits = []
    i = d.find(magic)
    while i >= 0:
        if i + 0x48 <= len(d):
            body = struct.unpack_from('<I', d, i + 4)[0]
            total = 0x48 + body
            code = struct.unpack_from('<I', d, i + 0xC)[0]
            data = struct.unpack_from('<I', d, i + 0x14)[0]
            if body > 0 and total <= len(d) - i and code <= body and data <= body:
                hashok = False
                if i >= 0xF8:
                    env = d[i - 0xF8:i]
                    h = env[0xC8:0xF8]
                    hashok = hashlib.sha384(d[i:i + total]).digest() == h
                hits.append((i, total, code, data, hashok))
        i = d.find(magic, i + 4)
    return hits


def dump(path, off, outdir):
    d = open(path, 'rb').read()
    body = struct.unpack_from('<I', d, off + 4)[0]
    total = 0x48 + body
    env = d[off - 0xF8:off]
    os.makedirs(outdir, exist_ok=True)
    open(os.path.join(outdir, 'container.bin'), 'wb').write(d[off:off + total])
    open(os.path.join(outdir, 'hash.bin'), 'wb').write(env[0xC8:0xF8])
    open(os.path.join(outdir, 'sig.bin'), 'wb').write(env[0x68:0xC8])
    open(os.path.join(outdir, 'pkey.bin'), 'wb').write(env[0:97])
    open(os.path.join(outdir, 'pkey_pad104.bin'), 'wb').write(env[0:104])
    hh = hashlib.sha384(d[off:off + total]).hexdigest()
    print('dumped', outdir, 'sha384', hh)
    print('hashfile', env[0xC8:0xF8].hex())
    print('match', hh == env[0xC8:0xF8].hex())


if __name__ == '__main__':
    if len(sys.argv) < 3:
        print('usage: scan_fmc595.py scan <file>... | dump <file> <off> <outdir>')
        sys.exit(2)
    if sys.argv[1] == 'scan':
        for p in sys.argv[2:]:
            try:
                for (i, t, c, d, hk) in find_hits(p):
                    print('%s off=0x%x total=0x%x code=0x%x data=0x%x hashok=%s'
                          % (p, i, t, c, d, hk))
            except Exception as e:
                print('ERR', p, e)
    elif sys.argv[1] == 'dump':
        dump(sys.argv[2], int(sys.argv[3], 0), sys.argv[4])
