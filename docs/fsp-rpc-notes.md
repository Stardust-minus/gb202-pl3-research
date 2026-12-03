# Host -> FSP RPC on GB202 (RTX 5090) — working notes (2026-12-03)

Transport (from NVIDIA open module 580 source, GH100 HAL; GB202 uses GB100 HAL):
- FSP block BAR0 base 0x8F0000. EMEM channel RM = 0.
- EMEMC 0x8F2AC0: bits[7:2]=dword offset, [15:8]=block, bit24=AINCW, bit25=AINCR.
- EMEMD 0x8F2AC4: data.
- CMD queue (RM->FSP): HEAD 0x8F2C00, TAIL 0x8F2C04.
- MSG queue (FSP->RM): HEAD 0x8F2C80, TAIL 0x8F2C84.

Hard-won details (Linux /dev/mem mmap of resource0):
1. EMEMD write lands at (configured offset - 1 dword). Compensate: to write dword i,
   set EMEMC offset to i+1 (+AINCW) and write EMEMD. Read side is NOT shifted.
2. Request packet has NO MCTP header on this platform: dword0 = NVDM header
   (0x7e | vendor 0x10de << 8 | type << 24), then payload dwords.
   (FSP responses are NVDM 0x15 with the same header shape.)
3. FSP interrupt fires only when the HEAD register *changes*. Idle queue is 0/0, so a
   plain head=0 write is a no-op. Working sequence: fill EMEM, write HEAD=4,
   write TAIL=size-4, write HEAD=0.
4. Response arrives on MSGQ; read it, then set MSGQ HEAD=TAIL to ack.

Results (595.99.02, driver loaded, post-boot):
- FSP alive: NV_THERM_I2CS_SCRATCH (0xAD00BC) = 0xFF (boot complete).
- Answered: CAPS_QUERY 0x16 (sub 0x20) once, HULK 0x11 (status 0x4B2),
  PRC 0x13 empty (status 0xAA), UEFI_RM 0x1C empty (status 0x249).
- No answer / needs real payload: FW_UPDATE 0x12, SMBPBI 0x18, ROMREAD 0x1A, TNVL 0x1F.
- COT 0x14: replaying the driver's own 364-byte probe COT post-boot gets no response,
  after which FSP stops answering until reboot -> COT IS accepted and changes FSP state;
  likely only valid in the boot window / needs driver cooperation.
- Driver's own probe traffic (captured): CAPS req [1610de7e, 00000001];
  COT req (91 dwords); responses [1510de7e, 00000001, <type>, <code>, ...].

Recovery from a bad state: reboot (FSP resets at chip reset).

## 2026-12-03 findings
- COT struct full: size 0x35c; hash384[12]=48B @payload+36; publicKey 97B @+84; signature 97B @+181; gspBootArgs u64 @+278. Struct exactly 860B.
- COT hash384 == sha384(entire FMC image incl 0x48 header), verified. FMC header: 03 04 48 | u32 payload_size @+4 | payload; total=+0x48.
- FSP rejects (silent, kfspSendBootCommands generic) when: hash corrupted (E1) and when image byte+hash recomputed (E2) -> outer hash AND signature enforced.
- FSP failure path: NV_PBUS_SW_SCRATCH_GSP_FMC_ERROR = PBUS+0x14DC (scratch 0x37) formatted code; COT response NVDM type 0x17 with status (e.g. 0x9f=IFR_FILE_NOT_FOUND 0xA1=INVALID_DATA 0xA0=NOT_SUPPORTED; see kern_fsp_retval.h).
- Driver COT construction: kfspSetupGspImages (kern_fsp_gh100.c), fills pointer+hash+sig+pkey from bindata; version=pKernelFsp->cotPayloadVersion (2 on GB202), size=sizeof(struct)=0x35c.
- 570.86.16 GB202 FMC (198984B) and 595.99.02 (287304B) share the SAME 97B public key byte-for-byte, same container magic and COT v2/97B sizes -> cross-version signed image swap is cryptographically acceptable.
- Fields NOT covered by COT signature: version, size, all offsets/sizes (fmc, frts sysmem/vidmem, bootArgs). Mutation matrix: size 0/0x20/0x100/0x1000, version 0/1/3, frts ptrs, bootArgs. Patch module code immediates (movw $2 / movl $0x35c into payload) since fields are built at runtime.
- Patched module loading: strip 44-byte sig trailer? NO: trailer = [module_signature][sig][sig_len][magic]; cut must be at sig_start-struct = magic-28-sig_len-16. Our earlier cut (magic-16) left 734B stale sig, still tolerated by loader for unknown reason; use correct cut and verify.
- Secure Boot disabled, MODULE_SIG_FORCE off, but a *present but invalid* signature is hard-rejected (EKEYREJECTED). Unsigned (stripped) loads.
- Loading a corrupted .rela byte hits new kernel check memcmp(loc,&zero,size) in __write_relocate_add -> oops with IRQs off -> host soft-hangs (needs watchdog/power cycle). Always read-back-verify the generated .ko byte-exactly before insmod.

## Prior art found (2026-12-03, git)
- meng-luo/blackwell-lock-research: GB206 FSP attack-surface map. Confirms: no skip-verify; debug only picks key; GB202 FMC 287304B, ECDSA P-384 (sig 96, key 97) = exactly our COT; payload encrypted entropy 7.999; FMC not readable statically; Q1 public-key anchor structurally "cannot self-sign"; Q2 "cheat the genuine FMC" is the only realistic route; driver-side candidates C2 (frtsVidmem estimate no FB bound), C5 (sentinel -1/0 ambiguity), C6 (FRTS INSECURE regs no range check) match our matrix. FSP fuse error check exists (kern_fsp_gb100.c:161-183, SCRATCH_GROUP_3(3)).
- Consensus-Protocol/cmp170hx: the actual GA100 exploit class. Turing-lineage booter_load does an UNBOUNDED signature DMA: destination DMEM 0x800 fixed, length verbatim from host-controlled WprMeta.sizeOfSignature; 0xF800 fills DMEM to top, smashing canary global + saved RAs -> ROP over signed booter -> arbitrary BAR0 write -> PLM rewrite. Length self-consistency passes later check because copied==sizeOfSignature. Key #37 is AES test key for debug booter, absent on 50-series FMC.
- PORT HYPOTHESIS: Hopper+ ACR inside FMC consumes host-supplied GSP_FMC_BOOT_PARAMS (via our unsigned COT gspBootArgsSysmemOffset) -> WprMeta with sysmemAddrOfSignature/sizeOfSignature (gsp_fw_wpr_meta.h, kernel_gsp_gh100.c:461). If ACR inherited the unchecked copy, same overflow yields ROP in FMC/PL3. Test path: driverless cold-boot COT harness (already works: FSP scratch 0xff, EMEM reachable) -> forged bootArgs/WprMeta copied from a real capture -> inflate sizeOfSignature -> watch PBUS scratch 12/52/54, SEC2 group2 error regs, MSGQ 0x17 status.
- Needed: phys peek (tiny module ioremap_cache + /proc) to read real bootArgs/WprMeta (driver boot leaves them in sysmem at 0xffdff000 area) and to verify FMC staging; capture stock cold-boot success markers first.

## bf16-unlock-blackwell-research (shuttie) — closest prior art, 87 experiments, same 10de:2b85
Establishes (measured, both cards):
- FSP COT: FRTS size EXACT 0x100000 (0xd9), offset 128K-aligned from FB end, window >=1GB; COT hash auth (0x377), KEY ANCHORED (0x1db), container binding (0x33). Auth failures leave WPR2 armed -> reboot. Pre-auth refusals recover on reload.
- WprMeta parser full map: magic (0x827), revision==1 (0x828), sizeOfBootloader 4K-aligned+auth length (0x82e, 256MiB 0x836), manifestOffset==0 (0x841/0x885), signature ptr 4B-aligned+marker (0x885/0xa97), radix3 ptr pinned (0x83e), image bytes auth end-to-end (0xaff info 0xb). sizeOfSignature INERT (0x100000 boots, fixed 0x1000 parse) => no CMP-style unbounded sig copy.
- Signature section .fwsignature 0x1000: header marker 0x00020001-ish, FOUR 0x200 slots; slots 0/1 VERIFIED, 2/3 INERT; table 0x814 checked (info 2); record size +0x10 bounded [0x180,0x200] (0xaaa above, auth fail below); mode 0x87c valid {1,2}; mode 2 structurally accepted then fails auth info 0xb (valid mode-2 layout UNKNOWN); 0x880/0x884 auth-bound; +0x818 carries marker so pointer shift passes marker then fails table.
- Signature pointer is host-controlled address trust (only alignment+marker), but only tested inside stock 4KB buffer; a second host buffer never tried.
- Heap: nonWprHeapSize honored 1:1 (4GiB wedges), gspFwHeapSize moves WPR down; no sanity check vs RM needs. 16MiB gsp heap wedge (0x65 timeout).
- SR resume: SRMeta magic 0x8a3bb9e6c6c39d93 rev2, radix3 PT plaintext, state ciphertext per-boot/per-card; bad magic hangs with no log. Resume re-sends stored COT; re-verification UNTESTED.
- FSP framing static: host controls TX length via QUEUE_TAIL; RX length device-controlled & bounds-checked; response task/type/tag/seq/SEID UNCHECKED; no copy-before-verify on RX; fuse-error check log-only on GB202.
- FMC payload encrypted entropy 7.999; no key (16! x 5 modes negative); FMC hash covers ciphertext.
- Their open cards: C34 signature sweep (<=3 boots), C20 boot-input race, C13 FSP framing (needs sacrificial card), C01 SR surface, C02 unvaried boot fields (ACR/wprCarveout/boot-args size/flags/offets/moved pointers NOT mapped).
- Public PRC prior: NVIDIA/open-gpu-kernel-modules#1442 (FSP answered PRC 0x13 on retail 5090; knob writes survived cleanup; no longer on 615.78.08). VFIO reset-timing RFC 2026-11-14: BAR firewall + 0xad00bc readiness, 5s timeout.

## Issue #4 (shuttie, 2026-11-28): prod/debug FMC collapse — measured offline by us
- 595.84 source GB202: prod vs debug IMAGE differ 286078/287304 bytes; hash/sig/pkey all differ; pkeys differ (prod 048bf118..., debug 04d30bd5...).
- 615.71.09 source GB202: IMAGE and HASH now IDENTICAL; only SIG(96) and PKEY differ. => since 615 NVIDIA signs the SAME production image with BOTH prod and debug keys (re-sign, not re-encrypt). Debug pkey constant across 595/615; prod pkey constant (af870e5dde... = our COT key).
- Array/storage sizes remain 97 in 615.71.09 (issue #4's "104 B from 615" likely 615.78+ or a different field; unverified).
- Implication A (cheap test on prod card): does FSP key anchor accept a debug-key signature over the identical image? Tells whether anchor is single fused key or a family key-set.
- Implication B (strategy): prod image key is stable across versions while FMC *code/parsers* differ. If FSP accepts an older FMC container signed with the same prod key (570.86.16 GB202 FMC is 198984B, same pkey 048bf118...), we can DOWNGRADE THE PARSER to a 570-era FMC and re-run the boot-input matrix (595-era bounds 0x82e/0x841/0xaaa/0xa0f may be absent or different in 570). 570.86.16 supports GB202 and we already built its nvidia.ko on kernel 7.0.
- Check before: FSP container-version compatibility; old GSP-RM ABI vs 595 driver.
- Issue #5: repo notes PRC 0x13 is no longer sent by current tree; #1442 retail reply maybe old; OUR card's FSP answered PRC (0xAA) on 595.99.02.
- Issue #1: hypothesis FMC key may be session-derived (GPU-CC patent US12219057); no static key to find offline.

## 2026-12-03 Secure Boot 封锁
见 sb-attribute-block.md：MSI 固件在 SB 下 SetVariable 丢 RT、GetVariable 谎报 0x07、删除为假删除；系统内无法关 SB 或 MOK 登录，需 BIOS 关 SB 后继续。

## 2026-12-03 固件文件试验台
见 fwfile-harness-178.md：改用 Canonical 签名的 open 模块 + 改 gsp_ga10x.bin 签名段，已与模块法等价校准；mode1 下 slot2/3 不校验、slot0/1 全敏感、cc 段不配套 580.178.04。
