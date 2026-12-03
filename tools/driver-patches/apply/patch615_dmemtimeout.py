#!/usr/bin/env python3
# Increase the 615 DMEM-log response timeout from 5 ms to 1 s.
import sys
P = "/root/src615/src/nvidia/src/kernel/gpu/fsp/arch/blackwell/kern_fsp_gb100.c"
s = open(P).read()
old = "#define DMEM_RESPONSE_TIMEOUT_US  (5000)"
new = "#define DMEM_RESPONSE_TIMEOUT_US  (1000000)"
if new in s:
    print("already patched")
    sys.exit(0)
if old not in s:
    print("anchor not found")
    sys.exit(1)
s = s.replace(old, new, 1)
# touch the file for the build
open(P, "w").write(s)
print("patched timeout to 1s")
