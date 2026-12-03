#!/bin/bash
# setvar.sh COT:var:val WPR:var:val SIG:var:off:width:xor:value  (empty component = skip)
cd /root/nv/src580 || exit 1
F=src/nvidia/src/kernel/gpu/fsp/arch/hopper/kern_fsp_gh100.c
G=src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c
K=src/nvidia/src/kernel/gpu/gsp/kernel_gsp.c
setd() { local f=$1 n=$2 v=$3; sed -i -E "s/^#define $n .*/#define $n $v/" "$f" || exit 1; }
# reset all
setd $F BF16_COT_VARY 0; setd $F BF16_COT_VALUE 0ULL
setd $G BF16_WPR_VARY 0; setd $G BF16_WPR_VALUE 0ULL
setd $K BF16_SIG_TAMPER 0; setd $K BF16_SIG_MODE 0; setd $K BF16_SIG_OFF 0x0; setd $K BF16_SIG_XOR 0x01; setd $K BF16_SIG_VALUE 0ULL; setd $K BF16_SIG_WIDTH 1
for spec in "$@"; do
  IFS=: read -r kind a b c d e <<<"$spec"
  case $kind in
    COT) setd $F BF16_COT_VARY "$a"; setd $F BF16_COT_VALUE "$b";;
    WPR) setd $G BF16_WPR_VARY "$a"; setd $G BF16_WPR_VALUE "$b";;
    SMODE) setd $K BF16_SIG_MODE "$a";;
    SIG) setd $K BF16_SIG_TAMPER "$a"; setd $K BF16_SIG_OFF "$b"; setd $K BF16_SIG_WIDTH "$c"; setd $K BF16_SIG_XOR "$d"; setd $K BF16_SIG_VALUE "$e";;
  esac
done
grep -E "^#define BF16_(COT|WPR|SIG)" $F $G $K
make modules -j32 >/root/nv/last_build.log 2>&1 && echo BUILD_OK || { echo BUILD_FAIL; tail -5 /root/nv/last_build.log; exit 1; }
