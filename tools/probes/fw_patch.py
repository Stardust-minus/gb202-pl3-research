import sys
src, dst, off, hexdata = sys.argv[1], sys.argv[2], int(sys.argv[3], 0), sys.argv[4]
blob = bytes.fromhex(hexdata)
data = bytearray(open(src, "rb").read())
print("before:", data[off:off+len(blob)].hex())
data[off:off+len(blob)] = blob
print("after: ", data[off:off+len(blob)].hex())
open(dst, "wb").write(data)
