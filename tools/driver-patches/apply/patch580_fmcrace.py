#!/usr/bin/env python3
# Make the 580 BF16_RACE harness (anchor 7 = pGspFmcMemdesc, C20) runtime-configurable.
import sys
P = '/root/src580/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c'
s = open(P).read()
if 'BF16FmcRaceOn' in s:
    print('already patched'); sys.exit(0)

OLD = '#ifndef BF16_RACE\n#define BF16_RACE 0\n#endif'
NEW = '#ifndef BF16_RACE\n#define BF16_RACE 1\n#endif'
if s.count(OLD) != 1:
    print('race macro anchor', s.count(OLD)); sys.exit(1)
s = s.replace(OLD, NEW, 1)

OLD = 'static MEMORY_DESCRIPTOR *bf16_race_fmc;\n'
NEW = OLD + r'''
static NvU32 bf16_race_delay_us = BF16_RACE_DELAY_US;
static NvU32 bf16_race_revert_us = 0;
static NvU32 bf16_race_sweep_n = 1;
static NvU32 bf16_race_mask = 1;
static NvU32 bf16_race_run = 0;
static void bf16_race_flip_n(NvU8 *v, NvU32 o, NvU32 n, NvU32 m)
{
    NvU32 k_;
    for (k_ = 0; k_ < n; k_++) {
        v[o + k_] ^= (NvU8)m;
        __asm__ __volatile__("clflush %0" :: "m"(v[o + k_]));
    }
    __asm__ __volatile__("mfence" ::: "memory");
}
static void bf16_race_get_keys(OBJGPU *pGpu)
{
    NvU32 v = 0;
    extern NV_STATUS osReadRegistryDword(OBJGPU *, const char *, NvU32 *);
    bf16_race_run = 0;
    if (osReadRegistryDword(pGpu, "BF16FmcRaceOn", &v) == NV_OK) bf16_race_run = v;
    if (osReadRegistryDword(pGpu, "BF16FmcRaceUs", &v) == NV_OK) bf16_race_delay_us = v;
    if (osReadRegistryDword(pGpu, "BF16FmcRaceRevertUs", &v) == NV_OK) bf16_race_revert_us = v;
    if (osReadRegistryDword(pGpu, "BF16FmcRaceSweep", &v) == NV_OK) bf16_race_sweep_n = v;
    if (osReadRegistryDword(pGpu, "BF16FmcRaceMask", &v) == NV_OK) bf16_race_mask = v;
    if (osReadRegistryDword(pGpu, "BF16FmcRaceOff", &v) == NV_OK) bf16_race_off = v;
    NV_PRINTF(LEVEL_ERROR, "BF16: RACE keys run=%u us=%u off=0x%x n=%u mask=0x%x rev=%u\n",
              bf16_race_run, bf16_race_delay_us, bf16_race_off, bf16_race_sweep_n,
              bf16_race_mask, bf16_race_revert_us);
}
'''
if s.count(OLD) != 1:
    print('fmc globals anchor', s.count(OLD)); sys.exit(1)
s = s.replace(OLD, NEW, 1)

OLD = '    NV_PRINTF(LEVEL_ERROR, "BF16: RACE entered\\n");\n'
NEW = OLD + r'''    bf16_race_get_keys(a->pGpu);
    if (!bf16_race_run) { NV_PRINTF(LEVEL_ERROR, "BF16: RACE off\n"); return 0; }
'''
if s.count(OLD) != 1:
    print('entered anchor', s.count(OLD)); sys.exit(1)
s = s.replace(OLD, NEW, 1)

OLD = '        if (va != NULL) bf16_race_off = BF16_RACE_CDELTA;\n'
NEW = '        if (va != NULL) { /* runtime off set by keys */ }\n'
if s.count(OLD) != 1:
    print('anchor7 off anchor', s.count(OLD)); sys.exit(1)
s = s.replace(OLD, NEW, 1)

OLD = '        if (BF16_RACE_DELAY_US) osDelayUs((NvU32)BF16_RACE_DELAY_US);\n'
NEW = '        if (bf16_race_delay_us) osDelayUs((NvU32)bf16_race_delay_us);\n'
if s.count(OLD) != 1:
    print('delay anchor', s.count(OLD)); sys.exit(1)
s = s.replace(OLD, NEW, 1)

OLD = '#else\n        BF16_FLIP(va, bf16_race_off);\n'
NEW = '#else\n        bf16_race_flip_n(va, bf16_race_off, bf16_race_sweep_n, bf16_race_mask);\n'
if s.count(OLD) != 1:
    print('flip anchor', s.count(OLD)); sys.exit(1)
s = s.replace(OLD, NEW, 1)

OLD = '''        if (BF16_RACE_DELAY2_US > BF16_RACE_DELAY_US) {
            osDelayUs((NvU32)(BF16_RACE_DELAY2_US - BF16_RACE_DELAY_US));
            BF16_FLIP(va, bf16_race_off);
            NV_PRINTF(LEVEL_ERROR, "BF16: RACE double at %d us\\n", (int)BF16_RACE_DELAY2_US);
        }
'''
NEW = '''        if (bf16_race_revert_us > bf16_race_delay_us) {
            osDelayUs((NvU32)(bf16_race_revert_us - bf16_race_delay_us));
            bf16_race_flip_n(va, bf16_race_off, bf16_race_sweep_n, bf16_race_mask);
            NV_PRINTF(LEVEL_ERROR, "BF16: RACE double at %d us\\n", (int)bf16_race_revert_us);
        }
'''
if s.count(OLD) != 1:
    print('delay2 anchor', s.count(OLD)); sys.exit(1)
s = s.replace(OLD, NEW, 1)

OLD = '        NV_PRINTF(LEVEL_ERROR, "BF16: RACE once at %d us off=0x%x\\n", (int)BF16_RACE_DELAY_US, bf16_race_off);\n'
NEW = '        NV_PRINTF(LEVEL_ERROR, "BF16: RACE once at %d us off=0x%x\\n", (int)bf16_race_delay_us, bf16_race_off);\n'
if s.count(OLD) != 1:
    print('once print anchor', s.count(OLD)); sys.exit(1)
s = s.replace(OLD, NEW, 1)

open(P, 'w').write(s)
print('patched 580 fmc race')
