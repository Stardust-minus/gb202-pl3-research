# GB202 vBIOS / devinit / 平台通路复核（615.78.08）

日期：2026-12-03。只读本地分析：`src580p`、`src595`、`agents/feature-delta/src610|src615`（615.78.08，shallow）、
`driver595/extract`、`driver620`、`driver/NVIDIA-Linux-x86_64-615.78.08.run`、`prom_gb202.bin`、
`/root/research/gb202/nv-uefi`（社区只读资料，非 NVIDIA 源）。未上机，未 ssh <bench-host>。

## 0. 裁决（TL;DR）

1. **C42 按原表述为假。** GB202 上 Linux 开放模块（580/595/610/615）**根本不读 vBIOS ROM**：
   `kgspExtractVbiosFromRom` 在 GB202 的 HAL 分派是 `kgspExtractVbiosFromRom_395e98`，
   函数体返回 `NV_ERR_NOT_SUPPORTED`；整条 vBIOS→FWSEC→FRTS/SB 路径在 Hopper/Blackwell 引导流程里
   也不存在。580 与 615 的 vBIOS 解析代码逐字节相同（md5 相同），所以“615 patched open modules
   能加载改签 vBIOS”在本源码里没有对应代码。
2. Blackwell 的 devinit 由 **FSP 在 chip reset 时从不可变 ROM 自行执行**（bootfsm 触发），
   驱动只轮询 `NV_THERM_I2CS_SCRATCH==0xFF`。主机在 devinit 之前/期间没有任何输入面。
3. FEAT/PLM 的门是 **PL3 写权限**：`FEAT_OVR_PLM@0x823804` 冷读 `0xfffffb8f`（[7:4]=8，仅 PL3 可写）；
   PL0/PL2 写全部静默丢弃；FLR 会把 `FUSE_SS_PLM` 短暂复位到 `0x80842bcf` 再锁回。只有 FSP/FMC 一类
   PL3 固件能写。主机没有窗口。
4. 仍值得做的**新平台面**（不在我们笔记/前人清单里）排序：
   **PCI PBI postbox（config space）> FSP NVDM SMBPBI(0x18) REGISTER_ACCESS > HS binary 0x1027
   宿主拦截 > FSP FW_UPDATE/ROMREAD/UEFI_RM/TNVL/GSP_COMM > OOBHUB/MNOC > NV_THERM scratch 竞态**。
   前两条是“让 PMU 代写寄存器”的直接通路，不需要 PL3 代码。
5. C42 唯一未被否证的残余是**把改过的 vBIOS 写进 SPI flash**（需要 ERoT/NVFlash 写原语；FSP 的
   GFW/V6 ucode 是签名+加密的；高砖卡风险）。这不是“RAM 镜像、坏镜像重启恢复”的低风险实验。

## 1. C42 前提逐条核对

### 1.1 驱动怎么读/验 vBIOS（GB202）

- 唯一的 vBIOS ROM 读取器是 `src/nvidia/src/kernel/gpu/gsp/arch/turing/kernel_gsp_vbios_tu102.c`
  （`kgspExtractVbiosFromRom_TU102`，615 树 `:442`）：它先 `kbifPreOsGlobalErotGrantRequest_HAL`
  要 EEPROM grant（`:482`），然后通过 `NV_PROM_DATA` 逐字节/逐字读最多 1 MiB（`s_promRead32/08`，
  `:59-85`），解析 PCI ROM 头、PCIR、PCI Data Extension，定位 expansion ROM，最后整个拷进 sysmem。
- 解析 FWSEC ucode 的是 `src/nvidia/src/kernel/gpu/gsp/kernel_gsp_fwsec.c`：
  - 扫 BIT 头（`s_vbiosFindBitHeader`，`:404`），只校验 **8-bit 头和**（`:441`，`(checksum&0xff)==0`）。
  - BIT token 0x70 (`BIT_TOKEN_FALCON_DATA`) → Falcon ucode table（`:560-640`），只接受 V2(60B)/V3(44B)
    描述符（`:650-690`），找 app 0x05/0x45/0x85。
  - V3 描述符里 `StoredSize/PKCDataOffset/IMEM*/DMEM*/SignatureCount/SignatureVersions` 全由 ROM
    内容决定（`:905-960`）；驱动把签名块从镜像里拷出（`:987`），运行时再把选中的 384B 签名和
    command buffer 拷进 DMEM（`kernel_gsp_frts_tu102.c:341-410`），最后
    `_kgspSetupPkcParams` 把 `hsSigDmemAddr/engineIdMask/ucodeId` 写进 BROM，由 **硬件 BROM 做 RSA3K
    PKC 校验**（`kernel_gsp_falcon_ga102.c:154-166`）。
  - **驱动本身不校验 vBIOS 的密码学签名**；BIT 头 8-bit 和是唯一完整性检查。镜像里的签名是给
    FWSEC falcon 的 BROM 用的，不是 vBIOS 的签名。
- 关键：这条路径在 GB202 上是**死代码**。
  - 615 `src/nvidia/generated/g_kernel_gsp_nvoc.c:1511-1530`：VF/Tegra → stub；TU/GA/AD →
    `kgspExtractVbiosFromRom_TU102`；**其余（含 GB202）→ `kgspExtractVbiosFromRom_395e98`**（`:1528`）。
  - `g_kernel_gsp_nvoc.h:2183-2185`：`_395e98` 直接 `return NV_ERR_NOT_SUPPORTED;`。
  - 580 树同一分派在 `src580p/src/nvidia/generated/g_kernel_gsp_nvoc.c:1283-1300`，同样落到 `_395e98`。
  - `kernel_gsp.c:5565` 调用 extract，`5592` 对 `NV_ERR_NOT_SUPPORTED` 走
    “Extracting VBIOS image from ROM is not supported”，之后 `pFwsecUcode` 保持 NULL。
- 因此：**GB202 Linux 驱动不读 vBIOS ROM、不解析 BIT、不执行 FWSEC**。`prom_gb202.bin` 里的
  BIT/FALCON_DATA 结构只有静态分析价值。
- 主机看到的 “Video BIOS: 98.02.2e.00.c9” 来自 **GSP-RM 控制调用**
  `NV2080_CTRL_CMD_BIOS_GET_INFO_V2`（`src/nvidia/arch/nvalloc/unix/src/osinit.c:580-611`，调用点
  `:744`），不是驱动读 ROM。`nv-procfs.c:147` 只是打印缓存值。
- 开放模块里没有 `pci_map_rom`/`pci_enable_rom`/ROM BAR mmap；唯一 ROM 访问就是上面这条死路径。
- 老路径即使跑起来，DMEM 也是非安全 DMA（`_FALCON_DMATRFCMD_SEC`：IMEM=1，DMEM=0，
  `kernel_gsp_falcon_ga102.c:229/247`；FRTS 路径同 `:352/365`）。DMEM 里的 interface 表/命令缓冲
  由 host 驱动 patch（`kernel_gsp_frts_tu102.c:250-330`）。这确实是一个“未签名 DMEM 喂安全引擎”
  的面，但对象是 FWSEC，不是 vBIOS；且 GB202 不跑它。

### 1.2 vBIOS vs GOP vs `.fwsignature_gb20x`

- `gsp_ga10x.bin` 的 `.fwsignature_gb20x` 是 **GSP-RM 镜像签名**（我们 178 文件台架已证：改它会
  0xb/0x1d），不是 vBIOS 签名。615 的文件重排为 `.fwsignature_gr10x` 新增、`.fwimage` 从
  595 的 0x4575000 (72.87MB) 缩到 0x19be000 (27.04MB)，`gsp_ga10x.bin` 总大小
  72,873,968→27,043,992 B；COT payload 结构 `kern_fsp_cot_payload.h` 580/595/615 完全相同。
- vBIOS ROM 的 EFI 镜像（dump 里 0x36e00 起，PCIR 10de:2b85 在 0x372e4；legacy 镜像 0x38000 起）
  是 **GOP/UEFI 驱动**，由系统固件在**主机 CPU** 上执行。它没有 GPU PL3 权限，也不能写 FEAT。
- legacy x86 VBIOS 调用只存在于非 UEFI、primary VGA、IOSpace 的路径（`unix_console.c:38-60`），
  UEFI 下直接 `NV_ERR_NOT_SUPPORTED`；即便执行也是 x86emu 在主机内核里跑，不是 GPU 固件。
- 结论：C42 把“GOP/vBIOS 镜像”“gsp 固件签名”“devinit 表”混在一起；Linux GB202 上三者都不构成
  主机→PL3 的输入。

### 1.3 devinit 在哪跑、PLM 何时锁

- GB202：`kern_fsp_gb202.c:61-62` 明确 “In GB202, Bootfsm triggers FSP execution out of chip reset.
  FSP writes 0xFF value in NV_THERM_I2CS_SCRATCH after completion of boot”；`:80` 说
  “FBFalcon training during devinit alone takes 2 seconds”。FSP 的 devinit 早于主机驱动，主机只
  轮询完成位（`kfspWaitForSecureBoot_GB202`，同文件 `:73-110`）。
- devinit 的 ucode 来自 ROM：`src/nvidia/arch/nvalloc/common/inc/rmifrif.h:35`
  “After running devinit using a PMU ucode image loaded from the ROM itself”。IFR/GC6 的
  `RM_IFR_GC6_CTX` 也在同一段注释（`:35-110`）。
- Hopper/Blackwell 引导流程（615 `kernel_gsp_gh100.c`）：
  - `kgspBootstrap_GH100`（`:934`）只做两件事：`kfspSendBootCommands_HAL`（发 COT，`:969-970`），
    或 SEC2/`_kgspBootstrapGspFmc_GH100`；**没有 FWSEC/FRTS 的 prepare/execute**。
  - `kgspTeardown_GH100`（`:1111`）只等 GSP halt；**没有 FWSEC-SB**。
  - `kgspPrepareForBootstrap_GH100`（`:876`）只准备 COT/FMC 参数。
  - `kernel_gsp.c:5553-5555` 那段“为了 FRTS 必须跑 VBIOS 提供的 FWSEC”的注释是**过时/误导**：
    GB202 的 `bPartitionedFmc=NV_TRUE`（`g_kernel_gsp_nvoc.c:467-477`），secure boot ucode 在
    partitioned FMC 里，不需要独立 FWSEC/Booter；extract 又直接 NOT_SUPPORTED。
  - GB202 的 `kgspGetFrtsSize` 走 TU102（1MB），但 GH100 prepare 不调用 FWSEC；FRTS 由 COT 的
    `frtsSysmemOffset/Size`、`frtsVidmemOffset/Size` 交给 FSP/FMC（`kern_fsp_gh100.c:1376-1474`）。
- 引导链（本地社区资料 `nv-uefi/docs/blackwell-gb20x-status.md:95-98`，与我们实测一致）：
  FSP(ROM,PL3) → GSP BootROM(ROM,PL3) → FMC(主机供、签名+加密、PL3) → GSP-RM(明文,PL2)。
  Blackwell **没有 SEC2 阶段**（同文件 `:22`、`:104-115`），所以 Ada/Ampere 的签名 booter
  栈溢出→ROP→写 PLM 的载具不存在。
- FEAT/PLM 实测值（本地社区 4 卡对照，`docs/blackwell-gb20x-status.md:19,48`；
  地址表 `docs/gate-inventory.md:133`）：
  - `FEAT_OVR_PLM@0x823804 = 0xfffffb8f`，写使能 nibble `[7:4]=8`（仅 PL3）；
    `SS0@0x82381c`、`SS1@0x823820`、`FEAT_READOUT_1@0x823818`。
  - 主机（PL0）/GSP-RM（PL2）写 SS0/SS1/PLM 全部静默丢弃（3/3 读回不变）。
  - `FUSE_SS_PLM@0x8200fc=0xfffffbff` 不是有效门；FLR 会把它复位成 `0x80842bcf`（等同
    `FEAT_OVR_PLM`），随后再锁回 `0xfffffbff`、FEAT PLM 锁回 `0xfffffb8f`
    （`docs/blackwell-gb20x-status.md:241-242`）。
  - 即：**只有 PL3 固件是 PLM 的写者**；FSP 在 chip reset 的 devinit/secure boot 里完成第一次
    锁定，FMC 在 boot/resume 里维护；主机和 GSP-RM 都不是写者。FLR 窗口里“PL2 可写”的说法
    没有 PL2 master 在跑（前人已记，`vm-lab.md` 晚4 补3/补4），requester model 仍未证。
- WPR 侧的同类门：`NV_PFB_PRI_MMU_WPR1/WPR2_ADDR_LO/HI__PRIV_LEVEL_MASK = 0x1FA7CC`
  （Hopper swref `dev_fb.h:34-49`），我们实测冷读 `0x8b8f`，写只对 PL3 放行；这是 WPR 防火墙，
  和 FEAT 的 PLM 不是同一个寄存器，但语义同构（nibble 使能）。
- GFW PLM 的驱动侧代码只是**观察者**：`kern_gpu_tu102.c:391-450` 在 GFW boot 完成前先检查
  `NV_PGC6_AON_SECURE_SCRATCH_GROUP_05_PRIV_LEVEL_MASK` 的 `READ_PROTECTION_LEVEL0`
  是否 enabled；`kernel_gsp_frts_tu102.c:527-543` 在 FWSEC-SB 后检查 “GFW PLM not lowered”。
  这证明固件确实有 PLM raise/lower 协议，但驱动不能改。

### 1.4 580/595/610/615 到底改了什么（与本问题相关）

- `kernel_gsp_vbios_tu102.c`、`kernel_gsp_fwsec.c`、`kernel_gsp_frts_tu102.c` 在 580/595/615
  **md5 完全相同**（`8c8b62ab…`、`ee2caa12…`、`9ceb862b…`）。vBIOS 读取/校验没有任何版本差异。
- 595 起新增 `kgspLoadAndExecuteHsBinary_GA102`（`kernel_gsp_falcon_ga102.c:311`）和 RPC
  `GSP_LOAD_EXEC_HS_BINARY=0x1027`（`rpc_global_enums.h:294`）；580 没有。GB202 分派到 GA102
  实现（`g_kernel_gsp_nvoc.c:2225`）。
- 610/615 新增 `WprMetaHopper`、`GSP_FMC_BOOT_PARAMS`（256B，`kernel_gsp_gh100.c` 内
  `ct_assert(sizeof==256)`）、`pSignatureMemdesc`、`bIcuEnabled/bScrubCbcSr`；615 把 FSP
  MCTP/NVDM 定义拆到公共头（`mctp_format.h`/`nvdm_format.h`）、FSP 最大消息 32KB。
- 610/615 的 `pSignatureMemdesc` 值得单独注意：驱动把签名放进独立 memdesc，并把
  `WprMeta->sysmemAddrOfSignature/sizeOfSignature` 指向它（610 树 `kernel_gsp_gh100.c:344-347`）。
  这正是前人“第二签名缓冲”在 610/615 驱动侧的落点，也意味着 615 的 WprMeta/签名行为不能直接
  套 580/595 的结论；做 FMC/签名实验时必须按 615 的 WprMeta 重新标定。
- `kern_fsp_gb202.c` 在 595→610/615 只有 CPER/event 日志重构；`kfspWaitForSecureBoot_GB202`
  的行为不变。
- COT payload（`kern_fsp_cot_payload.h`）580/595/615 逐字节相同；WprMeta 580/595 相同，615
  去掉了 heap free-list、把 padding 改成 `pagingConfig`（无新安全检查）。
- 结论：**没有任何“615 让 vBIOS 可加载”的驱动侧变化**。

### 1.5 C42 结论

- 按“驱动从主机 RAM 取改签 vBIOS，在 devinit 前加载”的原表述：**假**。GB202 驱动不读 vBIOS；
  devinit 是 FSP 在 chip reset 从 ROM 自己做；主机没有输入面；FEAT/PLM 在主机能跑之前已被 PL3
  固件锁定。
- 唯一未否证的变体：**改 SPI flash 里的 vBIOS/devinit 数据**。它需要：
  (a) 绕过 NVFlash/ERoT 的写保护/签名；(b) FSP 对 devinit 数据不做密码学校验；(c) devinit
  在 FEAT 锁之前执行且解释器允许写 0x823804/SS；(d) 有砖卡恢复手段。
  本地社区资料明确把“刷 VBIOS”列为已关（`blackwell-gb20x-status.md:184`：“VBIOS 签名；且 VBIOS
  里根本没有 FEAT 地址”），且 V6 GFW ucode 是签名+加密（vDesc bit2）。我们没有 flash 写原语，
  也不建议在租用卡上做。**概率 <2%，风险极高，不排在前面。**
- 如果“公开 loader”确实存在，它一定不是 Linux 615 开放模块里的代码路径。需要对方给出具体
  patch/tag；否则只能在 Windows 驱动/UEFI GOP/flash 工具三条里另找，而这三条都不改变
  “devinit 输入在 ROM、主机无面”的结论。

## 2. 新的平台通路（按“PL3 或直接 PLM 写”的概率排序）

以下每条给：机制+file:line；为什么没覆盖；台架实验；成本/风险；否证。

### 2.1 PCI PBI postbox（PCI config space → PMU 命令）【最优先新面】

- 机制：PBI 是 RM 与 PMU 的 postbox，位于 **PCI config space capability**（cap list，或旧卡的
  静态 0xB4）。寄存器：PBCI/PBLS/PBCC/COMMAND/DATAIN/DATAOUT/MUTEX
  （`src/nvidia/src/kernel/platform/chipset/pci_pbi.c:46-56`）。命令格式
  `PBI_SET_COMMAND_PARAMS(status,index,size,func,...)`；func 0 = GET_CAPABILITIES，
  func 11 = EXECUTE_ROUTINE（`rmpbicmdif.h:68-84`）。routine ID 0x80 GET_GID、0x81 GET_FEATURE
  是公共的；**0x00–0x7F 是芯片/板级私有 routine**，由 PMU 实现。驱动自己就用它读 UUID/feature
  （`osapi.c:342`、`osinit.c:2766`），说明 PBI 在量产卡上是活的。
- 为什么没覆盖：我们/前人只打 BAR0（FSP queue、SEC2、PMU MMIO），没碰 PCI config space 的
  PBI；社区资料也只把 config space 用于 FLR/PDI。PBI 的 EXECUTE_ROUTINE 是一个**主机可直接
  下发、PMU 执行**的通用 RPC，且带 4B data-in / 4B data-out 和 buffer index/size 字段。
- 台架实验（全部在 guest 内，root 写 `/sys/bus/pci/devices/0000:00:02.0/config` 或 `setpci`）：
  1) 读 0xB4 和 cap list（0x34 起）找 cap ID 0x09 + PBLS 0x14 + PBCC 0x01。没有 → 关闭。
  2) 有则写 MUTEX=0x15 (`PBI_CLIENT_DRIVER_PCIPBI_SHIM`，`rmpbicmdif.h:120-124`) 拿锁；
     发 GET_CAPABILITIES（func 0，size=1），读 DATAOUT。
  3) 发 EXECUTE_ROUTINE routine 0x80/0x81 验证读写通路。
  4) 扫 routine 0x00–0x7F 与 0x82–0xFF：buffer size=1、index=0、dataIn=0，记录 COMMAND 的
     status（SUCCESS/PENDING/INVALID_COMMAND/INVALID_ADDRESS/UNSPECIFIED_FAILURE）。
     对 SUCCESS 的 routine 读 DATAOUT，再用 dataIn=已知寄存器地址（0x0、0x1FA7CC、0x823804）
     做只读探测。
  5) 只有在读到已知寄存器值后，才试写无害 scratch；最后才试 FEAT_OVR_PLM（写 0xffffffff 或
     保留高位、把 [7:4] 改成 0xF）→ 读回 0x823804 → 写 SS0=0x88888888、SS1=0x8（判据）。
- 成本/风险：极低（config 读写，不需驱动，不需 GPU boot）；未知 routine 可能有副作用（reset/
  power/flash），所以先用 dataIn=0 扫、在 VM 里做、随时可 kill qemu。卡本身风险低。
- 否证：GB202 没有 PBI cap（或只有 DVSEC3 PDI，Rubin+ 才禁用 PBI，GB202 待测）；GET_CAPABILITIES
  无响应；除 0x80/0x81 外全部 INVALID_COMMAND；或 routine 只返回 UUID/feature。
- 概率（诚实估计）：**10–20%** 能找到一个“地址读/写”类 routine；若找到，直写 FEAT/SS 的概率再乘
  0.5。它不需要 PL3 代码，是本清单里性价比最高的。

### 2.2 FSP NVDM SMBPBI (0x18) 的 REGISTER_ACCESS / SCRATCH_WRITE

- 机制：FSP 的 EMEM 命令队列（BAR0 0x8F0000 块；`dev_fsp_pri.h:27` 的 scratch、
  `fsp-rpc-notes.md` 的 EMEMC/EMEMD/QUEUE 细节）接受任意 NVDM type；`NVDM_TYPE_SMBPBI=0x18`
  （`nvdm_format.h:52`），驱动在 RX 侧把 SMBPBI 当 command response 处理
  （`kern_fsp_gh100.c:467`）。SMBPBI 命令集里有 **SCRATCH_READ(0x0d)/SCRATCH_WRITE(0x0e)/
  REGISTER_ACCESS(0x11)/ACCESS_WP_MODE(0x17)**（`oob/smbpbi.h:69-79`）；REGISTER_ACCESS 的
  arg1 = READ/WRITE（`:142-143`），arg2 = 地址（宏 `NV_MSGBOX_CMD_REGISTER_READ/WRITE`，
  `:2351-2357`）。如果 FSP 把主机发来的 0x18 转给 PMU 的 SMBPBI server，PMU 就是写者，
  FEAT 的特权检查按 PMU 的 requester 级别判定，可能直接落盘。
- 为什么没覆盖：`fsp-rpc-notes.md` 只发过**空 payload** 的 0x18（无响应），没试过合法
  SMBPBI 命令、SET_MASTER_CAPS、GET_WP_MODE；前人/我们都没把 SMBPBI 当成 in-band 的 PMU 代理。
- 台架实验：用 fsp-rpc 的裸队列工具（guest 用户态 mmap BAR0），按驱动的 MCTP+NVDM 两 dword
  头（`kern_fsp.c:490-540`：MCTP `0x80000001|SEID<<16`，NVDM `0x10de7e|type<<24`）构造包；
  注意 RM 的 EMEM 通道大小硬编码 1KB（`kfspGetMaxSendPacketSize_GH100` 返回
  `FSP_EMEM_CHANNEL_RM_SIZE=1024`，`fsp_emem_channels.h`），包不要超过 1KB；
  payload 先做 4 种 framing 矩阵：`[cmd]`、`[taskId][cmd]`、`[taskId][cmdType][cmd]`、
  `[taskId][cmdType][error][cmd]`。先发 SMBPBI GET_CAP_DWORD(0)（opcode 0x01，arg1=index）、
  SET_MASTER_CAPS（0x0a，class GPU_REQ=0）、GET_WP_MODE（0x17 action GET），观察 MSGQ 是否
  回 0x15/0x18；再 GET_WP_MODE 的返回值判断写保护是否默认开。读通路成立后，才做
  REGISTER_READ(0x0/0x1FA7CC/0x823804)；写测试从无害 scratch 开始。
- 成本/风险：低-中；错误的寄存器写可能碰电源/热（限制地址即可）；PMU 可能进入错误态，VM 重启
  恢复。卡风险低-中。
- 否证：任何 framing 都无响应；FSP 只接受 SEID=特定值；WP mode 默认 enabled 且无法 disable；
  REGISTER_READ 返回 INVALID_ADDRESS/权限错误。
- 概率：**5–15%**。

### 2.3 HS binary 0x1027 宿主拦截（C44 具体化）

- 机制：GSP-RM（PL2）通过 GMCAPI `EXEC_HS_BINARY` 请求主机加载/执行 HS binary
  （`rpc_global_enums.h:294`；handler `kernel_gsp.c:549`；GB202 分派 GA102
  `g_kernel_gsp_nvoc.c:2225`）。主机的 `kgspLoadAndExecuteHsBinary_GA102`
  （`kernel_gsp_falcon_ga102.c:311-405`）会：等 GSP suspend → reset → 用 GSP 给的
  `imemPhysAddr/dmemPhysAddr` 从 FB DMA 到 GSP falcon 的 IMEM/DMEM（IMEM `_SEC=1`，DMEM
  `_SEC=0`，`:352/365`）→ 把 GSP 给的 `hsSigDmemAddr` 写进 BROM → start CPU。**主机驱动是我们
  的代码**，可以在 DMA 前替换 DMEM 的源地址/目标地址/大小（甚至签名落点），而 IMEM 仍必须过
  BROM 的 RSA3K。目标引擎是 GSP falcon 的 secure 模式（HS），比 GSP-RM 高。
- 为什么没覆盖：backlog C44 从未实测；580 没有这个 RPC；我们现在才有 595/615 源码和精确参数。
- 台架实验（先零成本观测）：在 `gmcapiLoadAndExecHsBinary` / `kgspLoadAndExecuteHsBinary_HAL`
  加 printk，记录每次 0x1027 的 `imemPhysAddr/dmemPhysAddr/ucodeImemPA/VA/Size/ucodeDmemPA/VA/
  Size/hsSigDmemAddr/engineIdMask/ucodeId`，覆盖 cold boot、suspend/resume、GC6、驱动重载。
  如果 GB202 从不发 0x1027 → 关闭（只可能在 PL2 补丁 GSP 后主动发）。
  如果发了：先原样放行记录 DMEM 内容；第二步把 DMEM 源换成 host 控制页（不改 IMEM），观察
  HS 引擎行为/错误码；第三步才是改 `ucodeDmemPA/Size`。
- 成本/风险：观测 1-2 小时；替换实验需要 VM 重启，GPU hang 风险中；卡安全。
- 否证：正常 boot/resume 从不发 0x1027；或 BROM 的 PKC 覆盖 IMEM+DMEM（DMEM 改动 → 签名失败）；
  或 HS 引擎只把 DMEM 当纯数据、不产生特权动作。
- 概率：**2–6%**（自然事件 ~20-30%，DMEM 不入签 ~60-70%，但“DMEM→PLM 写”还要看引擎语义）。

### 2.4 FSP 固件服务：FW_UPDATE(0x12)/ROMREAD(0x1A)/UEFI_RM(0x1C)/TNVL(0x1F)/GSP_COMM(0x21,0x23)

- 机制：`nvdm_format.h:44-60` 定义了这些 NVDM type；开放驱动只实现 COT/CAPS/PRC/CLOCK_BOOST/
  INFOROM/HULK 的收发，**没有发送 FW_UPDATE/ROMREAD/UEFI_RM/TNVL**，但 FSP 固件侧实现了它们
  （否则不会分配 type）。`fsp-rpc-notes.md` 用空 payload 探测：FW_UPDATE/ROMREAD/UEFI_RM/TNVL/
  SMBPBI 无响应；HULK 有响应；PRC 返回空。**没有试过合法 payload**。
- 价值：UEFI_RM 若是“让 FSP 跑 UEFI RM/加载一个 RM 镜像”的服务，就是 PL3 级代码加载；
  FW_UPDATE 若接受主机镜像（即使签名，也可能有调试/降级路径），是 FSP 自身代码更新；
  ROMREAD 可读 SPI/GFW（信息面）；TNVL 是 NVLink 信任配置（低价值）。
- 台架实验：先做**只读探测**，用结构化 payload（offset/size/版本/命令字）扫响应，观察 MSGQ
  和 FSP scratch；同时从 615/620 的闭源 `nv-kernel.o_binary` 和 vBIOS 的 UEFI GOP 里挖
  payload 结构（615 .o 有完整符号表；`nm -C` 可查；UEFI GOP 在 `prom_gb202.bin` 的 EFI 段）。
  **不要**发送看起来合法的 FW_UPDATE 头（可能开始擦写 flash）。
- 成本/风险：只读探测低；FW_UPDATE 真正写 flash 时不理解协议=砖卡风险高。
- 否证：所有合法 framing 都无响应/返回 NOT_SUPPORTED；只有 pre-boot 窗口接受；UEFI_RM 只服务
  UEFI GOP 且在 OS 阶段关闭。
- 概率：**2–8%**，但一旦成立收益高（UEFI_RM/FW_UPDATE 都可能是 PL3 代码面）。

### 2.5 OOBHUB / MNOC（主机→BMC 事件面）

- 机制：GB100 OOBHUB 在 BAR0 0x8A9E00 起：`RECEIVEMBOX`（主机→BMC）可写，`SENDMBOX`（BMC→GPU）
  是 `R--`（`dev_mnoc_pri_zb.h:46-53`）；PLM 在 `dev_oob_pri.h:31-51`，驱动检查
  `READ_PROTECTION/WRITE_PROTECTION/SOURCE_ENABLE` 后才会用（`kernel_oob_gb100.c:137-170`）。
  主机可以写 `RECEIVEMBOX`（`gpuMnocMboxSend_GB100`，`kern_gpu_gb100.c:1276-1320`），
  但 BMC→GPU 方向只读，不能直接冒充 BMC。
- 为什么没覆盖：我们只把 OOB 当日志/CPER 面；没试过用 OOBHUB 的 PLM/SOURCE_ENABLE 或
  “indirect CMS2 read”（`dev_oob_pri.h:53-54`）做文章。
- 台架实验：读 0x8A9F80 的 PLM（应在驱动启动后可读写）；试写 SENDMBOX（应无效/报错）；
  用 NSM event 发一条良性消息，观察 FSP/PMU 是否消费；试改 SOURCE_ENABLE/READ/WRITE_CONTROL
  看能否打开 SENDMBOX 写路径（预期不能，但便宜）。
- 成本/风险：低；OOB/PMU 混乱可能影响 boot，VM 重启。
- 否证：SENDMBOX 写被忽略；SOURCE_ENABLE 只能由固件改；无 PMU 反应。
- 概率：**1–4%**。

### 2.6 NV_THERM_I2CS_SCRATCH 欺骗 / 早发 COT 竞态

- 机制：GB202 的 FSP 在 boot 完成后把 `NV_THERM_I2CS_SCRATCH`（0xAD00BC）写成 0xFF
  （`dev_therm_addendum.h:27-30`；`kern_fsp_gb202.c:61-62`）；驱动轮询这个值来判定 GFW boot
  完成（`kfspWaitForSecureBoot_GB202`）。主机可以直接写这个寄存器（BAR0）。
- 想法：在 FSP 还在 devinit 时伪造成 0xFF，让驱动提前发 COT/FMC，可能命中 FSP 未初始化完的
  状态机（队列/内存布局/校验上下文），产生错误态或可控写。
- 为什么没覆盖：我们把 0xAD00BC 当只读状态；没试过主机写它来做时序攻击。
- 台架实验：guest 绑定 vfio 后在驱动加载前高频读 0xAD00BC 记录 FSP 真实完成时刻；另一轮在
  真实完成前写 0xFF，立刻 insmod/open 触发 COT；对比 COT 响应时间、FMC 错误码、WPR2 布局、
  dmesg。恢复靠 VM 重启。
- 成本/风险：低；boot 挂起/PCIe 掉卡风险中（我们已有过连续失败后 PCIe 楔死的先例）。
- 否证：驱动后续的 fuse check/target mask 检查失败，FSP 忽略早到的 COT；无状态差异。
- 概率：**1–3%**，但极便宜，可作为顺手实验。

### 2.7 GC6 / VBIOS workspace 注入（考虑后基本关闭）

- 机制：`rmifrif.h:35-110` 描述 GC6 exit 用 ROM 里的 PMU ucode 跑 devinit，并在 FB 顶部放
  `RM_IFR_GC6_CTX`；`kernel_gsp_gh100.c:388` 把 `vgaWorkspaceSize` 设为 128KB，
  `kernel_gsp_tu102.c:652-675` 把 VBIOS/VGA workspace 放在 FB 末尾并纳入 WPR 布局。
- 为什么看起来有戏：如果 FSP 在 GC6 exit 从 FB 的 VBIOS workspace 读 devinit 数据，而主机能写
  这块 FB，就能无 flash 地改 devinit 输入。
- 为什么基本关闭：该 workspace 在 **WPR2** 内；我们 L0 已证宿主 BAR0 PRAMIN 对 WPR2 整段
  read/write 全丢（`vm-lab.md` 2026-12-03 晚4）。GC6 在桌面 GB202 是否启用也未证。
- 台架实验（如果未来有 WPR 写原语）：读 `vgaWorkspaceOffset/Size`（WprMeta），在 GC6 enter 前
  用可证写原语改 workspace 里的 devinit 数据，GC6 exit 观察 FEAT/PLM。当前无写原语 → 不做。
- 否证：WPR2 防火墙；GC6 未启用；FSP 从 ROM 读 devinit 而不是 workspace。
- 概率：**<1%**（在拿到 WPR 写原语前）。

### 2.8 vBIOS flash / devinit（C42 残余）

- 机制：FSP 在 chip reset 从 SPI flash 读 GFW/V6 ucode 与 VBIOS 数据；V6 描述符
  （`prom_gb202.bin` 里 app 0x07/0x15/0x19/0x23/0x18/0x24，vDesc bit2 加密）是签名+加密的；
  `rmifrif.h:35` 说 devinit 用 ROM 里的 PMU ucode。理论上改 devinit 表可改 PL3 阶段的寄存器写。
- 为什么不做：需要 flash 写原语（NVFlash/ERoT；GB202 的 `kbifPreOsGlobalErotGrantRequest` 分派
  到 `ac1694` 空实现（返回 NV_OK、不发 grant 请求；AD102 才有真正实现，
  `g_kernel_bif_nvoc.c:1080-1091`、`g_kernel_bif_nvoc.h:1776-1778`）；VBIOS 有签名；V6 ucode
  加密；砖卡不可逆；租用卡不能冒险。
- 台架（如果一定要做，低风险前置）：先只读 dump + 结构分析（已有 `prom_gb202.bin`），确认
  devinit 表区域和解释器；用独立的同型号卡/可恢复板做 flash 实验，不在 <bench-host> 上做。
- 否证：FSP 校验 VBIOS/GFW 签名；devinit 表不在可写区；EFI/BRT 拒绝改签镜像。
- 概率：**<2%**；风险极高；不推荐。

### 2.9 ACPI/DSM、DVSEC3/PDI、FLR requester（弱/已关）

- ACPI：`nv-acpi.c` 的 `_DSM` 只服务 NVOP/JT/NVHG/MXM（背光、热、混合显卡策略），入参/出参是
  数据（`gpu.c:4295`、`disp_common_ctrl_acpi.c:484-582`），没有加载代码/写 PLM 的路径。ACPI 表
  在 guest 里可控，但只能喂数据。概率 ~0–1%，便宜否证（读 DSDT/DSM 调用日志）。
- DVSEC3 PDI：`nv_pci_read_gpu_pdi_from_dvsec`（`nv-pci.c:3168-3260`）只读 64-bit PDI；
  Rubin+ 用 PDI 替代 PBI，GB202 待测（见 2.1）。不是写面。
- FLR 窗口：本地社区资料 `blackwell-gb20x-status.md:241-242` 记录 FLR 把 FUSE_SS_PLM 复位到
  `0x80842bcf` 再锁回；前人测到 FLR 后 ~1.3s 掩码含 PL2+PL3，但窗口内没有 PL2 master
  （GSP 被 FLR 复位）。requester model（写权限按发起者还是按引擎）仍未证；若未来能在窗口内
  让某个 PL2 引擎（CE/GR）发起写，值得一试。当前无载体，概率 <1–2%。

## 3. 615 台架计划（C42 先否证；新面先只读）

### 3.1 包/tag/获取

- 目标栈：**615.78.08**。本地已有：
  - 源码 shallow clone：`/root/research/gb202/agents/feature-delta/src615`（`git describe` = 615.78.08）。
  - 驱动包：`/root/research/gb202/driver/NVIDIA-Linux-x86_64-615.78.08.run`
    （529,834,675 B；Makeself+zstd；`skip=1019`；payload zstd magic 在文件偏移 **0x27245**）。
  - 固件：`tail -c +$((0x27245+1)) <run> | zstd -dc | tar -x --occurrence firmware/gsp_ga10x.bin`
    → 27,043,992 B，ELF64 RISC-V；`.fwimage` 0x19BE000，新增 `.fwsignature_gr10x`/`cc_gr10x`。
- 备选 610.43.03：`/root/research/gb202/inputs/NVIDIA-kernel-module-source-610.43.03.tar.xz`；
  下载 URL 形如 `https://download.nvidia.com/XFree86/Linux-x86_64/610.43.03/NVIDIA-Linux-x86_64-610.43.03.run`
  （bench host 直连可用；us./cn. 会 403）。
- 620.73.04 本地也有（`driver620/`），可作差分。
- 注意：615 的 `gsp_ga10x.bin` 从 595 的 72.87MB 缩到 27.04MB；不要把 595 的固件塞进 615 栈
  做 vBIOS 结论（我们在 580/595 上的跨版本结论不能直接外推）。

### 3.2 Guest 栈

- 复用 `vm-lab.md` 的 VFIO VM（q35/KVM、无 SB、9p `hostnv`、hostfwd <vm-port>）。
- 615 源码经 9p 拷入 guest，`make modules`；`insmod` 未签名 nvidia.ko；`mknod` 后
  `open("/dev/nvidia0")` 触发 lazy init（`nv_start_device`）。
- 固件放 `/lib/firmware/nvidia/615.78.08/gsp_ga10x.bin`；驱动版本与用户态可分开（仅内核侧实验
  不需要 nvidia-smi 全功能）。

### 3.3 C42 否证实验（E0–E4）

- **E0（静态，已完成）**：615 分派 `g_kernel_gsp_nvoc.c:1528` → `_395e98`；
  `kernel_gsp_vbios_tu102.c`/`kernel_gsp_fwsec.c` 与 580/595 md5 相同；GH100 bootstrap 无 FWSEC；
  GB202 `bPartitionedFmc=TRUE`。这已经足以判 C42 为假。
- **E1（动态确认不读）**：在 `_395e98` stub 里加 printk（或 patch 成打印后返回），
  在 `kgspInitRm_IMPL` 的 extract 调用点加 printk。615 stock boot 的 dmesg 应出现
  “Extracting VBIOS image from ROM is not supported”，且 stub 打印**从不出现**（因为分派到它时
  只会在 extract 调用点进入，打印一次；重点是确认没有任何 ROM 读取/解析）。
- **E2（强制旧路径 + 编辑，证明无消费者）**：把 `kgspExtractVbiosFromRom__` 强制指到
  `kgspExtractVbiosFromRom_TU102`（改 generated dispatch 或加 harness 直接调用），
  从 `/lib/firmware` 或 module param 读一个 host 提供的 1MiB 镜像，做两处编辑：
  1) 无害 no-op：BIT BIOSDATA 的 OEM 字节（`prom_gb202.bin` 文件 0x38E94，base 0x38000 +
     token 0x42 ptr 0xE90 + 4）从 0xD4 改 0xD5；
  2) FWSEC IMEM 首字节（如果能在镜像里找到 app 0x85/0x45 的 desc；本 dump 的 FALCON_DATA
     表只有 V6 app 0x07/0x15/0x19/0x23/0x18/0x24，没有 FWSEC 项——这本身就是“旧解析器在
     GB202 ROM 上找不到 FWSEC”的证据）。
  预期：procfs 的 Video BIOS 仍是 GSP-RM 返回的 98.02.2e.00.*（不是我们改的值）；boot 不变；
  无 FWSEC 执行、无 FEAT 变化。**这就是 C42 的 falsification test。**
  注意：`prom_gb202.bin` 的 BIT BIOSDATA OEM 是 0xD4（版本 98.02.2e.00.d4），而 bench guest 之前
  记录的是 98.02.2e.00.c9，说明这份 dump 可能来自另一张卡/另一版 VBIOS。E2 前应在 bench 卡上
  用同样的 NV_PROM 0x300000 1MiB 读重新 dump，重新计算 BIT token 偏移（BIT 头在本 dump 为
  0x38DF0、token 0x42 数据在 0x38E90；换卡后可能不同）。
- **E3（只有在 E2 出现消费者时才做）**：把改过的 FWSEC 镜像喂给 FWSEC 执行路径（需要 host
  驱动 GSP reset；本地社区资料说 GB202 冷启动 `NV_PGSP_FALCON_RESET_PRIV_LEVEL_MASK`
  L0 读写位是清的，主机无法 reset 它需要的 GSP，`blackwell-gb20x-status.md:115`）。
  预期：要么根本进不去，要么 IMEM 改动被 BROM RSA3K 拒绝（0xb/签名错），DMEM 改动若被接受
  则观察 FWSEC 错误码/寄存器。C42 的“改签 vBIOS 能过”在此会被硬件签名直接否掉。
- **E4（devinit/PLM 时间线，只读）**：guest 绑定 vfio 后、驱动加载前开始，以 10ms 周期读：
  `0x823804/0x82381c/0x823820/0x823818`（FEAT）、`0x8200fc`（FUSE_SS_PLM）、
  `0x1FA7CC`（WPR PLM）、`0xAD00BC`（FSP boot complete）、`0x8F0320..0x8F032C`（FSP scratch）、
  `0x1FA824/0x1FA828`（WPR2 ADDR）、`0x1FA7CC`。记录 FSP 完成、COT、GSP boot、lockdown
  release、驱动 ready 各时刻的 FEAT 值。目的：证明 FEAT 在主机驱动能发 COT 之前就已经是
  `0xfffffb8f`，且主机写不进。
- **FLR 复测（可选）**：触发 FLR，10ms 采样 FEAT/FUSE_SS_PLM，验证 `0x80842bcf` 窗口和锁回
  时间；不要在该窗口做写（没有 PL2 master，写也丢）。

### 3.4 新平台实验（建议顺序，先只读）

1. **PBI config 扫描（2.1）**：30 分钟，不需驱动。先读 cap，再 GET_CAPABILITIES，再 routine
   0x80/0x81，最后 routine 扫描（dataIn=0）。
2. **FSP SMBPBI（2.2）**：1 小时。GET_CAP_DWORD/SET_MASTER_CAPS/GET_WP_MODE；只读
   REGISTER_READ 已知寄存器；不要写。
3. **FEAT/PLM 时间线（E4）**：1 小时，只读。
4. **HS binary 0x1027 出现率**：2 小时。插桩 host handler，跑 cold boot + suspend/resume +
   驱动重载，记录参数；不改行为。
5. **OOBHUB/therm scratch**：各 30 分钟，只读/良性写。
6. 只有在 1/2 的读通路成立后，才做定向写：无害 scratch → FEAT_OVR_PLM（0xffffffff 或
   `[7:4]=0xF`）→ SS0/SS1；每步读回，VM 可重启。

### 3.5 观测点/判据

- FEAT 解锁判据（社区）：`SS0==0x88888888 && SS1==0x8`；`FEAT_OVR_PLM` 的 `[7:4]` 从 8 变成
  包含 L0/L2。读回不变=没写进去。
- PLM 解锁判据：`0x1FA7CC` 的 write nibble 变化；WPR2 可写；`FUSE_SS_PLM` 不再锁回。
- dmesg：`Starting to boot GSP via FSP`、`Extracting VBIOS image from ROM is not supported`、
  FMC error code（PBUS scratch 0x37）、`GFW PLM not lowered`、Xid 120/119。
- FSP：`NV_THERM_I2CS_SCRATCH=0xFF`；`NV_PBUS_SW_SCRATCH_GSP_FMC_ERROR`；MSGQ 响应 type/status。
- PBI：COMMAND status、DATAOUT、MUTEX 归属。

### 3.6 成本/风险表

| 实验 | 时间 | 卡风险 | 恢复 |
|---|---|---|---|
| PBI 只读扫描 | 0.5h | 极低 | 无 |
| SMBPBI 只读 | 1h | 低 | VM 重启 |
| FEAT 时间线 | 1h | 无 | 无 |
| 0x1027 插桩 | 2h | 低 | VM 重启 |
| OOB/therm | 1h | 低-中 | VM/宿主重启 |
| 定向寄存器写 | 2h | 中（电源/热地址会伤卡） | VM/宿主重启；严格限制地址 |
| flash vBIOS | 数小时 | 极高（砖卡） | SPI 编程器/换板；不做 |

## 4. 关键 file:line 索引

- vBIOS 分派（615）：`agents/feature-delta/src615/src/nvidia/generated/g_kernel_gsp_nvoc.c:1511-1530`；
  stub `g_kernel_gsp_nvoc.h:2183-2185`；580 同 `src580p/src/nvidia/generated/g_kernel_gsp_nvoc.c:1283-1300`。
- extract 实现：`src/nvidia/src/kernel/gpu/gsp/arch/turing/kernel_gsp_vbios_tu102.c:442`（ERoT `:482`，
  PROM 读 `:59-85`）。
- FWSEC/BIT：`src/nvidia/src/kernel/gpu/gsp/kernel_gsp_fwsec.c:404-441`（BIT/8-bit 和）、
  `:905-1010`（V3 desc/签名拷贝）、`:1132-1150`（入口）。
- FRTS/GFW PLM：`src/nvidia/src/kernel/gpu/gsp/arch/turing/kernel_gsp_frts_tu102.c:463-543`、
  `:577-610`；`src/nvidia/src/kernel/gpu/arch/turing/kern_gpu_tu102.c:391-450`。
- FSP boot：`src/nvidia/src/kernel/gpu/fsp/arch/blackwell/kern_fsp_gb202.c:61-62,73-110`；
  `kern_fsp_gb100.c:334-335`；`rmifrif.h:35`。
- GH100 引导：`src/nvidia/src/kernel/gpu/gsp/arch/hopper/kernel_gsp_gh100.c:876,934-1000,1111`；
  `kernel_gsp.c:5553-5600,5613`；`g_kernel_gsp_nvoc.c:467-477`（bPartitionedFmc）。
- VBIOS version：`src/nvidia/arch/nvalloc/unix/src/osinit.c:580-611,744`；`nv-procfs.c:147`。
- HS binary：`src/nvidia/inc/kernel/vgpu/rpc_global_enums.h:294`；
  `src/nvidia/src/kernel/gpu/gsp/kernel_gsp.c:549`；
  `src/nvidia/src/kernel/gpu/gsp/arch/ampere/kernel_gsp_falcon_ga102.c:154-166,311-405`
  （SEC 352/365）。
- PBI：`src/nvidia/src/kernel/platform/chipset/pci_pbi.c:46-56,230-246,289-370`；
  `src/nvidia/arch/nvalloc/common/inc/rmpbicmdif.h:68-84,120-124`；
  `osapi.c:342`、`osinit.c:2766`。
- SMBPBI：`src/nvidia/arch/nvalloc/common/inc/nvdm_format.h:52`；
  `src/nvidia/arch/nvalloc/common/inc/oob/smbpbi.h:69-79,142-143,2342-2357`；
  `src/nvidia/src/kernel/gpu/fsp/arch/hopper/kern_fsp_gh100.c:467`；
  `src/common/inc/swref/published/blackwell/gb202/dev_fsp_pri.h:27`。
- FSP 服务类型：`nvdm_format.h:44-60`；FSP 队列细节 `fsp-rpc-notes.md`。
- OOB：`src/common/inc/swref/published/blackwell/gb100/dev_oob_pri.h:27-51`；
  `dev_mnoc_pri_zb.h:46-53`；`src/nvidia/src/kernel/gpu/oob/arch/blackwell/kernel_oob_gb100.c:117-170`；
  `kern_gpu_gb100.c:1276-1320`。
- therm：`src/common/inc/swref/published/blackwell/gb202/dev_therm_addendum.h:27-30`。
- FEAT/PLM 实测：`nv-uefi/docs/blackwell-gb20x-status.md:19,22,48,95-98,115,184,241-242`；
  `nv-uefi/docs/gate-inventory.md:133,145`；`vm-lab.md`（L0/WPR2/FLR 各节）。
- 615 包：`/root/research/gb202/driver/NVIDIA-Linux-x86_64-615.78.08.run`（payload 0x27245）；
  源码 `/root/research/gb202/agents/feature-delta/src615`。

## 5. 诚实概率与建议

| 通路 | 到 PL3 代码 | 到直接 PLM 写 | 成本 | 建议 |
|---|---|---|---|---|
| PCI PBI routine | 低 | **中（10–20%）** | 极低 | 立刻做只读扫描 |
| FSP SMBPBI 0x18 | 低 | **中（5–15%）** | 低 | 立刻做只读 GET_CAP/WP_MODE |
| HS 0x1027 宿主拦截 | 中（2–6%） | 低-中 | 中 | 先插桩确认是否出现 |
| FSP FW_UPDATE/UEFI_RM | 低-中（2–8%） | 低 | 中-高 | 只读探测；不碰 FW_UPDATE 写 |
| OOBHUB/MNOC | 低 | 低（1–4%） | 低 | 顺手 |
| therm scratch 竞态 | 低 | 低（1–3%） | 低 | 顺手 |
| flash vBIOS/devinit | 低（<2%） | 低 | 极高 | 不在租用卡上做 |
| ACPI/PDI/FLR | ~0 | ~0–2% | 低 | 只读确认即可 |

总体判断：C42 作为“Linux 615 主机 RAM 改签 vBIOS→devinit→PLM”的故事不成立；真正还没被我们
碰过、且成本最低的，是 **PCI config space 的 PBI** 和 **FSP 的 SMBPBI in-band 代理**。两者都不
需要先拿 PL3，只要 PMU 愿意替主机写寄存器，就能直接摸 `0x823804/0x82381c/0x823820`。如果这两条
都只返回 UUID/feature 或直接拒绝，那么 Blackwell 的 PL3 门仍然只能回到 FMC（签名+加密）或
HS binary（需要 GSP 主动发起）这两条硬路上。
