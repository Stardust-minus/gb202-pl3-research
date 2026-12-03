# Experiment index

Structured index of the work recorded in [`lab-log.md`](lab-log.md) (Chinese,
chronological). The lab log is the source of truth; this page maps rounds to
surfaces and results.

Status legend: **CLOSED(−)** negative; **CLOSED(+)** positive capability, not
a path; **UNTESTED**; **PARTIAL**.

## Rounds

| Round | Focus | Key result |
|---|---|---|
| Bench setup | VFIO guest, three driver/firmware stacks, unsigned modules | 580.173.02 / 595.99.02 / 615.78.08 all boot in the guest; 620.73.04 partially (FSP is ROM) |
| Second signature buffer | `BF16_SIGBUF` allocation/pointer experiments | Pointer, allocation size and segment position are all host-set; no extra boundary assumption; CLOSED(−) |
| Radix3 TOCTOU (2026-12-03/04) | Byte-flip race on the GSP-RM radix3 image | Auth window hit at ~136 ms; execution copy is earlier; host-reachable flips cannot change the executed image; CLOSED(−) |
| FMC container race (early) | COT/container timing, dirty states | Establish the FMC boot timeline, FSP error codes and recovery requirements |
| SR / resume (C01 line) | SRMeta, radix3 state, plaintext-image route | SR re-verifies hashes; SRMeta HMAC; radix3 PTE contents untested; WPR2 not host-writable; PARTIAL |
| WPR2 direct touch (L0) | Host reads/writes of WPR2 and boot region | `0xBAD0AC00` fill; arm/teardown model; no load window; CLOSED(−) |
| 补2 | Resume COT re-verification; build pitfalls | FMC re-verifies on resume; Kbuild truncation pitfall documented |
| 补3 | Strategy review | Ranked the remaining surfaces and their probabilities |
| 补4 | Error-state WPR2 | Armed after failure, wiped at teardown; no host load window; CLOSED(−) |
| 补5 | Resume COT unsigned fields | FMC semantic check, new code `0x89` |
| 补6 | Same-key cross-version FMC replay | FSP accepts the FMC; FMC/GSP-RM coupling fails (`0x841`/`0xaff` / panic); CLOSED(−) |
| 补7 | 595 native stack + WprMeta matrix | Every field tried is strictly checked; `bInstInSysMode` no effect; CLOSED(−) |
| 补8 | 615 native stack | New ucodes split; used for the 615 ABI work |
| 补9 | PCI PBI and PLM | PBI has a capability block but no service; PLM is PL0-write-immune; CLOSED(−) |
| 补10 | Stage summary | Closed/open lists and probability revision |
| 补11 | PMU/engine agent | No direct PL3; adds `bInstInSysMode`, `pmuReservedSize`, NVUCODES leads |
| 补12 | Status card | Bench assets, closed/open surfaces, next-step order |
| 补13 | SMBPBI, CC, ACR parameters | SMBPBI no response; CC negative; ACR fields mapped |
| 补14 | Guest-triggered FLR | No WPR2 residue readable; CLOSED(−) |
| 补15 | Prior-art sweep | SR HMAC; C42 false; BootROM path closed; probability revised down |
| 补16 | Remaining-surface deep rescan | New list: EMEM ch4, FMC header race, `frtsSysmemSize`, crash queue, 615 fields |
| 补17 | EMEM channel 4 (PMU/SOE) | PL0/PL2 side firewalls; no data path; CLOSED(−) |
| 补18 | 615 surface sweep | ICU/scrub/magic/size/DMEM log all negative; 620 cannot change the ROM FSP |
| 补19 | Forced sysmem FRTS | FSP copies the card's vBIOS/GFWI image into host-writable sysmem (~22 ms) |
| 补20 | FRTS timing and dirty state | ~22 ms write, GSP-RM ready ~0.8 s later; forced-sysmem path has side effects |
| 补21 | FRTS tamper / vBIOS line | Skip-clear causes host UAF/GPF; tamper evidence not clean; line closed |
| 补22 | Dirty-state correction | The GPU was not wedged; a stock boot recovers; no power cycle needed |
| 补23 | 580 WprMeta/ACR matrix | All bounds present; the older FMC is not looser; CLOSED(−) |
| 补24 | C20 clean-state scan | No post-hash/pre-consume window; final PL3 software surface closed |
| Conclusion | Final assessment | No reachable PL3 write path; C13 remains untested (needs sacrificial card) |
| Supplementary pass (2026-12-03) | NVIDIA gpu-admin-tools FSP surfaces; SR page table | FBDMA/OFA closed (`0x22` timeout, `0xbadf4100`); PRC reads work (knobs 0–43); SR pre-save swap accepted; post-save swap `0xa73` |
| SR/C3 probes (2026-12-03) | SR radix3 PTE; C3 `rm.elf` structure | pre-save PTE swap accepted; post-save swap rejected with `0xa73`; `e_phoff` mutation `0xaff` |
| C3 manifest / COT (2026-12-03) | `rm.elf` manifest offset/size; COT `frtsSysmemSize` | manifest mutations `0xaff` (auth-first); size `0x200000` with offset 0 accepted/ignored |
| Desc offset / bootloader size (2026-12-03) | `gspRmDescOffset` alignment; `sizeOfBootloader` boundary | `+0x4/+0x100/+0xf00/+0xf80` all boot; bootloader limit ≈179.5 MiB, `0x836` above |
| C13-lite read-only (2026-12-03) | PRC 16-bit knob space; InfoROM reads | 0–43 valid / 44–65535 `0x1e3`; BRD/OBD/OEM/IMG/RPR readable; no hidden rate knob |

## Surface status

| Surface | Status | Evidence / note |
|---|---|---|
| Host PL0 register writes | CLOSED(−) | FEAT/PLM/SS do not change; PLM write mask shows PL3 ownership |
| GSP-RM PL2 register writes | CLOSED(−) | Same hardware gate |
| PCI PBI postbox | CLOSED(−) | Capability present, no service |
| SMBPBI (host + NVDM 0x18) | CLOSED(−) | No host SMBus; FSP does not answer |
| CC / SPDM | CLOSED(−) | `0x590` reads 0; SPDM timeout |
| EMEM channel 4 | CLOSED(−) | PL0 `0xBADF5720`, PL2 `0xBADF5723` |
| WPR2 host access | CLOSED(−) | `0xBAD0AC00` fill; no load window |
| SR/resume | PARTIAL | COT re-verify; SRMeta HMAC; pre-save PTE swap accepted; post-save swap rejected with `0xa73` |
| FMC container / COT | CLOSED(−) | `0x33`/`0x377`/`0x1db`; C20 no window |
| WprMeta/ACR (580/595/615) | CLOSED(−) | Bounds on all tried fields; exact descSize 0x100 |
| Cross-version FMC | CLOSED(−) | FSP accepts, version coupling fails |
| FSP services | CLOSED(−) | CAPS sub 0x20 only; others silent/error |
| vBIOS/FRTS sysmem image | CLOSED(−) | Consumer at most GSP-RM; C42 false |
| PMU/engines/SEC2 | CLOSED(−) | Firewalled/empty; no Falcon |
| 615 FMC ABI | CLOSED(−) | magic/size/ICU/scrub/paging negative |
| 620 stack | CLOSED(−) | FSP/GSP ROM immutable |
| 580 WprMeta/ACR matrix | CLOSED(−) | No missing bounds |
| C20 container race | CLOSED(−) | Atomic verification/consumption |
| C13 FSP parser fuzz | UNTESTED (risk-gated) | Read-only PRC/INFOROM subset done (2026-12-03); write/malformed campaign still gated: P(success) 2–4%, P(card needs power cycle) 10–25% |
| C3 radix3 ELF/manifest structure | CLOSED(−) | `e_phoff`, manifest offset and manifest size all `0xaff`; auth-first |
| Crash queue PA | CLOSED(−) | FMC error `0x824`; crash queue 0x1000 B all zero; not a FEAT path |
| `gspRmDescOffset` page crossing | CLOSED(−) | Unaligned and page-crossing offsets all boot; no alignment check |
| COT `frtsSysmemSize` | PARTIAL | `size=0x200000` with `offset=0` accepted; valid-offset path untested |
| `sizeOfBootloader` boundary | MAPPED(−) | ≤179 MiB → `0xaff`; ≥179.5 MiB → `0x836`; boundary in (`0xB300000`, `0xB380000`) |
| SR radix3 PTE tampering | UNTESTED | Descriptor HMAC does not cover the page table; 4–7% |
| FBDMA (`0x22`) + OFA DMA | CLOSED(−) | `0x22` timeout; `0x8443c0`/`0x84412c` = `0xbadf4100` |
| PRC/MNOC knob surface | CLOSED (read) | Full 16-bit space: 0–43 valid, 44–65535 `0x1e3`; no rate knob; writes = persistent state |
| INFOROM `0x17` | READ-ONLY DONE | BRD/OBD/OEM/IMG/RPR read; IMG = InfoROM version + devinit-like; offset ignored; writes excluded |
| 620 flags / SEC2 side-load | UNTESTED | PL2; 1–3% |
| UEFI variables | UNTESTED | Host side; 2–4% |

See [`results.md`](results.md) for the detailed evidence and
[`open-items.md`](open-items.md) for the untested items.
