q="/root/src580/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c"
t=open(q).read()
a="""#if BF16_RACE
    if (!bf16_race_started) {"""
assert t.count(a)==1
t=t.replace(a,"""#if BF16_RACE
    NV_PRINTF(LEVEL_ERROR, "BF16: RACE launch started=%d\\n", bf16_race_started);
    if (!bf16_race_started) {""",1)
b="""        bf16_race_thr = bf16_krun(bf16_race_fn, &bf16_race_arg);"""
assert t.count(b)==1
t=t.replace(b,b+"""
        NV_PRINTF(LEVEL_ERROR, "BF16: RACE thr=%p\\n", bf16_race_thr);""",1)
open(q,"w").write(t)
print("race3")
