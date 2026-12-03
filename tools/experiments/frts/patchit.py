q="/root/src580/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c"
t=open(q).read()
if "BF16_RACE_ITERS" not in t:
    a="#ifndef BF16_RACE_US\n#define BF16_RACE_US 5\n#endif\n"
    assert t.count(a)==1
    t=t.replace(a,a+"#ifndef BF16_RACE_ITERS\n#define BF16_RACE_ITERS 80000\n#endif\n",1)
    l="for (i = 0; i < 80000; i++)"
    assert t.count(l)==1
    t=t.replace(l,"for (i = 0; i < BF16_RACE_ITERS; i++)",1)
open(q,"w").write(t); print("it ok")
