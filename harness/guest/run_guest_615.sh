#!/bin/sh
# Guest-side 615 FMC boot-param case runner. Run as root.
CASE=$1; VAL=$2; TAG=$3
printf 'BF16FmcCase=%s;BF16FmcVal=%s\n' "$CASE" "$VAL" > /root/reg.txt
sh /root/exp615.sh "$TAG"
echo "===RESULT"
grep -E 'BF16|Fatal GSP-FMC|RmInitAdapter|OPEN|failed|error|NVRM' \
    /root/dmesg_$TAG.log /root/gpuopen_$TAG.log /root/insmod_$TAG.log 2>/dev/null | tail -40
echo "===BAR0"
timeout 5 /root/bar0read 0xAD00BC 0x1FA824 0x1FA828 0x1FA82C 0x1FA7CC 2>&1
echo "===TAIL"
tail -3 /root/dmesg_$TAG.log 2>/dev/null
