q="/root/src580/src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c"
t=open(q).read()
t=t.replace("#include <linux/kthread.h>\n#include <linux/delay.h>\n","")
a="#include \"rmconfig.h\"\n"
assert t.count(a)==1
decl="""
extern struct task_struct *kthread_create_on_node(int (*threadfn)(void *data),
                                                   void *data, int node,
                                                   const char namefmt[], ...);
extern int wake_up_process(struct task_struct *p);
extern void osDelayUs(NvU32 us);
static struct task_struct *bf16_krun(int (*fn)(void *), void *arg)
{
    struct task_struct *t = kthread_create_on_node(fn, arg, -1, "bf16race");
    if ((unsigned long)t > 0xfffff000UL) return t;
    wake_up_process(t);
    return t;
}
"""
t=t.replace(a, a+decl,1)
t=t.replace("udelay(BF16_RACE_US);","osDelayUs((NvU32)BF16_RACE_US);")
t=t.replace("bf16_race_thr = kthread_run(bf16_race_fn, &bf16_race_arg, \"bf16race\");",
            "bf16_race_thr = bf16_krun(bf16_race_fn, &bf16_race_arg);")
open(q,"w").write(t)
print("race2 patched")
