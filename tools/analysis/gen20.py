K = "/root/src580/src/nvidia/src/kernel/gpu/gsp/kernel_gsp.c"
k = open(K).read()
anchor = "#else\n    {\n        static const NvU8 pp[40]"
i = k.find(anchor); assert i > 0
br = '''#elif BF16_SR_MODE == 20
    {
        NvU64 binOff = dataOff + (m->frtsOffset - m->sizeOfBootloader) - stateBase;
        NvU64 elf = m->frtsOffset - m->sizeOfBootloader - m->sizeOfRadix3Elf;
        NvU64 eoff = dataOff + elf + (0x1A98902ULL - 0x01000000ULL) - stateBase;
        NV_PRINTF(LEVEL_ERROR, "BF16SR: BIN16 off=0x%%llx eoff=0x%%llx\\n", (unsigned long long)binOff, (unsigned long long)eoff);
        if (binOff + 16 < size)
            NV_PRINTF(LEVEL_ERROR, "BF16SR: BIN16 %%02x%%02x%%02x%%02x%%02x%%02x%%02x%%02x %%02x%%02x%%02x%%02x%%02x%%02x%%02x%%02x\\n",
                va[binOff],va[binOff+1],va[binOff+2],va[binOff+3],va[binOff+4],va[binOff+5],va[binOff+6],va[binOff+7],
                va[binOff+8],va[binOff+9],va[binOff+10],va[binOff+11],va[binOff+12],va[binOff+13],va[binOff+14],va[binOff+15]);
        if (eoff + 8 < size)
            NV_PRINTF(LEVEL_ERROR, "BF16SR: ENT8 %%02x%%02x%%02x%%02x%%02x%%02x%%02x%%02x\\n",
                va[eoff],va[eoff+1],va[eoff+2],va[eoff+3],va[eoff+4],va[eoff+5],va[eoff+6],va[eoff+7]);
    }
''' % ()
k = k[:i] + br + k[i:]
open(K, "w").write(k)
print("GEN20_OK")
