#!/bin/bash
# runboot.sh <label>  — must run right after a fresh boot
L=$1; mkdir -p /root/nv/runs/$L
systemctl stop gdm3 2>/dev/null
dmesg -C
insmod /root/nv/src580/kernel-open/nvidia.ko; echo "insmod rc=$?"
for i in $(seq 1 40); do dmesg | grep -q "BF16: COT" && break; sleep 0.5; done
sleep 2
dmesg > /root/nv/runs/$L/dmesg.txt
python3 -I - > /root/nv/runs/$L/regs.txt 2>&1 <<PY
import mmap,os,struct
f=os.open("/sys/bus/pci/devices/0000:01:00.0/resource0",os.O_RDONLY|os.O_SYNC)
m=mmap.mmap(f,0x4000000,mmap.MAP_SHARED,mmap.PROT_READ)
def r(o):
    m.seek(o); return struct.unpack("<I",m.read(4))[0]
print("fmcerr=%08x scratch=%02x gspctl=%08x pbus54=%08x" % (r(0x14dc), r(0xad00bc)&0xff, r(0x110100), r(0x15d8)))
PY
grep -E "BF16|WPR2|Fatal GSP|kfspSend|rm_init" /root/nv/runs/$L/dmesg.txt | tail -12
cat /root/nv/runs/$L/regs.txt
nvidia-smi --query-gpu=name --format=csv,noheader 2>&1 | head -1
