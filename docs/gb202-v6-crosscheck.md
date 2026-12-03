# GB202 V6 descriptor / manifest cross-check (2026-12-03)

Method: 5090 (10de:2b85) in QEMU/OVMF vfio passthrough, research loader reads NV_PROM
0x300000 1 MiB, writes \\prom.bin. Dump sha256 2b9693ec...a965b5e.

Address space: adjust = legacy image 0x38000 + EFI segment 0x18000 = 0x50000
(identical construction to the GB205 note). Ucode table at 0x9CEC0: 6-byte entries
[app, target, ptr]. Apps present: 0x07/0x06, 0x19/0x01, 0x15/0x01, 0x23/0x0e,
0x18/0x01 (ptr 0xBE104, outside window), 0x24/0x0f (ptr 0xCB304, outside window).

All four in-window descriptors carry V6 (ver 6, size 0x50) and the +28 constant
0x01012801. 0x23 tag "BHUB". All have vDesc bit2.

Cross-check vs GB205 (docs/evidence/gb205-2f18/v6-descriptor-re.md):
- app 0x19 manifest: same 11 entry ids (0x89 0x12 0x14 0x02 0x03 0x81 0x82 0x70
  0x71 0x72 0xd2) and identical C/D extents except id 0x89 (0xad74 -> 0xa544).
- app 0x15: same ids (0x8a, 0xd2), same C/D; A shifted.
- app 0x23: GB205 was Class B (no manifest, +18=0); GB202 +18=0x30000 (+1C=0x14,
  +20=0x1000) and DOES carry a 2-entry manifest (ids 0x1e, 0x80, Class A header
  0x00350001/0x000409f4). Revision-dependent class change.
- Encrypted bodies remain beyond the manifest in all apps; no plaintext PL3 vehicle.

SEC2 (driver-bound state, host reads): CPUCTL 0x840100=0x10, HWCFG2 0x8400f4=
0x818787f7, PLM 0x8403c4=0xb0f; DMEMC/DMACTL/CPUCTL-write and DMEMD all
0xbadf5040 (PRIV_VIOLATION) or silently dropped. Boot state (no driver): whole
0x840000-0x840400 window 0xbadf. Host cannot drive SEC2 on GB202.
