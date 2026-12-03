#!/usr/bin/env python3
# Add a polling thread that watches when the FSP fills the FRTS sysmem buffer
# with the GFWI/vBIOS image, and logs later changes to the vBIOS version byte.
import sys
P = "/root/src595/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c"
s = open(P).read()
if "BF16: FRTS probe start" in s:
    print("already patched")
    sys.exit(0)

HELPER_ANCHOR = '#include "gpu/nvlink/kernel_nvlink.h"\n'
if s.count(HELPER_ANCHOR) != 1:
    print("helper anchor", s.count(HELPER_ANCHOR))
    sys.exit(1)
HELPER = HELPER_ANCHOR + '''
extern struct task_struct *kthread_create_on_node(int (*threadfn)(void *data),
                                                  void *data, int node,
                                                  const char namefmt[], ...);
extern int wake_up_process(struct task_struct *p);
static struct task_struct *bf16_pkrun(int (*fn)(void *), void *arg)
{
    struct task_struct *t = kthread_create_on_node(fn, arg, -1, "bf16probe");
    if ((unsigned long)t > 0xfffffffffffff000UL) return t;
    wake_up_process(t);
    return t;
}
struct bf16_frts_arg { OBJGPU *pGpu; KernelFsp *pFsp; };
static struct bf16_frts_arg bf16_frts_arg;
static struct task_struct *bf16_frts_thr;
static int bf16_frts_started;
static int bf16_frts_fn(void *data)
{
    struct bf16_frts_arg *a = (struct bf16_frts_arg *)data;
    NvU8 *va = NULL;
    int i;
    NV_PRINTF(LEVEL_ERROR, "BF16: FRTS probe start\\n");
    for (i = 0; i < 100000; i++)
    {
        if (a->pFsp != NULL && a->pFsp->pSysmemFrtsMemdesc != NULL)
        {
            va = (NvU8 *)memdescGetKernelMapping(a->pFsp->pSysmemFrtsMemdesc);
            if (va != NULL && va[0] == 'G' && va[1] == 'F' && va[2] == 'W' && va[3] == 'I')
            {
                NV_PRINTF(LEVEL_ERROR, "BF16: FRTS GFWI seen i=%d ms=%d ver=%02x\\n",
                          i, i / 10, va[0x3431]);
                break;
            }
        }
        osDelayUs(100);
    }
    if (i == 100000)
    {
        NV_PRINTF(LEVEL_ERROR, "BF16: FRTS probe timeout va=%llx\\n",
                  (unsigned long long)(NvUPtr)va);
    }
    else
    {
        int j;
        NvU8 first = va[0x3431];
        for (j = 0; j < 30000; j++)
        {
            if (va[0x3431] != first)
            {
                NV_PRINTF(LEVEL_ERROR, "BF16: FRTS verbyte %02x->%02x at %d ms\\n",
                          first, va[0x3431], j / 10);
                first = va[0x3431];
            }
            osDelayUs(100);
        }
    }
    NV_PRINTF(LEVEL_ERROR, "BF16: FRTS probe done\\n");
    return 0;
}
'''
s = s.replace(HELPER_ANCHOR, HELPER, 1)

LAUNCH_ANCHOR = "        pGspFmcBootParams->bootGspRmParams.wprCarveoutOffset, pGspFmcBootParams->bootGspRmParams.wprCarveoutSize);\n"
if s.count(LAUNCH_ANCHOR) != 1:
    print("launch anchor", s.count(LAUNCH_ANCHOR))
    sys.exit(1)
LAUNCH = LAUNCH_ANCHOR + '''    {
        NvU32 bf16Probe = 0;
        if (osReadRegistryDword(pGpu, "BF16FrtsProbe", &bf16Probe) == NV_OK &&
            bf16Probe == 1 && !bf16_frts_started)
        {
            bf16_frts_started = 1;
            bf16_frts_arg.pGpu = pGpu;
            bf16_frts_arg.pFsp = pKernelFsp;
            bf16_frts_thr = bf16_pkrun(bf16_frts_fn, &bf16_frts_arg);
            NV_PRINTF(LEVEL_ERROR, "BF16: FRTS probe launched thr=%llx\\n",
                      (unsigned long long)(NvUPtr)bf16_frts_thr);
        }
    }
'''
s = s.replace(LAUNCH_ANCHOR, LAUNCH, 1)
open(P, "w").write(s)
print("patched FRTS probe thread")
