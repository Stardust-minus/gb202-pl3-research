import sys
src, dst, off = sys.argv[1], sys.argv[2], int(sys.argv[3], 0)
data = bytearray(open(src, "rb").read())
print(f"before: {data[off]:#04x}")
data[off] ^= 0xff
print(f"after:  {data[off]:#04x}")
open(dst, "wb").write(data)
