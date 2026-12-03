#!/bin/bash
# Clean boot, then run 615 with BF16Dump=1 to dump CMS2/DMEM log on a healthy boot.
/root/vm/cleanboot.sh || exit 1
ssh -o BatchMode=yes -o StrictHostKeyChecking=no -o ConnectTimeout=8 \
    -i <vm-key> -p <vm-port> ubuntu@127.0.0.1 \
    "printf 'BF16FmcCase=0;BF16FmcVal=0;BF16Dump=1\n' | sudo tee /root/reg.txt; sudo sh /root/exp615.sh b615hdump; sudo grep -E 'healthy-state|CMS2 Log|DMEM Log|timed out|OPEN|FSP microcode' /root/dmesg_b615hdump.log /root/gpuopen_b615hdump.log | tail -60"
