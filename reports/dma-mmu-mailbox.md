# GB202 PL3 研究：DMA / MMU / mailbox / 寄存器面新候选（只读分析）

日期：2026-12-03。范围：RTX 5090 (GB202, 10de:2b85)，VFIO guest 台架（580.173.02 源码 + 运行时 harness；
595.99.02 源码/固件作差分）。目标：PL3 执行（FMC/ACR/booter）或直接写 FEAT_OVR_PLM(0x823804) / SS0/SS1。

源码根：
- 台架版本（行号默认引用此树）：`/root/research/gb202/src580p`（580.173.02）
- 对照版本：`/root/research/gb202/src595`（595.99.02）、`/root/research/gb202/agents/feature-delta/src615`
- 固件：`/root/research/gb202/driver595/extract/firmware/gsp_ga10x.bin`（595.99.02）
- 既有笔记：`/root/research/gb202/vm-lab.md`、`/root/research/gb202/fsp-rpc-notes.md`、
  `/root/research/gb202/prior-art-audit-shuttie.md`

**结论先行（诚实版）**：本轮没有找到任何“直接写 PLM”的新路径；所有硬件 PLM 门（WPR2 ADDR 写、
GSP reset 写）按寄存器定义都是 PL3-only。真正可推进的主线只有一个：
**先拿到 WPR2 / FMC 明文（或 FRTS/PMU 布局漏洞），把已证实的“SR 宿主可控写入 + PL3 解析”通道升级成
PL3 代码执行**。下面 12 条按“最终转化为 PL3 执行或 PLM 写”的概率排序，绝大多数是低概率但便宜的实验。

---

## 0. 排序总表（概率为主观估计，按 P(→PL3/PLM) 降序）

| # | 候选 | P(机制成立) | P(→PL3/直接 PLM) | 成本 | 风险 |
|---|------|------------|------------------|------|------|
| C4 | 强制走非 FSP 的 BootROM/FMC 引导（BCR DMAADDR/offset/target 全宿主控；SR 挂起窗口复入） | 30% | **3–6%** | 中（驱动补丁+多次 boot） | 中 |
| C2 | 裸 PCIe FLR 后 WPR2 明文残留读（无驱动 teardown 擦除） | 10–15% | **3–5%** | 低（每次 1 VM 重启） | 中 |
| C1 | 写 PLM 0x1FA7CC 解锁 WPR2_ADDR 写 → PRAMIN 读 WPR2 | 5% | **2–4%** | 极低 | 低 |
| C5 | COT frtsVidmemOffset 布局杠杆：WPR2/FRTS/PMU 位置不一致 → FRTS 可读 / RM 覆盖 PMU | 15% | **2–4%** | 低 | 低-中 |
| C3 | 运行期重发 COT / NVDM reset 0x4 → FMC 重启 repeater + teardown 窗口 | 25% | **2–3%**（期权价值大） | 低 | 中（可能楔 PCIe） |
| C8 | COT 窗口内写 SEC2/FWSEC DMEM（此前只读过，读即破坏 RPC） | 10% | **2–3%** | 低 | 中-高 |
| C6 | GSP_FMC_BOOT_PARAMS 未测字段（target/carveout/bootArgsOffset/regkeys/flush） | 10% | **1–3%** | 低 | 低-中 |
| C7 | WprMeta crash-report queue 指向宿主页/FB/WPR2 → PL3 崩溃态泄漏或 PL3 写 | 15% | **1–2%** | 低 | 低 |
| C10 | PRC(0x13) knob 写（持久 FSP 配置，可能含安全 knob） | 30% | **1–3%** | 低 | **高（可能持久变砖）** |
| C9 | MNOC mailbox port 2 直连/伪造 GSP↔FSP 通道（含 0x4 reset、0x21 GSP_COMM） | 25% | **1–2%** | 低 | 低-中 |
| C12 | WprMeta 小/零 descSize、flags、heapVfPartitionCount、bootCount | 10% | **1%** | 极低 | 低 |
| C11 | CMS2 OOBHUB 间接读窗口越界（0x8AA374/78，驱动只用 0x50–0x7F） | 10% | **<1%**（泄漏面） | 极低 | 低 |

先做零风险观测（见 §4 的 R0–R4），它们会直接裁决 C1/C2/C5/C7 的价值。

---

## 1. 威胁模型与边界（先说清楚，避免自欺）

1. 我们就是 PL0（宿主内核/驱动）。secure partition 对宿主的一切信任都体现在它**读写的宿主物理地址**
   和**解析的宿主内存内容**上。所以 (f) 类问题不是“宿主能不能传地址”，而是“PL3 拿到这个地址后
   做了什么校验、会不会把它当成安全决策输入”。
2. 本台架是 VFIO guest。**所有 GPU 的 sysmem DMA 都过宿主 IOMMU（VT-d）**，只能落到 guest RAM。
   因此“把 FSP/FMC 的 sysmem DMA 指向任意宿主物理内存”在本台架不成立（裸机会不同）；但 FB 目标
   不受 VT-d 约束。这一点把很多 media-type 混淆实验的价值限制在 guest RAM 内。
3. WPR2 的宿主读硬防火墙已复测确认（PRAMIN/BAR1/GSP-DMA 全部 0xbad0ac00）。任何“读 WPR2”的候选
   必须解释**为什么这次能绕过防火墙**，否则就是重复已关闭面。
4. FSP 的 COT 鉴权（容器 SHA-384 + P-384 签名 + 熔丝锚定 key）已被反复证实是硬的；可动的只有
   **不在 hash 里的字段**（version/size/各 offset/size）和**时序窗口**。
5. SR 状态是位置相关密文 + 整态 MAC 类校验（改动即 0xa8，internal[] 清零即 0xa6）。没有明文就无法
   伪造；所以“拿 FMC/GSP-RM 明文”仍是最有价值的中转目标。
6. 任何涉及 SEC2/GSP/FSP 窗口写入的实验都可能把卡在 PCIe 层楔死（此前已发生，只能宿主重启）。
   只在 VM 里做，每次前 `vmup.sh`，guest 内先 `sync`。

---

## 2. 已可判定的负结果（(b)(c)(d) 的直接回答）

### 2.1 (b) secure partition 不用宿主页表，MMU/IOMMU 编程无法改向它们
- COT 里给 FSP 的全是**GPU 物理地址**：`gspFmcSysmemOffset`、`frtsSysmemOffset`、`gspBootArgsSysmemOffset`
  （`src580p/src/nvidia/src/kernel/gpu/fsp/arch/hopper/kern_fsp_gh100.c:950-979`、
  `inc/kernel/gpu/fsp/kern_fsp_cot_payload.h`）。
- FMC 的输入由 `GSP_FMC_BOOT_PARAMS` 的 `target`（`GSP_DMA_TARGET_LOCAL_FB/COHERENT_SYSTEM/
  NONCOHERENT_SYSTEM`，`src595/.../gsp/gspifpub.h:32-122`）+ 裸物理偏移决定。
- BootROM 路径用 `NV_PRISCV_RISCV_BCR_DMAADDR_*`（44-bit 物理地址，`dev_riscv_pri.h:39-56`）+
  `DMACFG.TARGET` 直接 DMA，不经 GPU MMU。
- FRTS 用 `NV_PBUS_SW_FRTS_INSECURE_ADDR_{LO,HI}32` + `CONFIG.MEDIA_TYPE`（PBUS scratch 0x3D–0x3F，
  `hopper/gh100/dev_bus_addendum.h:40-44`，GB100 版 `kern_fsp_gb100.c:391-435`）。
- 结论：GSP-RM（PL2）对 GPU MMU 页表的编程只影响普通 GPU client；FSP/FMC 的 DMA 不走它。
  “PL2 改页表把 secure partition 的取指/数据重定向”这条路**关闭**。宿主/PL2 对 secure partition 的
  唯一地址权威就是上面这些物理地址字段本身。

### 2.2 (c) 宿主可读的 crash dump / log 都是 PL2，不是 PL3
- libos log：`_setupLogBufferBaremetal`（`kernel_gsp.c:3053-3506`）在 sysmem 建缓冲区，并把 **GPA 写在
  缓冲区第 1 个 dword**（`pTaskLogBuffer[1] = memdescGetPhysAddr(...)`，:3118 附近），随后
  `kgspSetupLibosInitArgs`（:5179-5230）把这个**从宿主内存里读出的 PA** 当作 `pa` 传给 GSP-RM；
  log 大小由 registry `RmGspLogBufferSizeTask*` 控制（:3090 附近）。这是“宿主可控 PA/size → PL2 写”，
  不是 PL3。
- RATS trace crash buffer：host sysmem，经 RPC INIT 传给 GSP（`kernel_gsp.c:3196-3260` 附近），PL2。
- CrashCat wayfinder：队列配置来自 falcon scratch 的 WFL0/WFL1（aperture/size/offset **未校验**，
  `src/libraries/crashcat/v1/crashcat_wayfinder_v1.c:60-125`、`crashcat_queue_v1.c:45-115`），
  解码时用 `_kcrashcatEngineCreateBufferMemDesc` 按 FBGPA/SYSGPA 直接 `memdescDescribe`
  （`src/kernel/gpu/falcon/kernel_crashcat_engine.c:200-240`）。理论上可让宿主内核去 map 任意 FB GPA，
  但映射仍走 BAR1/kbus，WPR2 仍返回 fill——**除非** CrashCat 的读取路径与普通 BAR 映射不同（未证，
  成本高、优先级低）。
- 真正与 PL3 相关的宿主可读缓冲只有三个：**sysmem FRTS（1MB，名字就叫 INSECURE）**、
  **WprMeta 里的 crash-report queue**、**PBUS scratch**。C5/C7 围绕前两个。

### 2.3 (d) 复位/电源窗口：resume 已关闭，GC6 桌面不可达
- resume 会重新校验 COT hash（0x377，`vm-lab.md` 2026-12-03 晚4补2），resume 的 frtsV 必须为 0
  （0x89，晚4补5）；SR 密文改动即 0xa8。**resume 侧没有新输入面**。
- GC6：GB202 的 `PDB_PROP_GPU_KEEP_WPR_ACROSS_GC6_SUPPORTED` 为 TRUE
  （`generated/g_gpu_nvoc.c:151-160`），但桌面 5090 无 ACPI RTD3 路径，GC6 不可触发；
  且 Keep-WPR 语义是“FRTS 留在 WPR2、FMC 不重跑”，不是 re-init repeater。
- 错误态 WPR2：已证 teardown 擦成 0xdeaddead 并放锁（`vm-lab.md` 晚4补4）。唯一未测的是
  **不走驱动 teardown 的裸 FLR**（C2）。

---

## 3. 候选详表

### C4（排名 1）强制非 FSP 的 BootROM/FMC 引导：宿主控 BCR DMAADDR / 偏移 / target

**机制（file:line）**
- 引导分支：`kgspBootstrap_GH100`（580 `src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c:833`）
  在 FSP 存在且 `!PDB_PROP_KFSP_DISABLE_GSPFMC` 时走 FSP（:853-856）；否则 SEC2（:861-864）；
  否则 `_kgspBootstrapGspFmc_GH100`（:875 → 函数体 :698-772）。
- 该函数：`kgspResetHw` → 把 `GSP_FMC_BOOT_PARAMS` 的物理地址写进 `FALCON_MAILBOX0/1`
  （:710-714）→ 写 `NV_PGSP_MAILBOX(0)=regkeys`（:717）→ 用**宿主 sysmem 中的 FMC 容器**
  `pGspRmBootUcodeMemdesc` 加上 `pRiscvDesc->monitorCodeOffset/monitorDataOffset/manifestOffset`
  算出三个物理地址，右移 3 位写 `BCR_DMAADDR_{FMCCODE,FMCDATA,PKCPARAM}`（:720-752）→
  `DMACFG = TARGET_COHERENT_SYSMEM | LOCK_LOCKED`（:754-758）→ `CPUCTL.STARTCPU`（:761-764）。
- 这三个 offset 来自 module bindata 的 `RM_RISCV_UCODE_DESC`，是**运行期可写的宿主内存**（我们已有
  改 bindata/desc 的 harness 先例）；`fmcPhysAddr` 也可被 harness 替换成任意物理页。
- 正常 FSP 路径**根本不使用**这些 BCR 寄存器和 desc offsets（COT 里没有它们），所以这是一块
  从未在 GB202 上测过的解析器/DMA 面。

**为什么不在已有关闭面内**
- 前人/我们所有 TOCTOU 都在 FSP/radix3 或 FMC 容器路径；`zero` 次在 GB202 上强制 BootROM 路径。
- 前人 C44 是 GSP HS-binary（0x1027），不是 BootROM；C42 是 vBIOS devinit，不同引擎。
- 该路径的独特之处：**代码/数据/manifest 的物理地址与段内偏移全由宿主决定**，且 BootROM 的
  “验签 vs 取指”时序未知——正是 CMP170HX 类漏洞的土壤。

**实验（bench）**
1. 在 guest 源码加 `BF16_FORCE_ROM=1`：
   - `kgspPrepareForBootstrap_GH100`（:775）不设 `PDB_PROP_KFSP_GSP_MODE_GSPRM`（避免 FSP 准备 COT）；
   - `kgspBootstrap_GH100` 跳过 FSP/SEC2 分支，直接 `_kgspBootstrapGspFmc_GH100`。
2. 第一次用 stock 镜像/offset 只观察可达性：`kgspResetHw_GB100` 的 reset PLM 等待
   （`kernel_gsp_gb100.c:47-90`，寄存器 `NV_PGSP_FALCON_RESET_PRIV_LEVEL_MASK=0x1103C4`）、
   BCR 寄存器回读 `0x110670/674/678/67C/680/684`、`CPUCTL 0x110388` 的 ACTIVE、
   `PBUS scratch 0x1FA14DC`（GSP_FMC_ERROR）、`PGSP MAILBOX0 0x110040`、`HWCFG2 0x1100F4`
   （读回 0xbadf41xx = FSP 仍持有 GSP，写入被丢）。
3. 若可达：
   (a) `monitorCodeOffset` ∈ {0, 0x100, 0x1000, 0xA00}，`manifestOffset` ∈ {0, 0xF200}（互换角色）；
   (b) 把 `pGspRmBootUcodeMemdesc` 的物理地址换成一块**宿主填好的页**（4KB RISC-V 桩：向
       `PBUS scratch 0x1FA14DC` 或某个 sysmem 地址写 magic），PKCPARAM 仍指向真实签名 manifest，
       测 BootROM 是否先验签后取指/是否只验 manifest；
   (c) `DMACFG.TARGET` = LOCAL_FB(0)/IO(3)，地址用 sysmem PA（bit39 置位）与 FB 低地址，测地址解码；
   (d) 在 PKCPARAM 读与 FMCCODE 读之间用 kthread 翻宿主 sysmem 中的代码页（0–50ms 扫描），
       复刻 radix3 TOCTOU 方法。
4. 若 FSP 持有 GSP 导致不可达：改用 **PM suspend 窗口复入**——suspend 流程里 GSP/FMC 已保存并
   halt、reset PLM 由 GSP 主动放开（`kernel_gsp_gb100.c:76-90`），resume 时正常驱动会发 SR COT；
   我们 patch 掉 COT 发送，改走 `_kgspBootstrapGspFmc_GH100`，在 target mask 已释放的状态下让
   BootROM 跑宿主给的 BCR 参数。

**预期可观测**
- 统一 PKC/鉴权失败 → mailbox0 / PBUS scratch 出现固定错误码（如 0x827/0x82e/0xb/0xaff），说明校验
  发生在取指前；
- 宿主桩执行 → scratch 出现 magic 或 sysmem 标记，即**无鉴权 PL3 执行**；
- 不同 offset/target 产生不同错误码（0x2/0x1c）→ 解析器对 offset 有独立校验，记录语义。

**成本/风险**
- 驱动补丁 + 每次 boot 一个变体；若 GSP 被 FSP 锁住，BCR 写被静默丢弃，可能 reset 超时/挂起
  （VM 重启即可）。不要裸机跑。中等风险（PCIe 楔死先例来自 FSP 失败态，此路径也可能）。

**否证条件**
- stock 镜像下 BootROM 路径在任何状态都不可达（所有 GSP 寄存器读 0xbadf/写不落，reset 永远超时）；
- 或所有 offset/target 变体都在同一点以同一 PKC 错误终止，且宿主桩页从未被 DMA 读（可用
  “先填桩页、后检查桩页是否被改动/被读”做旁证）；
- 或 BootROM 只用 manifest 里的 hash 覆盖代码段，TOCTOU 翻转总是被抓。

---

### C2（排名 2）裸 PCIe FLR 后 WPR2 明文残留读

**机制**
- WPR2 保护由 `NV_PFB_PRI_MMU_WPR2_ADDR_LO/HI`（0x1FA824/0x1FA828）定义，驱动在
  `kbusCarveoutWprs_GH100`（`src/kernel/gpu/bus/arch/hopper/kern_bus_gh100.c:963-995`）读它们
  来给 RM 预留。错误态实测：驱动侧 teardown 会把 WPR2 擦成 0xdeaddead 并清 ADDR（vm-lab 晚4补4）。
- 但**裸 FLR（不经驱动 teardown）** 没有理由执行那套擦除：FLR 复位 function 后，devinit/FSP
  重新 arm WPR2 需要时间（实测 COT 前 ~0.17s 已 arm，更早的窗口是 devinit 设置期 ~1.7ms 的
  0xdeaddead 瞬态）。如果 FLR 把 WPR2_ADDR 清掉而 FB 内容未被擦，PRAMIN 就能读到最后一次
  正常 boot 的 WPR2 内容——**包括 FSP 解密后的 FMC 明文**（若 FMC 解密结果驻留 WPR2）。
- 前人观察到的“FLR 后 ~1.3s 掩码 PL2+PL3”说明 FLR 后确实存在一段特殊的寄存器可访问窗口；
  但没人用 PRAMIN 去读**FLR 前**的 WPR2 地址。

**为什么不在已有关闭面内**
- 已有关闭结论基于“错误态 = 驱动 teardown 后”，不是裸 FLR；且 FLR 观察只看了 PLM/掩码，
  没有做 FB 内容检查。

**实验**
1. 正常 boot 到 GSP-RM ready（`gpuopen` 保持），用 `bf16_layout_probe` 记录当时的
   WprMeta/FRTS/bootloader/entry B 物理地址。
2. guest 内并发两个进程：
   - A：`praminmon` 高频（10–100µs）轮询这些 WPR2 页 + `0x1FA824/28` + `0x1103C4`；
   - B：`setpci -s 00:02.0 CAP_EXP+8.w=0x8000`（Device Control 的 FLR bit）或
     `/sys/bus/pci/devices/0000:00:02.0/reset` 触发 FLR。
3. FLR 后立刻（不等驱动 recovery）重开 BAR0 mmap，`praminscan` 扫
   `[WPR2_LO_old - 0x1000000, WPR2_HI_old + 0x1000000]`，分类 fill/0xdeaddead/真实数据。
4. 同时记录 `NV_THERM_I2CS_SCRATCH 0xAD00BC`（FSP boot 完成）、PBUS scratch、GSP mailbox。
5. 若 guest 能重新 insmod，则再一次正常 boot，dump 新的 WPR2 内容作对照。

**预期可观测**
- 任何非 `0xbad0ac00`、非 `0xdeaddead` 的页 = 泄漏。优先看 WprMeta 页（0x7a8f20000，含 ACR patch 的
  真实布局和 `verified` 标记）和 FRTS 页（0x7b5e00000）。
- WPR2_ADDR 在 FLR 后读到 0/0x0fffffff 表示范围寄存器被复位而 FB 未擦。
- 若 FMC 明文在 WPR2 中可读，则用其已知明文继续 SR 侧的 PL3 代码注入（原先卡点）。

**成本/风险**
- 每次尝试一次 VM 重启；FLR 可能让 guest 的 PCIe 设备消失/重新枚举，或把卡在 PCIe 层楔死
  （VM 杀不掉时宿主重启）。中等。

**否证条件**
- 窗口内所有采样都是 fill/0xdeaddead/0；或 FLR 后 WPR2_ADDR 立即被硬件重新 arm 且内容被擦；
  或 PRAMIN 在 FLR 后完全不可用（BAR 无效直到 device 重新初始化）——此时改用 SBR 或 suspend 冷路径。

---

### C1（排名 3）写 PLM 0x1FA7CC 解锁 WPR2_ADDR → PRAMIN 读 WPR2

**机制**
- WPR1/WPR2 ADDR 寄存器共用 PLM `NV_PFB_PRI_MMU_WPR*_ADDR_*__PRIV_LEVEL_MASK = 0x1FA7CC`
  （`hopper/gh100/dev_fb.h:33-52`）。我们实测值 `0x8b8f` 的最自洽解码是：
  低字节 `0x8F` = 读掩码（全 level 可读），高字节 `0x8B` = 写掩码（bit3=PL3、bit1、bit0=PL0 允许，
  PL2 被禁）；即 **ADDR 写是 PL3-only**，与我们“写不锁存”的实测一致。
- 类比寄存器 `NV_PFB_PRI_MMU_LOCK_CFG_PRIV_LEVEL_MASK = 0x1FA7C8` 在 Ampere 头文件里标注 **RW-4R**
  （`ampere/ga100/dev_fb.h:36-39`），GB100 的 `LOCAL_MEMORY_RANGE` PLM 也是 0x1FA7C4
  （580 `blackwell/gb100/dev_fb.h:27-28`）。也就是说，PLM 寄存器在命名上是可写的；问题只是
  “PL0 写它时硬件是否按当前掩码拒绝”。**这一点从未实测**（此前只读了 0x1FA7CC，直接写 ADDR）。
- 若 PL0 能写 0x1FA7CC，把高字节改成 `0x8F`/`0xFF` 让 PL0 可写，再写 ADDR_LO/HI 把 WPR2 范围
  移走/清零，PRAMIN 就能读到真实 WPR2 —— **一步拿到 FMC 明文**。

**为什么不在已有关闭面内**
- 已关闭的是“直接写 0x1FA824/28”（不锁存）；没有动 PLM 本身，也没有在 FLR/suspend 等
  PLM 可能变化的窗口里测。

**实验**
1. R0 先读：`bar0read 0x1FA7C4/0x1FA7C8/0x1FA7CC`，以及 `0x1103C4`（GSP reset PLM）、
   `0x8403F8`（SEC2 scratch PLM），记录各 boot 状态（正常、COT 失败后、FLR 后、suspend 中）。
2. 在 guest 加最小 harness（驱动内或 /dev/mem 以内核态 ioremap，BAR0 用户态 mmap 若可写也行）：
   `writel(0x8F8F, 0x1FA7CC)` → 读回。试 `0x8F8F/0xFFFF/0x0000` 及对 0x1FA7C4/C8 的同型写。
3. 若写落：`writel(0, 0x1FA824); writel(0, 0x1FA828)` → 读回 → 立刻
   `praminread 0x7a8f20000`、`0x7b5e00000`、`0x7b2285000`（entry B）、bootloader 页，比较是否
   还是 0xbad0ac00。
4. 若正常态不行，改在 C2 的 FLR 窗口里、或 PM suspend（GSP halt、reset PLM 被放开）里重试。
5. 若 ADDR 写仍不落，试只写 HI 或只写 LO（可能分别有独立锁存/校验），以及写 `0x1FA824` 的
   `VAL` 域时保留原值的某些位（避免“范围包含当前访问”自洽性检查）。

**预期可观测**
- PLM 读回变化 = 第一道门开了；ADDR 读回变化 = 第二道门开了；PRAMIN 出现真实字节 = **WPR2 泄漏**。
- 若 PLM 写被丢，读回仍 0x8b8f；若 ADDR 写被丢，读回仍 0x7ffffe00/0（此前实测值）。

**成本/风险**
- 5 分钟，不需 boot；写错 PLM 可能导致宿主暂时失去对 WPR 寄存器的读权限（重启恢复）。低风险。

**否证条件**
- PLM 写永远读回原值（硬件硬连 PL3-only）；或 ADDR 写即使 PLM 改了也不落（另一层锁）；
  或 PRAMIN 仍 fill（防火墙用独立的影子寄存器，不实时跟 ADDR）。

---

### C5（排名 4）COT `frtsVidmemOffset` 布局杠杆：FRTS/WPR2/PMU 三方位置不一致

**机制**
- `frtsVidmemOffset` 是不在 COT hash 内的宿主字段（resume 侧已证 FSP 接受任意值但要求 size=0；
  冷启动我们长期用 `BF16_COT_VARY=0x40000000` 且 boot 干净）。它同时驱动三个消费者：
  1. FSP/ACR：FRTS 与 WPR2 布局（`frts = fbSize − COT − 0xA200000` 实测公式）；
  2. 驱动 PMU 预留：`kpmuReservedMemoryOffsetGet_IMPL`（580 `src/kernel/gpu/pmu/kern_pmu.c:124-172`）
     `pmuRsvdOffset = fbSize − frtsVidmemOffset + ExtraReserved(4KB)`；
  3. WprMeta（ACR patch 后）里的 `frtsOffset/frtsSize/gspFwWprEnd/pmuReservedSize`
     （`gsp_fw_wpr_meta.h` 布局注释、`kgspPopulateWprMeta_GH100` 580:295-390）。
- 三者公式不同（FSP 减 `0xA200000`，驱动只减 `COT − 4KB`）。若不一致，真实 FRTS/PMU 可能落在
  RM 预留之外；RM 随后把普通 FB 分配给它 → 宿主可写 secure/PMU 数据，或 FRTS 落在 WPR2 外可读。
- 另外 `PMU` 在 GB202 是 self-init（`generated/g_kern_pmu_nvoc.h:367-372` 对 GB202 绑 `NV_TRUE`），
  预留 = 0x900000 + surfaces + 4KB，且 PMU 是公开情报里的“PLM re-lock 写者”（issue #2 认为它只是
  Light Secure/PL2，但如果它的 re-lock 写发生在 PL3，则 PMU 数据注入有直接 PLM 价值）。

**为什么不在已有关闭面内**
- 只跑过 `0x40000000` 一个值；从未记录 WPR2_ADDR 与 ACR patch 后的 PMU/FRTS 实际位置，也从未
  在 COT 偏移下 PRAMIN 读 FRTS 页；meng-luo C2 只指出“无 FB 边界估计”，未做布局对账。

**实验**
1. `BF16_COT_VARY` 取 {0x200000, 0x40000000, 0x7F000000, 0x7FFFFFFF, 0xFFFFFFFE}（注意 size 必须非 0；
   小于 shuttie 的 ≥1GiB 窗口可能被 0xd9 拒绝，记录之）。
2. 每次 boot 记录：`bf16_layout_probe`（frts/gspFwWprStart/gspFwWprEnd/nonWprHeap/pmuReservedSize/
   fbSize，ACR patch 后）、`bar0read 0x1FA824/28`、驱动 PMU offset（加打印）、RM 的 FB 预留日志。
3. 对 FRTS 页和驱动 PMU 区间做 `praminread/praminscan`，分类是否 fill（说明在 WPR2 内）。
4. 若发现 FRTS 在 WPR2 外（非 fill）：读其 1MB 内容找明文结构（magic/指针/0x7b… FB 地址/0x8… sysmem
   地址），并在 resume 前写入标记，看 FMC/GSP 是否消费（FRTS 是可写输入则可能注入）。
5. 若发现驱动 PMU 预留与 ACR 的 PMU 位置不重叠：用 VMM/CUDA 在“洞”里分配 FB 并写标记，观察 PMU
   是否异常（PMU halted/FECS error/时钟异常），确认是否存在宿主可写的 PMU backing store。

**预期可观测**
- 不同 COT 值下 WPR2_ADDR 跟随/不跟随 FRTS；FRTS 页 fill vs 真实数据；驱动与 ACR 的 PMU 位置差；
  out-of-range 值的新 FMC 错误码。
- 如果 FRTS 可读且含明文，则是继 WPR2 之后的第二个“secure 数据宿主可读”面。

**成本/风险**
- 每个值一次 boot；极端值可能让 FSP 卡死（vmup）。低-中。

**否证条件**
- FSP 对 offset 有强窗口校验（<1GiB 或 >fbSize 一律拒绝），且合法区间内 ACR 布局与驱动 PMU 公式
  始终一致，WPR2_ADDR 始终覆盖 FRTS（全 fill）。

---

### C3（排名 5）运行期重发 COT / NVDM reset：FMC 重启 repeater 与 teardown 窗口

**机制**
- `fsp-rpc-notes.md` 已记录：正常 boot 后重放驱动自己的 COT，**FSP 无响应且随后停止应答**——说明
  COT 被接受并改变了 FSP 状态（很可能进入“等待/执行 GSP 引导”的状态）。这暗示运行期可以再次
  触发 FSP 的 secure-boot 流程。
- `NVDM_TYPE_RESET = 0x4` 在 `fsp_nvdm_format.h:36` 定义但驱动从不发送；`NVDM_TYPE_FSP_GSP_COMM
  = 0x21` 也从不被 RM 使用（GSP 侧用）。运行期发 0x4 可能复位 FSP 管理分区，重跑其 boot；
  发 0x14 可以让 FSP 重新鉴权/解密/引导 FMC。
- 若成立：每次 COT 都是一次 **PL3 引导 attempt**，可以在同一个 VM boot 内反复改 unsigned 字段
  （`frtsVidmemOffset`、`gspFmcSysmemOffset` 指向我们注入的 595/CC 容器、`gspBootArgsSysmemOffset`
  指向我们改写的 boot params、WprMeta 内容），无需 chip reset；还可能暴露“WPR2 已武装但新 FMC 尚未
  接管”的窗口。

**为什么不在已有关闭面内**
- 只有一次无观测的重放；没有变体、没有 reset 命令、没有在重放后看 GSP/WPR2/PRAMIN 状态。
  我们的 COT 实验全是 boot 前一次性的。

**实验**
1. 正常 boot 到 GSP-RM ready。用 guest 现有 EMEM 工具（`capg.c`/`ok.c` 模式，BAR0 0x8F2AC0/0x8F2C00）
   在 t0 发送**当前有效 COT**（从驱动 dmesg/日志抓 860B payload，或按 bindata 重建）。
2. 1ms 周期采：PBUS scratch 0x1FA14DC、`PGSP MAILBOX0 0x110040`、`HWCFG2 0x1100F4`、
   `WPR2_ADDR 0x1FA824/28`、`0xAD00BC`、PRAMIN 的 WprMeta/FRTS/entry B 页；同时看 dmesg 的
   Xid/RPC timeout。
3. 变体：COT 的 `frtsVidmemOffset=0x80000000`；`gspFmcSysmemOffset` 指向宿主注入的 595 FMC 容器；
   `gspBootArgsSysmemOffset` 指向一个我们写好的 `GSP_FMC_BOOT_PARAMS`；WprMeta 预填不同布局。
4. 单独测 `NVDM 0x4` 空 payload，观察 FSP 是否复位（THERM scratch 0xFF 是否先清后回、是否重新应答）。
5. 若 FSP 确实重跑：在重跑期间用 kthread 翻转宿主 FMC 容器（复用 BF16_RACE 方法），看是否出现
   “鉴权通过但执行被改”的新证据（此前 radix3 只证明校验层）。

**预期可观测**
- FSP 0x15 响应码（成功/新错误码）或静默 + GSP-RM 死亡（Xid/RPC timeout）；
- mailbox0 出现 FMC 错误码；WPR2_ADDR 变化；PRAMIN 在窗口内出现新数据；
- 0x4 后 FSP 重新应答 CAPS_QUERY（=管理分区重启）。

**成本/风险**
- 每次便宜，但失败 COT 已多次导致 FSP 脏状态/PCIe 楔死；只 VM，每次前 vmup。中。

**否证条件**
- 任何 COT 重放都只得到“静默且 FSP 死”，GSP 不受影响、WPR2 无变化；0x4/0x21 被忽略；
  则运行期 repeater 不存在。

---

### C6（排名 6）GSP_FMC_BOOT_PARAMS 未测字段：target / carveout / bootArgsOffset / regkeys / flush

**机制**
- FMC（PL3）从 COT 的 `gspBootArgsSysmemOffset` 指向的宿主 sysmem 读取 `GSP_FMC_BOOT_PARAMS`
  （`gspifpub.h:47-122`）。驱动用 memdesc 物理地址填字段（580 `kernel_gsp_gh100.c:411-491`），
  但缓冲区是宿主内存，可被 harness 任意改写。字段包括：
  `bootGspRmParams.{target, gspRmDescSize, gspRmDescOffset, wprCarveoutOffset, wprCarveoutSize,
  bIsGspRmBoot}`、`gspRmParams.{target, bootArgsOffset}`、`gspSpdmParams`、
  `gspRmMemParams.{flushSysmemAddrValLo/Hi}`。
- `wprCarveoutOffset` 注释原文：“Physical offset in FB to set the start of the WPR containing GSP-RM”，
  `wprCarveoutSize`：“Size in bytes of the WPR”。注释说在“WPR 可由 ACR 隐式分配”的环境无效——
  GB202 是否属于该环境未验证。
- 记忆笔记提到 580 harness 已有 case 19/25（target）、21/22（carveout）、26（bootArgsOffset）、
  27（regkeys），但 **vm-lab.md 的矩阵只记录了 20/14/16/18/23 的结果**，这些 case 从未跑过/记录。
- `flushSysmemAddrValLo/Hi` 只在 CC property 下被驱动填（`kern_fsp_gb100.c` 的 `GSP_RM_MEM_PARAMS`；
  595 `kernel_gsp_gh100.c:437-443`），但 FMC 读的是我们写的字段值；该值最终会进
  `NV_PFB_HSHUB_ZB_PCIE_FLUSH_SYSMEM_ADDR_*`（`kern_mem_sys_gb100.c:124-175`），驱动的
  `kmemsysAssertSysmemFlushBufferValid_GB100` 会断言它等于自己的 buffer——可 patch 掉断言后观察
  “PL3 把宿主 PA 写进 flush 寄存器”是否发生以及 flush 是否向该地址写数据。

**为什么不在已有关闭面内**
- 已有矩阵只覆盖 WprMeta 字段和 `gspRmDescSize`；boot params 的 target/carveout/bootArgs/regkeys
  从未有结果。WprMeta 是“被鉴权镜像的布局描述”，boot params 是“宿主告诉 PL3 去哪读”，两者信任级别不同。

**实验**
1. 先在 guest `/root/src580` 里确认 BF16WprCase 19/21/22/25/26/27 的确切注入位置和值（源码不在本地
   分析树中），再逐个跑。
2. 变体：
   - `target` = 0(LOCAL_FB), 2, 3(COUNT), 0xFFFFFFFF；偏移分别用正常 sysmem PA、FB 地址
     （0x7B5E00000）、带 bit39 的 sysmem PA（GB100 `NV_LOCALIZATION_MODE_BIT_IN_ADDRESS_OFFSET=39`，
     `mem_mgr_gb100.c:76`）；观察 FMC 是否按 target 选择 aperture（用不同内容/错误码判别）。
   - `wprCarveoutOffset` ∈ {0x10000000, 0x7F0000000, frts−0x2000000}，`wprCarveoutSize` ∈ {0, 0x8000000,
     0x40000000}；看 WPR2_ADDR 是否变成我们给的值（host 可读！）。
   - `bootArgsOffset` 指向未映射 PA / FB 页 / 我们填的假 libos init args（`kind/loc/id8/pa/size` 数组），
     看 FMC 是否读取（错误码变化 = FMC 消费，之后 fuzz 数组）。
   - `flushSysmemAddr` 指向带 canary 的宿主页，boot 和一次 PM suspend/resume 后查 canary。
3. 若 target=LOCAL_FB + `gspRmDescOffset`=WPR2 内 FRTS 地址（0x7B5E00000）不报错，说明 FMC 用宿主给
   的 FB 地址读自己的 WprMeta——下一步用 PRAMIN 在该 FB 页写假 WprMeta 并观察解析（虽然宿主本来
   就能控制 sysmem WprMeta，但 FB 目标绕过了“WprMeta 必须来自 sysmem”的任何隐含假设）。

**预期可观测**
- 新错误码（target 非法/target 切换 → 0x2/0x1c/超时）；WPR2_ADDR 变成 carveout 值（大成功）；
  canary 被写；bootArgs 指向坏地址导致 FMC 报错或不 boot。
- 若全部字段被忽略/统一拒绝，则该面关闭。

**成本/风险**
- 每变体一次 boot；target=3/负值可能挂 FSP（vmup）；低-中。

**否证条件**
- 所有变体 boot 结果与 stock 完全一致且 WPR2_ADDR/布局不变；或所有非法值统一早期拒绝、合法值
  与 driver 默认等价。

---

### C7（排名 7）WprMeta crash-report queue：PL3 崩溃态泄漏 / PL3 写宿主或 WPR2

**机制**
- `kgspPopulateWprMeta_GH100`（580:365-375）把宿主分配的 crashcat queue memdesc 的物理地址和大小
  写进 WprMeta 的 `sysmemAddrOfCrashReportQueue/sizeOfCrashReportQueue`；该 union 与
  `partitionRpcAddr/elfCode/Data` 字段重叠（`gsp_fw_wpr_meta.h` union 注释），说明 bootstrapper/ACR
  会读这块。WprMeta 是宿主内存 → 两个字段都可被 harness 覆盖。
- CrashCat 报告包含 RISC-V CSR/GPR/TRACE/IO32 状态（`crashcat_report.c:70-100` 的 packet 类型）。
  若 FMC 在错误时向该 PA 写报告，就是 **PL3 寄存器泄漏到宿主内存**；若 PA 指向 WPR2，就是
  **PL3 写 secure 内存**。

**为什么不在已有关闭面内**
- crashcat 此前被当作 GSP-RM (PL2) 功能，从未在 FMC/Booter 引导路径里测；WprMeta 字段的 harness
  （case 1..28）也没有 crash queue 项。

**实验**
1. 覆盖 WprMeta `sysmemAddrOfCrashReportQueue`：
   (a) 指向宿主 4KB 页，正常 boot → dump（看 header/put/get/字符串）；
   (b) 指向 guest PA 0（NULL 页），boot → 查 PA 0 是否被写（若是，PL3→宿主写原语）；
   (c) 指向 WPR2 内 FRTS 页 0x7B5E00000，size 0x1000，boot → 看 FMC 错误码是否变化（写入会破坏 FRTS）；
   (d) 用 `gspRmDescSize=0x2000` 触发 FMC 0x1c 错误后再 dump 宿主页。
2. 同时用 `praminmon` 观察对应 FB 页是否出现 CrashCat 头（如果 (c) 未被防火墙挡）。

**预期可观测**
- 宿主页出现非零/魔数/寄存器值 = 泄漏；PA 0 被写 = 原语；指向 WPR2 导致 boot 行为变化 = PL3 写证据。
- 若宿主页恒 0，说明 FMC 不消费/不写，关闭。

**成本/风险**
- 低；写坏 FRTS 可能让 FMC 失败（vmup）。低。

**否证条件**
- 所有情况下宿主页/PA0 均无写；FMC 行为与 stock 相同。

---

### C8（排名 8）COT 窗口内写 SEC2/FWSEC DMEM（此前读就破坏 RPC）

**机制**
- SEC2（PSEC，base 0x840000）在 FSP 处理 COT 期间是活的：`fsp-rpc-notes`/vm-lab 记录“SEC2 DMEM
  0x8401c0/c4 在 FSP 处理 COT 的窗口内**读**会破坏 RPC——COT 在途时单发读回 0xffff、WPR2 变脏”。
  读都能造成破坏，说明 PL0 的访问能进入参与 COT 的引擎状态；写则可能注入。
- SEC2 的 falcon 寄存器布局：`NV_PSEC_EMEMC 0x840AC0`、`QUEUE_HEAD 0x840C00`、`MSGQ 0x840C80`、
  scratch group2 0x840320（PLM 0x8403F8）（`blackwell/gb20b/dev_sec_pri.h:26-67`）；IMEM/DMEM 控制
  寄存器不在公开头文件里，此前经验地址是 0x8401C0/C4（值/数据对），也可试 falcon v4 标准
  0x180/0x184/0x188/0x18C。
- FWSEC 的 FRTS 命令格式（`kernel_gsp_frts_tu102.c:101-131`）含 `frtsRegionOffset4K`、
  `frtsRegionSize`、`frtsRegionMediaType`——如果这些在 SEC2 DMEM 里，写它就可能改变 FRTS 的落点/介质。

**为什么不在已有关闭面内**
- 此前只做了读，并且把结果当成“明文泄漏阴性”处理；没有做写注入，也没有把 DMEM 访问和 COT 结果
  做因果关联。

**实验**
1. 先做无写 recon：boot 到 COT 前，1ms 周期读 SEC2 0x840000–0x840400/0x840AC0/0x840C00/0x840320，
   确定哪些地址在 COT 窗口（t0≈COT 发送，持续 ~45ms）返回非 0xbadf。
2. 在 t0+0..45ms 用 DMEMC/DMEMD 协议（先写控制寄存器带 AINCW，再写数据）向 0x8401C0/C4 窗口的
   若干个偏移写 canary dword；每次一个偏移、一个时间点，观察：
   COT 响应（0xb/0x33/0x177/新码/0）、PBUS scratch 0x1FA14DC、WPR2_ADDR、PRAMIN 的 FRTS 页、
   canary 是否出现在 FRTS/scratch。
3. 若 canary 出现在与 FRTS 相关的寄存器/内存，下一步尝试把 `size/media/offset` 类值改成指向
   WPR2 内部页或 FB 低地址。
4. 全程 VM；每次前 vmup；一旦 PCIe 层异常（cfg 全 F）立即停。

**预期可观测**
- COT 错误码变化或 boot 行为变化；FRTS 落点/介质变化；canary 回读；或直接 PCIe 楔死（阴性但也说明
  写进入了关键路径）。

**成本/风险**
- 中-高：这一区域此前读就破坏 RPC 并导致过 PCIe 卡死；写入更可能。只 VM，且做好宿主重启准备。

**否证条件**
- 写全部被丢（0xbadf/读回不变）且 COT 结果不变；或窗口窄到无法命中（需 <100µs 定时）。

---

### C9（排名 9）MNOC mailbox port 2：PL0 直连/伪造 GSP↔FSP 通道

**机制**
- 驱动为 FSP 建了一个 MNOC mailbox aperture：`kfspConstructHal_GB100` 用
  `ioaprtInit(&pKernelFsp->mboxAperture, ..., NV_PFSP_MNOC_RX_FIFO_DATA(0), 0x200)`
  （595 `kern_fsp_gb100.c:66-70`），端口号 `KERNEL_FSP_MBOX_PORT 2`（:47）。
- 只有在 registry `RmFspUseMnoc`（`nvrm_registry.h:1930-1934`，bit0=CPU、bit1=GSP、bit2=both）
  置位时才走 MNOC（`kern_fsp.c:166-178`）；否则走 EMEM。寄存器布局在
  `dev_mnoc_pri_zb.h:27-78`：SENDMBOX 0x104+port*0xC、RECEIVEMBOX 0x184+port*0xC、数据
  0x108/0x188+port*0xC；消息大小 20-bit（最大 1MB），发送用 MESSAGE_TRIGGER bit20。
  映射到 BAR0：aperture 0x8F1E00 + {0x11C/0x120, 0x19C/0x1A0}。
- GSP-RM 也用 MNOC MCTP 与 FSP 通信（595 固件字符串 `HUBCLIENT_FSP`、`mnoc.elf`、`RmFspUseMnoc`；
  GSP strings），FSP 依据 MCTP SEID/Tag 分流，而 SEID/Tag 由发送方填。NVDM 类型 0x4(RESET)、
  0x21(FSP_GSP_COMM)、0x12(FW_UPDATE)、0x13(PRC)、0x14(COT) 都在 FSP 的支持表里
  （`fsp_nvdm_format.h:36-50`；615 还多了 0x23/0x25/0x26，`agents/feature-delta/src615/.../nvdm_format.h:43-63`）。

**为什么不在已有关闭面内**
- 我们所有 FSP 实验都只走 EMEM channel 0；MNOC 路径、SEID 伪造、0x4/0x21 从未试过。

**实验**
1. `NVreg_RegistryDwords="RmFspUseMnoc=1"`（CPU）boot，确认驱动的 CAPS_QUERY/clock-boost 走 MNOC
   （观察 0x8F1F9C/0x8F1F1C 的 busy/ready 位），并能拿到与 EMEM 相同的响应。
2. guest 用户态 BAR0 mmap，直接构造一帧：MCTP dword（SOM/EOM/SEID/Tag/SEQ）+
   NVDM dword（type<<24 | 0x10de<<8 | 0x7e）+ payload；写 0x8F1F9C（size|trigger）、
   0x8F1FA0 逐 dword 发；轮询 0x8F1F1C 的 MESSAGE_READY 后读 size/数据。
3. 先用 CAPS_QUERY 校准（与 EMEM 应答对比），再依次发 0x4（空 payload）、0x21（空/带小 payload）、
   0x13（PRC 读 0x2D）、0x14（COT）。
4. 用 `RmFspUseMnoc=3`（both）看是否会改变 GSP 侧通道选择（GSP 字符串里也有该 regkey）。

**预期可观测**
- MNOC 响应字节与 EMEM 一致 = 通道存在；0x4 后 THERM scratch/应答变化 = FSP 复位；
  0x21 被接受并触发 GSP 侧动作（Xid/handshake）= 伪造通道成立；0x14 与 C3 联动。
- 若 FSP 只接受 EMEM/只接受 GSP 端口，则无效。

**成本/风险**
- 低；MNOC 写可能扰乱 GSP↔FSP 心跳（Xid），vmup 恢复。低-中。

**否证条件**
- RmFspUseMnoc 只改驱动侧传输、FSP 对 CPU 端口 2 消息不响应；或响应与 EMEM 完全相同且无状态副作用。

---

### C10（排名 10，但**高风险，需用户明确批准**）PRC knob 写（0x13）

**机制**
- `NVDM_TYPE_PRC=0x13`；驱动只读 knob（`NVDM_PRC_PPCIE_READ_OBJECT 0x0C` / knob 0x2D，
  `kern_gpu_gh100.c:545-600`）。协议结构简单：`{prcObjType, numBytes, knobId[, value]}`，
  错误码 `FSP_ERR_PRC_ERROR_INVALID_KNOB_ID=0x1E3`（`kern_fsp_retval.h:28`）是合法 knob 的 oracle。
- PRC 是**持久运行时配置**：公开 issue #1442 记录 knob 写“survived cleanup”。若存在安全相关 knob
  （fuse error check 关闭、debug、secure boot 行为、FRTS/WPR 行为），写入可能改变 FSP 的引导决策。
- 与 PL3 的关系：FSP 是 PL3 管理分区；改它的配置可能间接影响 FMC 鉴权/布局（例如关掉 fuse 检查
  或切 debug 路径），但更可能是“改变行为”而非“给代码执行”。

**为什么不在已有关闭面内**
- 我们只把 PRC 当只读的 PPCIE 探测；没有 knob 写扫描、没有持久性测试。

**实验**
- 仅在隔离台架、可接受变砖风险时：EMEM ch0 发 PRC 写，objType 0..0x20、knobId 0..0x100、
  numBytes 2/4，记录 0x1E3 vs 其他；命中后 guest reboot 复读，再冷复位复读（判断是否 NVRAM）。
- **风险**：若写入被存进非易失 PRC 区，可能跨电源周期持久，导致卡无法 boot，且远程无法恢复。
  建议排在最后，且先确认 FSP PRC 存储介质（可从 595 固件 strings 搜“prc”“nvdm”“persist”佐证）。

**否证条件**
- 所有写都 0x1E3/无响应；或写成功但不持久、不影响任何 boot 行为。

---

### C11（排名 11）CMS2 OOBHUB 间接读窗口越界

**机制**
- `kfspDumpDebugState_GB100` 通过 `NV_POOBHUB_RCV_INDIRECT_CMS2_MEM_RD_ADDR/DATA`
  （0x8AA374/0x8AA378，`blackwell/gb100/dev_oob_pri.h:27-28`）读 CMS2 日志，索引仅 0x50–0x7F
  （595 `kern_fsp_gb100.c:259-275`）。索引宽度/解码范围未在驱动侧约束。
- CMS2 是管理子系统（FSP 的宿主侧），若该窗口实际映射 FSP/CMS2 SRAM，越界索引可能读到 FSP 代码/
  数据、scratch 或密钥材料。

**为什么不在已有关闭面内**
- 从未越过 0x50–0x7F 探测；C28 只测了 EMEM/DMEM 端口。

**实验**
- guest BAR0 mmap：for idx in 0..0xFFFF（或 0..0x3FFF）写 ADDR=idx，读 DATA，记录；找 ELF magic、
  ASCII、0x7b…/0x8… 指针、与 PBUS/THERM scratch 相同的值。只读，不写。
- 同时对照已知 log 区（0x50–0x7F）确认窗口语义；若 ADDR 高 bits 被忽略，扫描步长可加大。

**预期可观测**
- 0x50–0x7F 之外的稳定非零数据 = 窗口比驱动用法宽；出现 FSP 版本串/代码 = 重大泄漏。
- 若全部 0/0xffffffff 或只 decode 7 bits，则关闭。

**成本/风险**：极低；OOB hub 可能有读副作用，VM 内做，出现 THERM scratch 变化即停。

---

### C12（排名 12）WprMeta 小/零 descSize、flags、heapVfPartitionCount、bootCount

**机制**
- `gspRmDescSize` 由宿主 boot params 给出（默认 0x100）；此前只测了 0x2000（0x1c 拒绝）。更小的值
  可能让 FMC 只拷贝/解析前缀，跳过尾部字段（`flags`/`verified`/`gspFwHeapVfPartitionCount`），
  或留下未初始化字节（FMC 侧 DMEM 可能是上次 boot 的残留）。
- `flags` 位（`gsp_fw_wpr_meta.h`：CLOCK_BOOST/RECOVERY_MARGIN_PRESENT/PPCIE/MULTI_GPU_NVLE/
  SCAN_RECOVERY_MARGIN）由宿主置位；`gspFwHeapVfPartitionCount` 宿主置 0，改成非 0 会让 FMC 按 VF
  分区切 WPR 堆；`bootCount` 可能影响是否重新加载镜像；`gspFwRsvdStart/fbSize/vgaWorkspaceOffset/
  Size` 宿主置 0 但参与布局运算。

**为什么不在已有关闭面内**
- 矩阵只覆盖大值；flags/vfPartitionCount/bootCount 从未变过。

**实验**
- BF16WprCase 扩展：descSize ∈ {0, 8, 0x10, 0xF8, 0xFF, 0x100, 0x101, 0x180}；flags ∈ {0x2,0x10,0x1F,0xFF}；
  heapVfPartitionCount ∈ {1,8,0x3F,0xFF}；bootCount ∈ {0,0xFFFFFFFF}；fbSize/vgaWorkspaceSize 非 0。
  记录 FMC 错误码/boot/布局探针。

**预期可观测**：新错误码、偏移布局、或未初始化字段导致的异常 boot。概率低。

---

## 4. Bench runbook

**零风险先做（R0–R4，不需要 boot 变体）**
- R0：每次 boot（正常/COT 失败/FLR/suspend）后记录 `0x1FA7C4/C8/CC`、`0x1FA824/28`、`0x1103C4`、
  `0x8403F8`、`0x8400F4`、`0x840100`、`0x840320`、`0xAD00BC`、`0x1FA14DC`。
- R1：boot 后 dump **sysmem FRTS 1MB**（harness 打印 `frtsSysmemOffset`，宿主按 vm-lab 的
  qemu /proc/pid/mem 方法读 guest RAM），看是否非零/明文/指针（C5 的泄漏面）。
- R2：对比 `bf16_layout_probe`（ACR patch 后的 WprMeta）与驱动 `kpmuReservedMemoryOffsetGet`
  的 PMU/FRTS 位置（C5）。
- R3：CMS2 越界只读扫描（C11）。
- R4：MNOC 寄存器只读 recon（0x8F1F1C/9C 的 ready/size/credit），不发送（C9）。

**工具**
- 已有：guest `praminread`、`praminscan`、`praminwrite`、`bar0read`、`praminmon`、`gpuopen`；
  宿主 `/root/srstate/`（qemu RAM dump/扫描）；`/root/vm/vmup.sh`；9p `hostnv`。
- 需新增（一次编译反复用）：
  - `bar0write`：驱动内 harness 或 guest 内核小模块（BAR0 用户态 mmap 若可写则最简单）；
  - `BF16_FORCE_ROM`、`BF16_BOOTPARAM_CASE/VAL`（target/carveout/bootArgs/flush/descSize/flags）、
    `BF16_CRASHQ_PA/SIZE`、`BF16_PLM_WRITE`、`BF16_COT_REPLAY`（运行期 EMEM 发送）、
    `BF16_SEC2_POKE`。
- 每次实验顺序：`vmup.sh` → guest sync → 编译/校验 `strings nvidia.ko | grep BF16` → insmod →
  `gpuopen` → 实验 → 记录 → sync。失败 FMC/COT 后必须 vmup（FSP 脏状态会假阳性 0x177）。

**优先级执行序**
1. R0–R4（今天、零风险）。
2. C1（PLM 写，5 分钟）→ C2（FLR，1 次 VM）→ C5（COT 值矩阵，N 次 boot）。
3. C3（运行期 COT/reset，1 次 VM 内多次尝试）。
4. C4（驱动补丁 + ROM 路径；先测可达性，再测宿主桩）。
5. C8/C6/C7（按 R0–R4 与 C5 的结果决定）。
6. C10 仅在用户明确批准且接受潜在不可恢复风险时。

---

## 5. 诚实评估

- **直接写 PLM 的概率接近 0**：FEAT_OVR_PLM 与 FUSE 块由 PL3/硬连线门控；我们没有任何 PL3 代码执行，
  也没有发现 PL0 可直接写的 PLM/FUSE override 寄存器。C1 若成功也只是读 WPR2，不是写 PLM。
- **PL3 执行的唯一现实路线仍是 FMC 本身**：要么在其引导输入上做文章（C4/C3/C6/C7），要么先拿到
  WPR2/FMC 明文把 SR 通道升级（C1/C2/C5）。前者的守门人是 BootROM/FMC 的 PKC 校验；后者是 WPR2
  防火墙。两者都是硬门，但都存在未测的“实现层”假设（BootROM 的 offset/target/TOCTOU、PLM 的自保护、
  FLR 的擦除时序、布局公式的不一致）。
- C4 与 C2 是唯二“如果成立就直接改变局面”的候选，建议优先；其余多是信息收集/降低不确定性。
- 所有“宿主可控 PA→PL3”字段在 VM 台架都受 VT-d 约束（sysmem DMA 只能到 guest RAM）；如果未来回到
  裸机（SB 关闭后），这些字段的价值会显著上升（可指向任意宿主物理内存）。
- 若 C1/C2/C4 全部阴性，本方向剩余价值主要在 C3/C5 的重复器与布局，以及公开 backlog 的
  vBIOS devinit（C42）与 HS-binary（C44）——本轮未展开，因为它们不属于“memory/DMA/mailbox/register”
  的当前范围。

## 6. 跑之前要从 guest 源码确认的点

1. `/root/src580` 里 BF16WprCase 19/21/22/25/26/27 的确切注入对象与值（本分析只有 vm-lab 的摘要）。
2. `BF16_COT_VARY` 目前默认 2/0x40000000 是否仍在；跑 C5 前确认不会与其它 hook 叠加。
3. `BF16_COT_RESUME_XOR/FRTS_SIZE/SR_AINCR_DUMP` 是否已复位为 0（否则 resume 实验全假失败）。
4. `_kgspBootstrapGspFmc_GH100` 在 580 上是否还有额外前提（`pGspRmBootUcodeMemdesc` 已在
   `kgspPrepareBootBinaryImage` 分配、`kflcnSetRiscvMode` 已在 bootstrap 开头调用）。
