# VFIO 直通 VM 实验台（2026-12-03）

目的：宿主 SB 开着、kexec 关不掉 lockdown/模块签名强制（`efi=no`、`lockdown=none`、boot_params 均无效；
BPF `override()` 又因目标函数不在 error_injection 白名单而 EINVAL）。改用 VM 直通：guest 无 SB，
模块签名自然不强制，实验崩了只死 VM，宿主与卡都不受影响。

## 宿主侧

- 平台 AMD（svm/AMD-Vi），GPU 独占 IOMMU group 13（仅 01:00.0 VGA + 01:00.1 audio）。
- `/root/nv/stop_gpu.sh` 停 gdm/驱动；`modprobe vfio-pci`；解绑 01:00.1 的 snd_hda_intel；
  `new_id 10de 2b85` / `10de 22e8` 绑定 vfio-pci（两设备 driver 链接已指向 vfio-pci）。
- 镜像 `/root/vm/noble.img`（noble cloud qcow2），overlay `/root/vm/disk.qcow2`（60G，backing）。
- cloud-init：`ubuntu` 用户 + `<vm-key>` 公钥；seed `/root/vm/seed.iso`。
- 启动（无显示、串口落盘、hostfwd <vm-port>→22、9p 共享 `/root/nv` 为 `hostnv`）：
  `qemu-system-x86_64 -machine q35,accel=kvm -cpu host -m 16G -smp 8 -drive disk.qcow2 ...
   -device vfio-pci,host=0000:01:00.0 -device vfio-pci,host=0000:01:00.1 ... -daemonize`。
- 固件 173.02 已暂存 `/root/nv/fw173`（9p 可见）。
- **宿主 kexec 会杀掉构建进程**，构建在跑时不要跳。

## Guest（6.8.0-147-generic，lockdown=none）

- 入口：`ssh -i <vm-key> -p <vm-port> ubuntu@127.0.0.1`（在宿主上）。
- `insmod` 未签名 nvidia.ko 成功，仅 taint（"module verification failed ... tainting"）。
- 设备节点 udev 不建，手工：`mknod /dev/nvidia0 c 195 0`、`mknod /dev/nvidiactl c 195 255`。
- 源在 `/root/src580`（9p 拷入），`make modules` 通过；固件在 `/lib/firmware/nvidia/580.173.02`
  （模块版本 173.02）。
- 触发 GPU/FSP boot：任意进程 `open("/dev/nvidia0")`（`/tmp/o` 小程序，sleep 保持）。
  实测走完 BF16 注入 dump + COT 发送 + `kbifInitLtr_GB202`，`/proc/driver/nvidia/gpus/0000:00:02.0` 出现。
- 依赖模块：`ecdh_generic`、`ecc` 需先 modprobe。

## 注意

- 硬件实验前先 `rmmod nvidia`；VM 重启（`kill` qemu → 重开）代价远低于宿主重启。
- 宿主原厂模块/文件未动；宿主 build 完成后如需宿主侧实验再 kexec（bImage 由 build 产出）。
- 卡在 guest 内为 00:02.0 / 00:03.0，BAR 行为与裸机一致（实测 FSP 路径）。

## 下一步

1. 等价校准：guest 内跑已知 tamper（如 SIG off=0x14）确认 0xb。
2. 第二签名缓冲：改 `kgspCreateSignatureMemdesc` 分配独立/异尺寸缓冲、段放偏移处，
   把 WprMeta 的签名地址指过去，观察边界行为。
3. `0x836` 边界扫描；4. TOCTOU 竞态（kthread 定时翻转 vs FSP 读取）。

## 第二签名缓冲（结果）

Harness `BF16_SIGBUF`：1 = 分配 +0x2000、段放 +0x1000、WprMeta 指针同步 +0x1000；
2 = 分配 +0x1000、段顶到分配末尾（前垫 0x1000）。
- SIGBUF=1 + 0x14 翻转 → `0xb`（不是 marker 错 `0xa97`）：FMC 在新地址解析。
- SIGBUF=2 原始数据 → 干净启动；SIGBUF=2 + 翻转 → `0xb`。
结论：签名指针、分配大小与段位置全由 host 决定，无附加边界假设。

## TOCTOU 状态（2026-12-03 深夜：已命中）

机制：populate 时起 kthread 翻转 `pGspRmBootUcodeMemdesc`（或后续 `pGspFw->pImageData`），
三种锚：0 = `monitorCodeOffset`（代码入口）、1 = `镜像尾 size-4`、4 = `pImageData + 绝对偏移`
（`BF16_RACE_CDELTA`，迭代数 `BF16_RACE_ITERS`）。`IS_ERR` 阈值写成 `0xfffff000` 会让线程
从不被唤醒；须 `0xfffffffffffff000`。

结果：
- 0x100 在鉴权范围（连续翻转能出 `0xb`）。
- 单翻延时扫描（COT 后 µs）：0–135,000 全 `0xb`；140,000 起干净；**138,000 已干净**
  （另一遍 137,500 干净）→ 窗口 135–140ms，抖动 ±0.5–1ms。
- 入口点（0xf200）单翻 138/140ms 均干净：入口字节在哈希后已被拷走，单翻打不中。
- 尾部连续翻转：混出 `0xb` 与干净，**无非 0xb 异常特征**（尾部疑为数据/填充）。
- 图像 8MB 点 + 400ms 连续翻转：干净——多半是线程太短（图像哈希未开始），未定论。
- FSP scratch（`GROUP_2` 0..3）是死值（`0x9f/0/0/0xa` 全程不变），不能作阶段锚。

结论：竞态机制成立，但 bootloader 窗口是 ms 级且拷贝/哈希可能重叠，单翻命中率不可靠；
尚无“鉴权通过但执行被改”的证据。镜像尺度（73MB）是否给出秒级窗口取决于 FMC 的
哈希/拷贝顺序，待 10s 连续翻转验证（出现 `0xb` 即证明重叠）。

下一步：1) 8MB 点 10s 翻转 ×4，确认窗口；2) 若重叠，把 payload 换成 bootloader 代码
（PL3，可直接写 FEAT_OVR_PLM 后继续启动）；3) 若仍无，改用 FSP 队列 HEAD/TAIL 做事件锚。

### 2026-12-04 突破：radix3 镜像 TOCTOU 命中

- 台架修正：ANCHOR=5 直接映射 `pGspUCodeRadix3Descriptor` 的数据区（off = memdesc
  大小 − imageSize + CDELTA）；读回 `f6 03 93 85` 与文件逐字节一致。`BF16_RACE_PRECOT`
  提供主线程在 `kfspSendBootCommands` 前翻转的路径。
- 度量修正：`res=[]` 不等于干净，必须数 dmesg 的 `0xb`；失败必为 4 次重试且无
  `kbifInitLtr`。
- 发现残留污染：固件曾在镜像 0x200000 带一个未还原的静态翻转（sha256 与 `.orig`
  不符）；此前全部 anchor5 批次都在脏文件上跑，作废。还原后 stock 干净启动。
- 干净文件、镜像 36MB（`dataOffset+0x2400000`）单翻：
  - 60 ms → `0xb`×4（错误恒在 COT+276 ms 才报）；
  - 170 / 220 / 255 ms → 干净启动（`0b=0`、`kbifInitLtr=1`）。
- 解读：该字节的散列读取点约在 COT+136 ms（60<136 被抓、170>136 放行）；FMC 到
  +155.8 ms 才 boot；错误恒在 +276 ms = 整镜像散列完成，说明哈希**不逐字节中止**。
- 结论：**哈希已放行、内存值已被改**的第一个 TOCTOU 命中成立。
- 未决：36MB 位于加密 `rm.bindata`，该字节是否被执行未证。执行证明计划：改
  `rm.elf` 明文代码或日志串，在翻转后（>200 ms）触发；对照 stock 同偏移。

### 2026-12-04 执行面判定：radix3 只是校验输入

后续判别（全部干净、`0b=0`、`kbifInitLtr=1`、GPU 可用）：
- rm.elf 真正代码段（ELF@0x1a1000，PF_X 0xe83000）稠密扫 65536 B（每 256B 翻 1）
  在 158 ms / 120 ms 持有 → 干净。
- bootstrap 最前 4KB 每 4B 翻 1（1024 点）持有 → 仍只报普通 `0xb`×4，无挂起/异码。
- COT 前 16 ms 在 populate 内翻、COT 后 8 ms 撤回（入口带 1024×0x40，带
  `clflush`+`mfence`）→ 干净；同结构在 15–16MB 带 0/4–8 ms 与 0/60 ms → 干净。
- manifest 模块名 `kernel_gb20x.elf` 的 `k` 翻转 → 干净。
- ELF `e_entry` 首字节翻转（120 ms，已过哈希 ~0.01 ms）→ 干净。
- 线程/字段/COT 处 memdesc 指针一致（`d==field==raceD`），读回与文件逐字节一致。

结论：**radix3 缓冲只是 FSP/FMC 的鉴权输入**。执行（含 manifest 解析、ELF 入口）
用的是另一份更早的拷贝；宿主可达的翻转（最早也只能到 populate/prepare）落在拷贝
之后，所以 TOCTOU 能过鉴权、却不能改运行镜像。命中是“校验层”的，不是“执行层”的。
可行后续：找那份拷贝的落点/时序（WPR 内，宿主不可直接写）；或转向 resume 路径
（SR 的 radix3 由宿主建、GSP 消费，06 组已证明文可读）；或用 FSP 明文帧字段竞态。

### 2026-12-03 FMC 容器竞态：时序、阶段与脏状态

转向 `pGspFmcMemdesc`（FSP 认证+解密、真正导致 PL3 执行的容器；`kfspSetupGspImages`
逐字节写入绑定数据，COT 携带 `gspFmcSysmemOffset`）。容器格式：magic `03 04 48 00`，
bodySize@0x04=0x34a00，codeSize@0x0C=0x25800，dataSize@0x14=0xE800；riscv 描述符
`monitorCodeOffset=0xf200`、`manifestOffset=0`（`kgspPopulateWprMeta` 打印证实）。
WprMeta 把 code/data/manifest 偏移交给 FSP 自行 DMA。

线程锚点 7 + 可选 FAST（COT 前预翻）+ 线程延时翻/回滚，实测（COST≈42 ms 分两段）：

- 第一段：顺序哈希（SHA 类），0x100 边界 33.5–35 ms、0x1000 边界 30.5–36.6、
  0xf200 边界 36.0–36.4、0x1a000 边界 ~38；速率 ~20–26 KB/ms。错误 `0x33`
  恒在 +42.1 ms（=哈希尽头）报出。
- 翻转 < 哈希(X)：`0x33`。
- 有一段时间里翻转在 (哈希(X), ~第二遍(X)) 会报 **`0x177`，且响应恒拖到 +85.0 ms**
  （0xf200@40.5/41.5/45.6、0x1a000@50.5、尾部 0x349c0@60 均如此；第二遍约
  42→85 ms、~5 MB/s，慢 4 倍，像逐字节软件解密/校验）。
- 翻转 > 第二遍(X)：干净启动 + `kbifInitLtr`（执行的是原始明文）——0x1a000@70、
  0xf200@第 42 ms 等在宿主重启后又都是这种结果，响应 ~43.3 ms。

**脏状态/不完全复位疑点（未定）**：+85/`0x177` 只在长时间连续跑（多轮 0x33 后）
的时段出现；宿主重启后同样的 41.5/50 ms 全部变干净（响应 43 ms），单纯用一次
0x33 打脏再重启未能复现，且脏期中也有偶发干净反例（首次 40.0）——非必现。
待定：该第二段是 FSP 的重试/慢路径，还是阈值性的额外校验。

基础设施工况：连续多轮失败后卡再次在 PCIe 层卡死（cfg 全 F、header 7f），端点
(/reset) 与根口(00:01.1)复位均无效，宿主重启恢复；重绑 vfio、解绑 snd_hda_intel
后用原命令行重启 qemu（本次 guest 内 PCI 地址变为 00:02.0/00:03.0）。为量成功
路径耗时，在 send 前后加了 `SEND_ENTER/SEND_DONE` 打印（干净时恒 +43.3 ms 返回 0）。

下一步：1) 在可复现的脏状态下扫描"哈希边界+第二遍"之间的干净+崩溃窗口；
2) 判定 `0x177` 是全局校验（清单/AEAD）还是 PL3 崩溃（用无害字节/填充区）；
3) 并行查 QuixiAI/nvdriver 等仓是否有容器清单/密钥/解密材料。

### 2026-12-03 SR 恢复面（前人 C01）：状态无完整性、代码区被消费

按 `IDEAS.md` C01 / `experiments/06` 的既有设计推进（前人只做了存控件与零块统计，未做
零页位测试）：

- `gpu_suspend.c` 在 `kgspUnloadRm` 成功后挂钩，映射 `pSRRadix3Descriptor` 的数据区；
  第一次在第一个全零页翻 1 bit（dataOff+页+0x200）→ 恢复 COT 成功、LTR、GPU 存活，
  **保存状态没有完整性校验（仅机密性）**。前人第一个停止条件达成。
- 40,000 页连续涂抹（前 156 MiB）→ 恢复 `gpuPowerManagementResume: GSP boot failed at
  resume (bootMode 0x1): 0x55`，证明状态会被消费。
- 用 `gspFwOffset = frtsOffset − sizeOfBootloader − sizeOfRadix3Elf` 求 ELF 物理址：
  meta 在 suspend 时给出 `nonWprHeap=0x7e70f0000+0x230000`、`frts=0x7f4200000`、
  `sizeOfBootloader=0x35000`、`sizeOfRadix3Elf=0x477f000`（内部 WPR 布局字段
  wprStart/heap/elf/bin/end 为 0）。按 `stateOffset = dataOff + elfPA + (va−0x1000000) −
  stateBase` 只涂代码段 3,533 页 → 同样 `0x55`，映射模型成立。
- 结论：**存在"宿主可控写入 + PL3 特权恢复"通道**；对 GSP-RM（明文来自固件文件）可做
  已知明文 XOR 写任意代码（PL2）；对 FMC/PL3 区需其明文才能编写指定指令。

卡点与尝试：要把 WPR dump 出来拿 FMC 明文。
- 采用前人未测的 COT 下移组合：`BF16_COT_VARY=2, VALUE=0x40000000`（frtsV 下移 1 GiB
  到 0x7b5e00000，nonWpr 到 0x7a8e20000），启动正常（LTR），布局公式与前人一致
  （frts = FB_end − COT − 0xA200000）。
- guest 内 BAR1（`/sys/.../resource1` mmap）读 0x300000（vBIOS ROM 控制）与全部目标
  偏移均为 0：静态窗口未生效。源码强制 `staticBar1ForceType=ENABLE`
  （`kbusInitRegistryOverrides`，已打印 "kbusConstruct ran type=1"）后控制点仍为 0——
  该 VM 下 BAR1 不是 FB 直通（VAS 语义）。
- 备选：BAR0 PRAMIN（0x700000，窗口寄存器 0x10FD40）在前人 boot 期读 WPR 得
  `0xbad0ac00`；需在**启动完成后**对迁移后的地址复测（防火墙是否随 WPR 走）。
- 另一备选：在 fw 文件侧获知 FMC 明文（容器解密不可得时），或改 GSP-RM 为执行载体。

工具：`/root/bar1.c`（guest）逐偏移 mmap 读 resource1；宿主/guest 均正常，未再发生 PCIe 楔死。

### 2026-12-04 凌晨（实际 12-03 夜）：WPR 宿主直触关门 + CVE 确认 + C28 端口捕获

**宿主直触 WPR 彻底关门**（补完 173 行的 post-boot 复测）：
- post-boot 下 BAR0 PRAMIN 对 WPR2 区间 `[0x7a8f20000,0x7b6520000)` 读写全丢：读 `0xbad0ac00`，
  写不落（bin 页/入口页写入后仍回 sentinel；同窗非 WPR 页 0x55 留存，控制正常）。
- `WPR2_LO(0x1FA824)/HI(0x1FA828)` 写不锁存；PLM 0x1FA7CC=`0x8b8f`（写掩码 0x8=PL3 独有）。
  结论：COT 静态窗口/`staticBar1ForceType` 在 VM 内无效（VAS），宿主侧无 WPR 面，唯一写通道是 SR 状态。

**CVE-2026-47602：本机分支 580.173.02 确认在受影响侧。**
- ZDI-26-1107 / ZDI-CAN-31492：RM 把用户值当内核指针解引用（`osCreateMemFromOsDescriptor` 的
  OS_PAGE_ARRAY 路径 → `nv_register_user_pages` 里 `user_pages=*priv_data; page_to_phys(user_pages[i])`）。
- 修复：`mem_mgr/os_desc_mem.c` 增加 “OS_PAGE_ARRAY 必须来自 Unix escape 层、paramLocation 必须
  KERNEL” 拒绝；并在成功后清空 `descriptor`。本地源对差：173.02 无、178.04 起有；595.84 无、
  595.99.02/610.57.04/615.71.09 有（与“595.91.07 带修复”的公开说法一致，落点确在 595.84–595.99 之间）。
- 可达面：`NVOS32_FUNCTION_ALLOC_OS_DESCRIPTOR`（deprecated vidheapctrl）让用户直传 descriptorType/
  descriptor。效果为任意 guest 物理页映射（page_to_phys 语义）。属读/DoS 原语（CVSS C:H/I:N），
  对 PL3 不是直接执行面，记为备选。

**C28 端口捕获（冷启动，只读）：未拿到明文，但把端口行为与干扰窗口测清。**
- 采集器：guest `/root/nv/capg.c`（3 寄存器模式、TSC、延迟/驻留/周期可选）。BAR0 16 MiB 只读 mmap。
- 干扰：SEC2 DMEM `0x8401c0/c4` 在 **FSP 处理 COT 的窗口**内读会破坏 RPC——COT 在途时单发读回
  `0xffff`、WPR2 变脏；同一读放在引导前（0–420 ms，5 ms 周期）或 FMC 窗口（0.75–1.6 s）均干净。
  scratch `0xad00bc` 单独读全程安全。
- 内容：三个端口族（SEC2 DMEM、FSP ch0 `0x8f0ac0`、GSP EMEM `0x110ac0`）采到的都是**同一路
  固件自维护值**：每 ~15 ms 一循环 [reset `0xbadf4100`、0、0、递增计数器（~1.4 GHz）、小相位计数]；
  与 FMC 执行无关联，未见代码/明文。FSP core EMEM 通道（8 字）全程静止（=PLM 写死、只有固件选中的字）。
- 空结果登记：C28 对“直接读明文”为负；价值是拿到了“DMEM 只在 FSP COT 窗口有毒”的时序约束，
  以及端口内容=心跳计数器的结论。工具与脚本留在 host `/root/nv/`（capg.c/capy.sh/ok.c）。

**流程坑（重要）**：guest `/tmp` 重启即失；持久件放 host 9p 共享 `/root/nv`（guest 内 mount_tag hostnv，
需手动 mount）。宿主杀 qemu 前必须 guest 内 `sync`。

## 2026-12-03 SR 状态面：全密文与整态校验信号

**结论先行**：SR 状态的每一个数据面都是**位置相关密文**；目前任何密文改动（哪怕 2 个数据字节）
都会让 resume 在 SEND_DONE 后 ~104 ms 以 FMC 0xa8 失败；无改动时 resume 正常（PM exit 在
~650 ms）。这强烈指向“FMC 在跳转前校验整态（密文或明文摘要）”，或所有改动都让 GSP 在 100 ms
看门狗内崩溃。破解模式/摘要前，单纯改密文没有收益。

**结构（本机 580.173.02 核实）**
- `GspFwSRMeta`（256 B）：`magic 0x8a3bb9e6c6c39d93 / rev 2 / radix3 物理地址 / 状态大小 /
  internal[32] (0x20..0x9F) / flags / subrevision / padding[22]`。驱动只填 magic/rev/addr/size/flags(0)；
  `internal[]` 在 save 时由 secure ucode 填写，逐 save 随机。
- internal 语义：`internal[16..19]` = 跨度 VA（0x7a8f20000）与大小（0xcfe0000，端=frtsEnd）；
  `internal[30..31]` = 1/0x791c000；`padding[0]` = 0x155c000；其余为随机（疑为密钥/摘要/种子）。
- 状态跨度 `[0x7a8f20000, 0x7b5f00000)`，53216 槽；`dataOff=0x6a000`；叶表在描述符 `+0x2000`，
  每槽 8 B，槽→物理页**散列**（52 个 4 MiB 段为主）。槽 0xCE00.. 的“数据”就是 filler 页里的
  叶表尾部；把 meta 复制进 filler 会破坏 32 个叶项 → FMC 报 0x2（叶项必须是页对齐 PA）。
- 描述符基址 = `*(u64*)va - 0x1000`；resume 结束由驱动释放，`pSRRadix3Descriptor=NULL` 可泄漏
  （resume 仍成功，mode 36 已证）。

**密文性质（旧 corpus 109 全域零页 + 新 corpus 证实）**
- 零明文页在状态里是**满密文**（nz≈4078/4096），109/109 零页密文互异，无任何 16 B 块重复
  （除 meta 覆写造成的整页零）；非零块重复 0。⇒ 不是 ECB，也不是按明文零跳写。
- 位置相关：同页内容换槽后按槽密钥解密即错。

**密钥/模式搜索（负结果登记）**
- 以 `internal[0..15]`（64 B，形如 AES-256-XTS 键对）为键、`internal` 各 16/32 B 切片为键对，
  对已知明文页（ELF 头页，槽 q-0xA98；及其 +0x902 入口页）做 T0 = D_k1(C0)⊕P0 检索：
  tweak 覆盖 0..1 MiB 小整数、槽/VA/PA/扇区号(>>9,>>12)、缓冲区物理/逻辑偏移、meta 全窗口
  （既试 E_k2(window) 也试直接窗口做 IV）——**全部 0 命中**。XTS 实现已用 P1619 向量校验。
- CBC 前驱块补丁（mode 31：改 C(0x8F0)⊕delta 使块 0x900 明文可控为 `c.j .`）→ 仍 0xa8@104 ms。
- stream 补偿（mode 27/30）历史结果同为 0xa8。三种局部可控模型都未获执行证据。
- 整态密文摘要假设：对 213 MB 全密文（按槽序）算 sha1/sha256/sha384/sha512/sha3/blake2b 与
  internal 各段比对——0 命中（可能为 keyed MAC 或明文摘要）。

**流程/工具**
- 宿主读取 guest RAM：`/proc/<qemu-pid>/maps` 里 16 GiB `rw-p` anon 映射即 RAM 基址；PA<0x80000000
  直接用、否则减 0x80000000 即 /proc/pid/mem 文件偏移。上一次的基址随 qemu 重启用失效。
- 失败 resume 后 guest 会在 ~1 min 内卡死（nvidia mmuWalk 风暴），需重启 VM；成功 resume 则正常。
- 每次实验顺序：重启 guest → 构建 → insmod/载板 → suspend → 从宿主 serial.log 取时间戳/结果 →
  立即读 RAM → 重启。宿主杀 qemu 前 guest 内先 `sync`。
- 新增宿主工具：`/root/srstate/`（dump.py 全槽密文 corpus、xts.py 校验、sweep/t0/t1.py 键检索、
  zchk*.py 零页比对）；corpus 在 `state.bin/leafs.bin/meta*.bin`。

**删掉的错误结论**：mode 34/35/37 的 0x2 不是“泄漏破坏”，而是 meta 覆写 filler 页破坏叶项
（对齐校验）；泄漏本身无害（mode 36 成功）。

## 2026-12-03 续：错误码 oracle、内部字段语义、DMEM/IMEM 读取

**对上一节的修正与新增**
- `pSRRadix3Descriptor=NULL` 不会让 resume 失败：mode 36 完整成功（PM exit 正常、guest 可继续用）。
  之前 0x2 是“把 meta 复制进 filler 页”破坏了 32 个叶项（槽 0xCE00..0xCE1F）→ FMC 只做
  **叶项页对齐校验**（0x2），与泄漏无关。filler 页既是叶表尾部又是这些槽的“数据”。
- 成功 resume 约 650 ms（SEND_DONE→PM exit）；任何密文改动 → FMC 0xa8 @ ~104 ms。
- 新增 FMC 错误 oracle（在 suspend hook 里改 meta 的 `internal[]`，明文、直接可写）：
  - 清零 internal[0..15]（0x20..0x5F）→ **0xa6 @ ~1-2 ms**
  - 清零 internal[20..31]（0x70..0x9F）→ 0xa6
  - 清零 0xA8..0xC7（padding 区）→ 0xa6
  ⇒ 整个 internal+pad 区都是 secure ucode 的受保护数据（疑为**包裹密钥 + 摘要/MAC**，
  且被校验），逐 save 随机。清零任一段都在碰状态之前就被拒。

**密文模式的新负结果（全部以“入口块 C”对已知明文做校验）**
- XTS(α^0x90)/XEX/stream 三类构造，键 = internal 各 16/32B 切片、sha256/384/512/md5(切片)；
  tweak/计数器 = 槽号/VA/PA/扇区号(>>9,>>12)/缓冲区偏移/meta 全窗口/随机窗口 —— 全 0。
- **不依赖密码学知识的执行探针**：把入口块改写为一个写标记的桩（`lui t2,0xCAFE1; auipc; sw`
  或经 sp 的 `sd`），分别按 CBC-前驱块补丁（mode 40/50）与 stream XOR（mode 44/51）实施；
  成功后全 16 GB 扫描 8 字节标记 `3713fecaffffffff` —— **三次均 0 命中**（另做 baseline 扫 0）。
  ⇒ CBC 前驱与位置流两种“可局部修改”模型都不成立（或存在只认正确密文+摘要的检查）。
- 推断：FMC 先解包/校验 internal（0xa6），再解密并**校验状态**（0xa8@104 ms 疑似解密+摘要时间）；
  internal[0..15] 恰好 64B（SHA-512 尺寸），疑为明文状态摘要。若能得密钥，可自行重算摘要并
  写回 meta（meta 明文可写），摘要不是额外障碍。

**resume 侧观测**
- SEC2 DMEM 在 suspend 侧读是 0xbadf/常数（引擎关）；在 resume 侧、FMC 跑完后可正常 AINCR
  流式读（ctrl 0→0x2000000→0x2002000），但 **8 KB 全 0**（FMC 退出时清空）。
- IMEM 端口 0x840180/184 在 resume 侧仍 0xbadf5720（blocked）。SEC2 寄存器块 0x840000 大部分
  被屏蔽；可见值只有 HWCFG/CPUCTL 类，无密钥。
- 在 `_kgspLockdownReleasedOrFmcError` 里可于 FMC 运行期间采样，但轮询密度低且期间 SEC2 端口
  仍返回 blocked 哨兵（GSP PRIV 目标锁定给 FSP）。结论：**DMEM/IMEM 拿密钥失败**。
- 成功 resume 后状态缓冲页仍是密文（不在原地解密），恢复明文在另行分配的页里；用文件字节精确
  扫描 16 GB 可找到 3 个页面探针（含 page-cache 副本），但很难与 page-cache 区分。

**组件地图（静态）**
- `gsp_ga10x.bin` 是 ELF64 包装：`.fwimage`(0x40, 0x477f000) 内含 4 个明文 RISC-V 阶段 ELF
  （0x177040/0x195040/0x11C0040/0x12DB040）与 rm.elf(0x1A1040, entry 0x1A98902)；尾部约 56 MB
  高熵块是加密体。e3（0x11C0040，entry 0x108DC92）含 "fsr-resume/save_pfn_mapping/
  enable_pipelined_restore_compr" 等 RM 串与错误码跳表（0xE61E 起 0xa5..0xae 连续段）。
- SRMeta magic（0x8a3bb9e6c6c39d93，LE/BE）在**所有明文组件里都不存在** ⇒ 解析/校验 magic 的
  FMC 代码在加密体内。e3 的代码是 RM 侧注册表/配置读取，不是 SR 校验器。

**操作坑（务必遵守）**
- 每次 SR 运行（无论成败）后按 qemu 前先在 guest `sync`；否则最近构建的 .ko/.o 会丢。
- `make` 有时不重编（_out 依赖问题）：改源码后必须 `touch` 源文件并核对 ko 的 mtime/hash。
- 成功 resume 后同一次开机内再 insmod 常报 “fallen off the bus”；每次运行前重启 guest。
  多次后 GPU 会在宿主侧掉卡，需宿主重启 + `modprobe vfio-pci ids=10de:2b85,10de:2e8` 重新绑定，
  并手动把 01:00.1 从 snd_hda_intel 解绑、绑到 vfio-pci。

---

## 2026-12-03（晚2）：改明文镜像路线——让 FMC 替我们加密

**动机**：SR 密文模型全部否定、internal[] 摘要假设不成立后，放弃“解/造密文”，改为在 save 前
直接改 FB 中 GSP 镜像（rm.elf）的入口页明文。suspend 侧 Booter/FMC 把整段 span 从 FB 加密进
radix3 缓冲；resume 时原样解密恢复并在入口执行——我们改的是被加密的源，完全不碰密码学。

**已证事实**
- 入口公式（每个 boot 随 FRTS 布局漂移）：`addr = (frtsOffset − sizeOfBootloader −
  sizeOfRadix3Elf) + (0x1A98902 − 0x1000000)`；实测 0x7b20e4902 / 0x7b2085902 / 0x7b20e4902。
- BAR1：guest 里 GPU Region1 = 32 GB；mmap 单次 ≤16 GB（更大 EINVAL，需 offset 分段）。
  WPR2 在驱动未初始化前读 0；RM 起来后经内核 `memdescMapInternal`（kbusMapFbAperture）可读到
  真实页内容（prepare 时刻读到 0x900 起 `00 ac d0 ba`，入口 0x902 = `d0 ba`），写可落（回读
  验证）。halt 点再解引用旧 VA 会 oops（映射已被撤销）。
- GSP DMA（memmgrMemRead/Write，RPC）：在 suspend 早期（gpuPowerManagementEnter 内、
  kgspUnloadRm 之前）可读可写 st=0（读出同一页 `00 ac d0 ba`，与 BAR1 一致）。**但**随后
  `UNLOADING_GUEST_DRIVER`（RPC fn 47）必挂 0x62，触发 RC_TRIGGERED 风暴、guest 卡死。
- CE 抄写（TRANSFER_FLAGS_PREFER_CE → memmgrMemWrite）：prepare 时 st=0x65（超时）+ RC 触发，
  该时点 CE 不可用。
- 加载期钩子（kgspBootstrap_GH100 “RM ready” 后）：bootstrap 返回瞬间 WprMeta 尚未填充
  （frts=0），数秒后才有效；有效后 GSP DMA 仍恒 0x1a（资源/忙），说明 DMA 需在持锁的 RM
  上下文中调用（suspend 调用点持锁故成功）。
- 健康基线：不插任何 RPC 的 no-op SR（mode 57/58）suspend→resume 干净完成（PM exit 正常）。
  ⇒ 任何插入 suspend 流程内的 GSP RPC 都会毒化随后的 unload。

**摘要测试结果（mode 56 一次性保存）**
- 全量密文已 dump：/root/srstate/m56/state.bin（217 MB，53216 槽）+ meta_copy.bin + leafs.bin。
- internal[0x20..0x60]（64 B）对 sha512/384/256、sha3_512/256、blake2b/s、sha1、md5 ×
  {整 buffer, 仅 data, 仅 image} 全部不匹配；driver 源码确认 internal[] 由 secure ucode
  填写（CpuRM 只置 0）。⇒ 明文摘要假设暂负（不排除 keyed MAC）。

**下一步（mode 64 计划）**
- 在 prepare 阶段（gpuPowerManagementEnter，早于 gpuStateUnload/kgspUnloadRm）用内核 BAR1
  映射完成 读→补丁→`osFlushCpuWriteCombineBuffer`→立即解映射，全程零 RPC；halt 点不再触碰。
  预期 unload/加密流程保持基线健康，resume 后入口页出现 0xFFFFFFFFCAFE1337 且 0x110040 被写。
- 备选：从 osapi.c（已 include gpu/gpu.h）在 rm_init_adapter 成功后持 RM 锁调用 patcher。
- 验证：resume 后从 guest 用户态 mmap BAR1 扫标记（布局可能变，按新 boot 重算或全窗扫）。

**本日操作坑补充**
- qemu 进程换过之后 /proc/<pid>/mem 的 16 GiB anon RAM 基址会变，每次重启重查 maps。
- BAR1 用户态 mmap 32 GB 会 EINVAL；用 16 GB + offset。
- ssh 非交互 shell 里 pgrep/find 偶发不可靠，qemu pid 直接用 /root/vm/qemu.pid。

## 2026-12-03（晚3）：战略复核——PL2 天花板、580 FMC 代际与新候选面

**本轮只做只读侦查与笔记整理，未跑新硬件实验。**

- **SR 恢复的是 WPR2 的 GSP-RM 运行态，GSP-RM 是 Light Secure(PL2)，不是 FMC 本体。** 前人 SR 结论原话："A patched GSP-RM that boots is PL2 code execution and a read oracle." FEAT/PLM 写门 PL3-only（前人 595 实测宿主/PL2 写全丢；我们读到 PLM 0x1FA7CC 写掩码 bit3=PL3 独占）。故 **mode 64 的上限是 PL2 + read oracle，不能直接开锁**；"PL3 特权恢复"应理解为 FMC 在 resume 时以 PL3 解析宿主 SRMeta/radix3，而不是恢复的 GSP 代码跑在 PL3。
- **580.173.02 的 GB202 FMC 与前辈 595 不是同一代代码。** guest nvidia.ko 符号 `kgspBinArchiveGspRmFmcGfwProdSigned_GB202_BINDATA_LABEL_UCODE_IMAGE` = 0x34a48（header code 0x25800/data 0xe800）；本地 595.99.02 fmc.bin = 287304B，code 0x37000；570.86.16 = 198984B，code 0x25800/data 0xa700。即 580 的 FMC code 段尺寸 = 570 代，不是前辈测的 595 代（0x33900..0x37000）。前人 WprMeta 边界结论（sizeOfSignature 惰性、sizeOfBootloader 0x82e/0x836、manifest 0x841、radix3 0x83e、sizeOfRadix3Elf/gspRmDescSize 等）在 595 上测得，**580 从未系统重测**；签名段虽已证 580≈595 同构，但不能外推到 WprMeta。
- 580 源码（guest /root/src580 与 host share /root/nv/src580）已带 **BF16_WPR 全字段注入 harness（case 1..28）**：sizeOfBootloader(8)、manifest(12)、sysmemAddrOfSignature(13/17)、sizeOfSignature(14)、radix3 指针(15/18)、sizeOfRadix3Elf(16)、gspRmDescSize(20)、carveout(21/22)、target(19/25)、bootArgsOffset(26)、regkeys(27) 等，一值一次 GPU boot。
- 580 模块内还有同一把 97B prod key 签名的其它 FMC：GB202 CC（0x3ec48，code 0x33900）、GB100 prod（0x30448，code 0x25300）、GB100 CC（0x2fb48，code 0x24900）；GB20B/GB10B/GH100 的 pkey 是 0x180（384B，不同 key 格式）。FSP 若只验 prod key 不绑芯片，这些是零下载的备用 PL3 解析器；580 的 rm.elf 还缺 595 新增的 GSP-FMC 握手校验（LS signature/PRI/eFMC-GSP hash），跨 FMC 阻力可能比 595 小。

**新候选面（待验证）**
1. **活补运行中的 GSP-RM（最优先）**：prepare 内核 BAR1 对 WPR2 可写且 GSP 还活着；e3 组件（.fwimage 0x11C0040，entry 0x108DC92，含 fsr-resume/save_pfn_mapping 字符串与 0xa5..0xae 错误表）是 GSP 侧 SR 代码；从 RPC fn 47 dispatch 或 e3 字符串 xref 找 suspend handler，把首指令改成跳板（marker+原指令+跳回），suspend 时冷代码执行——比 mode 64 更可靠的 PL2 执行证明，且能在 FMC 加密前从 GSP 内部改 SR 元数据/pfn 映射。
2. **COT 未签名字段 + FRTS/WPR 布局**：COT 签名不覆盖 version/size/fmc/frts/bootArgs 指针；meng-luo GB206 的 C2(frtsVidmem 无 FB 边界)/C5(-1,0 哨兵)/C6(FRTS INSECURE regs 无范围检查) 正对应；前人 05.6 已证搬 FRTS 基址能干净启动。把 FRTS/状态跨度搬到与 FMC WPR/预留区重叠，再叠 mode 64 明文补丁，可能形成 PL3 布局写/覆盖 FMC 栈。
3. **HS-binary load（0x1027）宿主驱动拦截**：driver 自己做 secure IMEM/DMEM DMA，GSP-RM 只给地址/大小；hook `kgspLoadAndExecuteHsBinary_GA102` 记录/篡改；boot ROM 只验 code 签名，DMEM 覆盖未知。前人 C44 未实测。
4. **GC6 运行时重解析（C35）**：若 GC6 exit 重跑 boot/FMC，boot 输入实验变运行时 repeater，FEAT bank 每周期重写可观测。
5. **快速否证**：resume 是否重验 COT（冷启动后改 FMC image 1B 再 SR；若成功，container header 的 monitorCodeOffset/bodySize/codeSize 是 PL3 偏移/长度）；WPR1/FMC 明文 via carveout+BAR1/CE。
6. **570 降级**：暂不优先；580 的 FMC code 已是 0x25800 代；570 还需驱动包里的 SIG/HASH 数组（公开 linux-firmware 只有 image）。

**已派 5 个只读分析 agent 并行深挖：** (1) 580 WprMeta/签名解析器差分 + 跨 FMC；(2) SR resume/COT 未签名/FRTS 布局；(3) e3/活补 GSP-RM；(4) HS-binary/GSP-FMC 握手；(5) WPR/FMC 明文读取与 GC6/时序 repeater。每个都要求给出"前人做过没/做到哪、我们做过没/做到哪、剩余面、下一步实验设计"。

**2026-12-03 晚3 补（用户指出）**：VM 台架换驱动版本很容易（570/580/595/610/615 互切），版本不是约束。HS-binary(0x1027) 可在 595/610/615 上直接 instrument；跨 FMC/WprMeta 差分可在同一张卡上跑多版本；前人 595 的 driver-harness 可在 guest 复用。唯一注意 guest 内核兼容性（必要时升级 guest 内核）。580 的“没有 0x1027”是台架版本问题，不是路径关闭。

**晚3 补2（关键更正，已验证）**：此前“prepare 内核 BAR1 对 WPR2 可读可写、读到真实入口页 `00 ac d0 ba`”是误判。`00 ac d0 ba` 正是 WPR access-denied fill `0xbad0ac00`。已用 guest 固件核对：580.173.02 的 rm.elf（file 0x1a1040，entry 0x1a98902）入口页 +0x900 真实字节是 `00 00 41 11 22 e0 97 00`，entry 0x902 = `41 11 22 e0`；`d0 ba` 只是 fill 的第 3–4 字节。故 CPU memdesc 读与 GSP DMA 读都只是 fill；WPR2 写（mode 62 的 st=0、回读“写可落”）未获 GSP 侧证实，mode64/活补 GSP 的前提不成立，需新的“可证写”原语后才能重启。宿主可控面回到：COT/WprMeta/SRMeta+radix3（host 内存、FMC 在 PL3 解析）、SR 状态密文（host 内存但 0xa8 校验）、FMC 容器（host 内存、boot hash/sig；resume 是否重验未测）、HS-binary（host 驱动 falcon DMA，需 ≥595）、跨 FMC 签名镜像。另：580 resume 的 COT frtsV sz=0（Keep-WPR），COT 布局杠杆主要冷启动有效。

**晚3 补3（地址更正，来自 agent 3/5；把几条阴性翻案）**：入口公式少加了 rm.elf 在 .fwimage 内的装载偏移 0x1a1000。`.fwimage` 基址 `elf = frts−sizeOfBootloader−sizeOfRadix3Elf = 0x7b164c000`；rm.elf 文件 0x1a1040（.fwimage-relative 0x1a1000），ELF entry 0x1a98902、p_vaddr 0x1000000。正确入口 **B = elf + 0x1a1000 + (0x1a98902−0x1000000) = 0x7b2285902**；此前所有实验用的 A = 0x7b20e4902 少了 0x1a1000。guest 固件核对：B 页 +0x900 = `00 00 41 11 22 e0 97 00`，entry 0x902 = `41 11 22 e0`；A 页读到的 `00 ac d0 ba` 只是哨兵/其它页内容，**不能据此判定 WPR2 不可读**。连带：SR 状态里入口页 slot 是 **0x9365**（不是 0x91C4），state buffer 偏移 0x93CF902；M40/44/50/51 的入口桩/流 XOR 全打错页，阴性需在正确 slot 重做。下一步 L0（只读一次 SR）：memdescMapInternal 映射 A/B，读 entry±0x20 与文件 known bytes 对照——B 命中则 WPR2/BAR1 路径复活、入口公式纠正；A/B 都哨兵则防火墙成立。

**e3 身份更正**：580 的 e3 = `vgpu.elf`（manifest 0x1153000→文件 0x11c0040），bootloader 名称表不含 vgpu，bare-metal `bVgpuGspPluginOffloadEnabled=false`；`fsr-resume/save_pfn_mapping` 是 vGPU migration 注册表键，不是 bare-metal SR 保存器。“活补 e3”不成立；SR suspend handler 在 rm.elf，需动态定位（RPC47 发送后轮询 ICD PC 0x1113ec，运行期 VA=PC−0x92000000）。

## 2026-12-03（晚4）：L0 裁决——WPR2 宿主读硬防火墙；580 解析器矩阵

**L0 实验（冷启动即可，无需 SR）**
- 在 `_kgspBootGspRm` 的 `_kgspSetFwWprLayoutOffset(pGpu)` 后加只读探针（`bf16_layout_probe`），只打印布局，不读硬件。冷启动日志：
  `frts=0x7b5e00000+0x100000 sb=0x35000 sr=0x477f000 elf=0x7b164c000 nw=0x7a8cf0000+0x230000`，`oldA=0x7b20e4902 newB=0x7b2285902`。该布局在多次 boot 间稳定；`_kgspSetFwWprLayoutOffset` 之前 `frts=0`（premap 现在会直接跳过，不再有 10 s 空等/assert 风暴）。
- 用户态 BAR1（resource1）在这个 VM 里读**全 0**（VAS 语义/未建 PDE；连低地址 FB 和 bootloader 也一样），不可用作探针。
- **BAR0 PRAMIN 窗口可用**：控制页 `0x7a8cf0000`（非 WPR heap）读出真实数据 `55 aa 7d eb ...`；但以下所有页读出 `00 ac d0 ba` 重复（`0xbad0ac00`，nz=3072）：
  `0x7a8f20000`（= gspFwWprStart，booter 必然写过的 WprMeta 页）、`0x7b5dcc000`（bootBinOffset）、`0x7b20e4000`（old A）、`0x7b2285000`（new B）、`0x7b164c000`（blob base）。WprMeta 页也是 fill，证明哨兵是整块 WPR2 级访问封锁，不是“页未初始化”。
- **结论：WPR2 对宿主 PRAMIN/BAR 读是硬防火墙；写同理不可信。mode 64 / 活补 GSP-RM 的宿主 BAR1 路线彻底关闭。** 入口地址 B 仍然是对的（由文件字节推导），只是无法用宿主读来验证内容。

**580（570 代 FMC）WprMeta 矩阵（运行时 harness：`NVreg_RegistryDwords="BF16WprCase=N;BF16WprValLo=0x..;BF16WprValHi=0x.."`，一次编译反复换值）**
| case | 字段/值 | 结果 |
|---|---|---|
| 20 | `gspRmDescSize=0x2000` | mailbox0=`0x1c`；4 次重试后 `RmInitAdapter (0x62:0x55)`。拒绝。 |
| 14 | `sizeOfSignature=0x100000` | **正常启动**（P63/RM ready/LTR 均正常）。与 595 一致：booter 固定 0x1000 解析，CMP 式无界签名拷贝在 580 不存在。 |
| 16 | `sizeOfRadix3Elf=0x4780000`（+0x1000） | mailbox0=`0xb`（镜像鉴权失败）。长度绑进鉴权。 |
| 18 | `sysmemAddrOfRadix3Elf += 0x1000` | mailbox0=`0x2`（地址/对齐拒绝）。radix3 源指针也被校验。 |
| 23 | `bIsGspRmBoot=0`（GSP-proxy 分支） | mailbox0=`0x1c`，拒绝。 |

- 580 FMC 在这些字段上的校验不弱于 595；没有发现 pre-auth 长度/指针 bug。结合 595 前人全矩阵，“ACR/WprMeta 解析器”这一面的常见杠杆基本关闭。
- 遗留注意：`_kgspLockdownReleasedOrFmcError` 里还有我们的 SEC2 AINCR dump 钩子，会在 `pSRRadix3Descriptor != NULL` 时往 radix3 根页 0x10..0xFC0 写入采样值（mode 53 遗留）。做干净的 SR 实验前要关掉。

**当前排序（更新）**：1) 跨 FMC/同 prod-key 镜像（GB100 prod、GB202 CC；以及 debug key 锚测试）；2) SR resume 解析器（SRMeta size/flags、radix3 PTE 完整性、resume 是否重验 COT）；3) HS-binary（需 595/610/615；guest 可直连下载源码+固件，自然事件概率 20–30%，总 2–5%）；4) GC6 repeater。宿主 WPR2 路线已删除。

## 2026-12-03（晚4 补）：跨 FMC 实测 + FSP 脏状态恢复流程

**新增驱动选择器**：`kern_fsp_gh100.c::kfspGetGspUcodeArchive` 顶部读 registry `BF16FmcSel`：
- 1 = `kgspGetBinArchiveGspRmFmcGfwProdSigned_GB100`
- 2 = `kgspGetBinArchiveGspRmCcFmcGfwProdSigned_GB202`
- 3 = `kgspGetBinArchiveGspRmFmcGfwDebugSigned_GB202`
- 4 = `kgspGetBinArchiveGspRmCcFmcGfwProdSigned_GB100`
一次编译后用 `NVreg_RegistryDwords="...;BF16FmcSel=N"` 切换；COT 的 image/hash/sig/pkey 全部来自同一 archive。

**干净态结果（每次前跑宿主 `/root/vm/vmup.sh` 杀 qemu/重启，触发 VFIO 复位）**
| 选择 | FSP COT | FMC | 结论 |
|---|---|---|---|
| sel=1 GB100 prod | **error 0x175** | 未运行 | FSP 做芯片绑定/镜像绑定，跨芯片镜像拒绝 |
| sel=2 GB202 CC prod | **st=0 接受** | 运行，GSP 启动阶段 mailbox0=**0x8f**，4 次重试 | 同芯片变体镜像被 FSP 接受；CC FMC 能跑，但 CC 环境（fuse/regkeys/SPDM）不满足，0x8f |
| sel=3 GB202 debug（debug pkey） | **error 0x1db** | 未运行 | FSP 密钥锚是单 prod key；debug key 不接受（与 05.18 一致） |
| sel=2 + case20 descSize=0x2000 | st=0 | mailbox0=0x1c | CC FMC 也校验 gspRmDescSize，无“宽松差分” |

**FSP 脏状态（重要操作坑）**：任何一次失败的 FMC boot（尤其 sel=2 的 0x8f 四次重试）之后，**guest reboot 不清**；下一次 COT 会得到 FSP error `0x177`（假阳性，易误判）。恢复必须宿主侧 `bash /root/vm/vmup.sh`（kill qemu → vfio release/reset → 重启 qemu）。本次因此复测了 sel=1/2/3，结论以上表干净态为准。以后所有失败 FMC 实验之间都用 vmup.sh。

**跨 FMC 面结论**：FSP 将 FMC 镜像绑定到“芯片 + prod key”，不绑定 CC 变体；但 CC FMC 在非 CC 卡上过不了 GSP 启动（0x8f），且解析器校验与 prod 相同。跨 FMC 没有给出新的宽松解析器。

## 2026-12-03（晚4 补2）：resume COT 重验确认 + 构建/同步坑

**实验（BF16_COT_RESUME_XOR，编译期，只在 `PDB_PROP_GPU_IN_PM_RESUME_CODEPATH` 为真时翻 COT hash384[0]）**
- 冷启动正常（P63 ready）；suspend（pm_test devices）→ resume 时 COT 发送点打印 `COT hash384[0] xor applied on RESUME`，FSP 立即返回 **error 0x377**（COT hash 鉴权失败），`SEND_DONE st=ffff`；系统仍完成 `PM: suspend exit`，guest 未挂。
- **结论：resume 会重新校验 COT 的 FMC hash（0x377）。不能用“suspend 时换 FMC 镜像/hash、resume 重发”来加载不同 FMC。** 之前“resume 重验未测”的问题关闭。

**构建/同步坑（重要）**
- `make -C /root/src580 modules` 可能只在 kernel-open 里 relink 而不重编 `src/nvidia` 的对象（本次 COT 补丁两次没进模块，dmesg 无标记、ko 里 strings 查不到）。每次改源码后必须：`strings kernel-open/nvidia.ko | grep <新标记>` 确认标记在模块里，并看编译日志有 `CC ... kern_fsp_gh100.c`。
- `vmup.sh` 杀 qemu 前 guest 不 sync 会丢 page cache 里的源码/ko 改动。已在 `/root/vm/vmup.sh` 顶部加 best-effort `ssh guest 'sync; sudo sync'`；但最稳妥仍是每次补丁/构建后手动 `sudo sync`。
- 源码里 `BF16_COT_VARY 2 / BF16_COT_VALUE 0x40000000` 是常驻实验默认：每次 COT 都把 `frtsVidmemOffset` 改成 0x40000000。分析 COT 字段时需记住这一偏移被覆盖。

**remap 后的剩余面**：HS-binary（≥595，2–5%）、GC6 repeater、SR 状态完整性（加密+0xa8，基本封死）。CC FMC 的 0x8f 大概率是 CC fuse/环境缺失，暂不追。

## 2026-12-03（晚4 补3）：战略重审——未开发路径与“已关闭面”的残值

**判断标准**：多数“关闭”只覆盖正常路径/稳态/正常时序/单一版本；按错误态、时序、版本、其余 host-built 缓冲区四个维度重新看，还有不少残值。

### A. 未开发/低开发路径（按价值）
1. **C42 未签名 vBIOS 输入面（最高价值，直接目标）**：前人 backlog 原文——公开 loader（Panchovix）在 GB20x 上让“签名不匹配的编辑镜像”在驱动前加载（Windows 616.56+/621.x registry；Linux **615.x patched open modules**）。vBIOS devinit 在 FEAT 锁之前运行、且 devinit 有写 PLM 的权限（re-lock 就是 PMU/devinit 做的）。测试：no-op 编辑确认 override 生效 → 改一条 devinit 表项 → 追 FEAT/PLM。bench 580 太老，需换 615；镜像在 RAM 非 flash，坏镜像可重启恢复。前人只扫过 stock vBIOS（无 FEAT 地址），没试过编辑表。
2. **C20 FMC 容器头竞态**：FMC 头 0x48 字节明文（bodySize@+4/codeSize@+0xC/dataSize@+0x14），FSP 对整镜像（含头）算 hash（COT+42ms 爆发），FMC 随后 PL3 解密/解析。前人只测“改字节→0x33”，没测“hash 后改头”。高频率翻 bodySize/codeSize 可能让 FMC 在 PL3 用错误长度解密/拷贝 → 栈/DMEM 溢出（Ada BooterLoadUcode 类）。
3. **C11 GR context patch buffer**：host 可编辑的 patch buffer 里有 10 个 post-use 地址；改一个有效指针 = PL2 写原语 + 喂 C33 read oracle。1 天。
4. **C44 GSP HS-binary (0x1027)**：≥595；自然事件 20–30%，DMEM 不入签 60–70%，总 2–5%。唯一未碰的宿主驱动 falcon DMA 面；T3（DMEM 源替换）决定性。
5. **C13 FSP framing**：TX 长度宿主控、RX 身份字段不校验、无 copy-before-verify；FSP 比 PL3 更根。高风险（knob/PRC 持久化，issue #1442 先例）。
6. **同 key FMC 版本重放（C37 一半）**：FSP 绑定芯片+prod key，不绑 CC 变体（本轮已证）。595/615 的 GB202 FMC（同 key）大概率被接受 → 零下载跑不同代 PL3 解析器（本地有 595 fmc.bin+hash/sig/pkey，615 .run 也在本地）。
7. **PMU/FECS/GR 的 DMEM/ucode DMA（新提）**：前人只按 HS-binary 方式假设 GSP falcon；PMU 正是写 PLM re-lock 的处理器，若 PMU DMEM 不入签/可影响，PMU 级写 FEAT 是可能的。5–10%。
8. **boot args / libos init args**：四个 host-built 缓冲区里最少被碰；有指针/大小/日志/RPC 队列；可指向受控 sysmem 并 fuzz。FMC 可能 PL3 解析，GSP-RM libos PL2 解析。
9. **inst-in-sys / GSP-proxy / monolithic RM**：580 无 bInstInSys 字段，595/610 有；inst-in-sys 从 sysmem 取指，验证/执行分离可 TOCTOU；proxy 镜像由驱动在 sysmem 构建，验证模型未知。

### B. 已关闭面的残值
- **WPR2 宿主读**：只测了健康 boot 稳态。**错误态未测**——失败 COT 后 WPR2 “armed 但流程未完成”，resume hash 失败后系统仍活。此时 PRAMIN 读 WprMeta/bootBin/B 页，看 fill 是否消失/锁是否晚建。issue #1442 “stale WPR2 outlived a power cycle” 支持错误态可能不锁。5 分钟实验，可能复活 mode64。
- **WprMeta**：布局杠杆的**溢出机制**没挖（16MiB heap wedge 时 metadata/heap 放哪、是否覆盖 bootloader）；580 上 bootloaderCodeOffset/DataOffset、target、bootArgsOffset、fbSize 未跑。
- **COT**：hash 重验已证（0x377），但 **unsigned 字段在 resume 不受签**：frtsVidmemOffset/Size、bootArgs、version/size。resume 是 FMC 重解析 FRTS 的时刻，改 frtsV 指向 WPR 内部可能给 PL3 写/拷贝原语。已有 PM-gated COT hook 可直接测。
- **SR**：SRMeta 的 sizeOfSuspendResumeData/sysmemAddr/flags 未系统测（只测 magic/rev）；放大的 size 可能 OOB；fake radix3 PTE 未实测（很可能被完整性抓）。
- **签名**：mode 2 有效布局未知（C34 open）；slots 2/3 inert 但“是否会被解析”未测；第二签名缓冲指针可控已证，执行用早期拷贝的时序未完全封死。
- **跨 FMC**：GB100/debug 关闭，但同芯片不同版本/CC 变体可跑；CC FMC 的 0x8f 未解（若只是缺 CC regkeys/SPDM，强制驱动 CC 属性可能继续）。
- **PLM**：stock 与 FLR 后值已测（FLR 后 ~1.3s 掩码 PL2+PL3）；前人结论“窗口内无 PL2 master”，但 **requester model 未证**（端口硬绑 PL0 vs 按请求者）。若宿主有第二总线 master（peer DMA/引擎）可在窗口内试写；只有一张卡则记残值。
- **vBIOS devinit 认证**：与 C42 同面，stock 扫描无 FEAT 地址，编辑表未试。

### C. 建议顺序（已与用户确认前的初稿）
先做 3 个便宜、不需新驱动、失败只重启 VM 的：
1. **错误态 WPR2 锁检查**（复现 descSize=0x2000 失败 → 立刻 PRAMIN 读）。
2. **resume COT unsigned 字段**（PM-gated 改 frtsVidmemOffset，观察 FMC 的 FRTS 处理）。
3. **同 key FMC 版本重放**（595 GB202 FMC image/hash/sig/pkey 塞 COT → 矩阵 diff）。

再做中成本高价值：4) C42 vBIOS（换 615 + 公开 loader）；5) C20 FMC 头竞态。低优先/高风险：HS-binary、C13 FSP framing、PRC knob、C11。

### 当前台架/源码状态（下次实验前必读）
- guest 里 `/root/src580` 源码已含：`bf16_layout_probe`（冷启动布局打印）、运行时 WPR harness（`BF16WprCase/ValLo/ValHi`）、premap 跳过、FMC 选择器（`BF16FmcSel`，1=GB100 prod/2=GB202 CC/3=GB202 debug/4=GB100 CC）。
- **`kern_fsp_gh100.c` 的 `BF16_COT_RESUME_XOR` 目前默认是 1**：任何 SR resume 都会翻 COT hash384[0] → FSP 0x377。下次做 SR 实验前必须把它设回 0（或删除该块）并重编，否则所有 resume 都会假失败。
- `BF16_COT_VARY 2 / BF16_COT_VALUE 0x40000000` 常驻：每次 COT 都会覆盖 frtsVidmemOffset。
- `_kgspLockdownReleasedOrFmcError` 里仍有 SEC2 AINCR dump 钩子：SR 时会往 radix3 根页 0x10..0xFC0 写采样值；做干净 SR/radix3 实验前应关闭。
- 当前 guest：最后一次 SR 的 COT hash 被人为翻位，GPU 驱动 resume 失败但系统存活；**下次实验前先宿主 `bash /root/vm/vmup.sh`**（会先让 guest sync 再重启 qemu）。
- 构建校验：改源码后 `sudo touch` + `make -C /root/src580 modules -j8`，看日志有 `CC ... <file>.c`，并 `strings kernel-open/nvidia.ko | grep <标记>`；构建后 `sudo sync`。

## 2026-12-03（晚4 补4）：错误态 WPR2 实测——arm 时序、teardown wipe、无加载窗口

**台架要点（lazy init）**：580 open 模块的 `rm_init_adapter` 不在 insmod 时跑，必须用户态 open(`/dev/nvidia0`) 才触发（`nv_open_device→nv_start_device`）；只 insmod 时 GPU 未初始化、PRAMIN 全 0。正确 ritual：`mknod /dev/nvidia0 c $(awk '/nvidia$/{print $1;exit}' /proc/devices) 0` + 用工具保持 open。

**实验 1b（prod FMC，case20 descSize=0x2000 → 0x1c ×4，RmInitAdapter 失败）**
- devinit 早期 WPR2 即被 arm：FRTS 页 0x7b5e00000 在第一次 COT 前 ~0.17 s 已返回 `0xbad0ac00`。
- 最终失败后 WPR2 失去保护且可读可写：0x7b5e00000 整页 `0xdeaddead`（字节 ad de 重复），其余采样页全 0；`praminwrite` 对 0x7b5e00100 / 0x7b164c100 写 0x12345678 / 0x9abcdef0 后跨调用读回一致，控制页也正常。**错误态读写原语成立，但内容是被擦除的 WPR2。**
- `NV_PFB_PRI_MMU_WPR2_ADDR_LO/HI`(0x1fa824/28) 读 0x7ffffe00/0：按 `kern_bus_gh100.c` 的 end==0 判定为 “WPR2 down”；0xdeaddead 是 teardown wipe 图案（源码同值亦作 GC6 Booter Unload mailbox 魔数）。

**实验 2（新增运行期 `BF16WprOnce=1`：第 1 次 COT 用 descSize=0x2000 失败，第 2 次合法 sz=100）**
- 第 2 次 FMC/GSP 真正启动：SEND_DONE st=0 → P63 ready（~1.5 s）。**错误后重试可以 boot 成功。**
- 但驱动随后在 `kbusVerifyBar2_GB202` MMUTest 失败（exp2 读到 0xbad0ac00；exp4a 向 0x7a29ee000 写 0xabcdabcd 不落），RmInitAdapter 失败；GSP-RM 已跑但驱动初始化无法完成。
- 高频监控（exp4a，5 页轮询）：整个第 2 次启动期间 WPR2 保持 arm；仅 devinit 设置期有 ~1.7 ms 的 0xdeaddead 窗口（COT 之前），**没有“镜像已载入且未 arm”的可抢窗口**。exp2 慢采样看到的单点 data 未在高频下复现（采样瞬态）。

**实验 3（CC FMC sel=2，4×0x8f）**：每次尝试期间 fill↔dead 撕裂翻转；最终失败后 coarse 扫描整段 WPR2 读出 0xdeaddead。仍是 teardown wipe + 放锁，无镜像泄漏。

**模型**：devinit/FWSEC 先 arm WPR2；FMC/ACR 与 Booter Load 在 arm 状态下把镜像/FRTS 载入 WPR2 并启动 GSP-RM；最终失败或卸载的 teardown 把 WPR2 擦成 0xdeaddead 并清 ADDR_LO/HI（放锁）。**错误态 = 已拆除且已擦除；无泄密、无 patch 窗口。mode64/活补 WPR2 仍关闭。**

**当前源码状态（更新）**：`BF16_COT_RESUME_XOR=0`；SEC2 AINCR dump 钩子由 `BF16_SR_AINCR_DUMP=0` 关闭；新增运行时 `BF16WprOnce`（=1 时 BF16WprCase 只在模块加载后第一次 kgspSetupGspFmcArgs 生效），用于“先错后好”重试实验。该 ko md5 4592ed855809dee6f3a8a2d0a221f0a4。
新工具（guest /root）：`praminread`（页读）、`praminscan`（区间扫描/分类）、`praminwrite`（写回读）、`bar0read`（BAR0 寄存器）、`praminmon`（高频页监视）、`gpuopen`（open /dev/nvidia0 触发 init 并保持）。实验脚本 exp1b/exp2/exp3/exp4a。

## 2026-12-03（晚4 补5）：resume COT unsigned 字段——FMC 语义校验（新错误码 0x89）

**实验 5**（`BF16_SR_MODE=2` 置为 noop；`BF16_COT_RESUME_FRTS_SIZE=0x100000` / `OFF=0x40000000`，仅 PM resume 生效）
- 冷启动正常（open fd=3；Video BIOS 98.02.2e.00.c9、UUID 正常）；预写 0x40000000=0xfeedface、0x400ff000=0xcafebabe（非 WPR FB，读写正常）。
- suspend(pm_test devices) → resume：COT 打印 `frtsV{off=0x40000000 sz=0}` 后 hook 改成 `RESUME FRTS off=0x40000000 sz=0x100000`；**FSP 接受 COT（SEND_DONE st=0）**，随后 FMC 报 **0x89**，`gpuPowerManagementResume: GSP boot failed at resume (bootMode 0x1): 0x55`；PM exit，系统存活。
- resume 后 0x40000000/0x400ff000 的两个标记原样保留（FMC 没有在 0x40000000 写 FRTS）；WPR2 的 FRTS 页 0x7b5e00000 读 `0xdeaddead`（失败后 teardown）。
- **结论：resume 的 frtsV 字段不参与 COT hash，但 FMC 做语义校验——resume 必须是 Keep-WPR（size=0）；非零 size 直接 0x89。offset 在 size=0 时被忽略。该杠杆关闭；新错误码 0x89 记录在案。**

**当前源码状态（再次更新）**：`BF16_SR_MODE=2`（bf16_sr_flip/suspend 钩子 noop）、`BF16_COT_RESUME_XOR=0`、`BF16_COT_RESUME_FRTS_SIZE=0x100000`/`OFF=0x40000000`（下次做普通 SR 前把 SIZE 改回 0 并重编）、`BF16_SR_AINCR_DUMP=0`、`BF16WprOnce` 支持。该 ko md5 `fe2e48de86aa289f14563419a361bee2`；当前 guest 是 exp5 失败 resume 后的状态，下次实验先宿主 `bash /root/vm/vmup.sh`。

## 2026-12-03（晚4 补6）：同 key FMC 版本重放 #3——FSP 跨版本接受，FMC/GSP 版本耦合（0x841/0xaff/595 GSP-RM panic）

**准备**：本地下载并解包 595.99.02 .run；其 kernel-open/nvidia/nv-kernel.o_binary 中有 13 个 hashok 的 FMC 容器。`0x46248`（code 0x37000/data 0xE800）即 595 GB202 prod：pkey `048bf118…` 与 580 prod key 逐字节一致（含 pad），SHA-384 `c7e6385b…`。容器+envelope 提取到 `/root/fmc595`，以 C 数组注入驱动。

**实验 6（BF16FmcInject=1；仅换 595 FMC，580 booter + 580 GSP-RM）**
- FSP 接受 COT（SEND_DONE st=0），FMC 运行 ~194 ms 后 mailbox0=**0x841**；PBUS scratch 0x14DC=**0x12000841**（595 格式：variant=1 generic、partition=2、err=0x841、info=0）。4 次全 0x841，RmInitAdapter 0x62:0x55。
- 说明 FSP 的芯片+key 绑定接受跨版本同 key FMC；拒绝发生在 FMC↔booter/GSP 层。

**实验 7（再加 595 GSP-RM boot ucode，BF16BooterInject=1）**
- 从 595 源码 generated bindata 提取 GB202 prod booter image `0x47000` 与 desc（压缩 28 B → deflate 92 B；version=6；monitor code off 0xF200 / data off 0xA00 / manifest off 0；image = manifest 0xA00 + data 0xE800 + code 0x37000 + 0xE00 尾）。注入 kgspPrepareBootBinaryImage_IMPL。
- 错误变为 mailbox0=**0xaff**（scratch 0x120b0aff：generic、partition 2、err=0xaff、info=0x0B），~179 ms，4 次同值。
- 说明 0x841 是 595 FMC 对 580 booter 的拒绝；换 595 booter 后又卡在下一层（GSP-RM ELF/签名）。

**矩阵 diff（595 FMC+595 booter，基线 0xaff；BF16WprOnce=1，每 case 前宿主 vmup）**
| case | 变异 | 580 FMC（原栈） | 595 FMC（本栈） |
|---|---|---|---|
| 20 | gspRmDescSize=0x2000 | 0x1c | **0x824**（+2.3 ms 早期拒绝） |
| 23 | bIsGspRmBoot=0 | 0x1c | **0x821**（+107 ms） |
| 18 | sysmemAddrOfRadix3Elf+=0x1000 | 0x2 | **0x83e**（+9 ms） |
| 14 | sizeOfSignature=0x100000 | 正常启动 | **0xaff（无差异）** |
| 16 | sizeOfRadix3Elf+=0x1000 | 0xb | **0xaff（无差异）** |
→ 595 FMC 不更宽松：descSize、bIsGspRmBoot、radix3 地址都被早期严格校验，只是错误码编码不同；基线 0xaff 遮蔽了签名/大小相关路径。

**实验 8（再用 595 gsp_ga10x.bin 作 GSP-RM ELF，BF16FwSkipVer=1 跳过 .fwversion 检查）**
- 供给方式：bench host 直连 `https://download.nvidia.com/XFree86/Linux-x86_64/595.99.02/NVIDIA-Linux-x86_64-595.99.02.run` 得 200（us./cn. 主机均 403）；.run 是 Makeself+zstd（payload 起于第 1022 行 / 0x2737B），tar 第 2 项即 `firmware/gsp_ga10x.bin`（72,873,968 B）。下载到 99.7 MB 时即 `tail -c +160636 | zstd -dc | tar -x --occurrence firmware/gsp_ga10x.bin` 取出完整文件（sha384 `72c10db4…`，与本地一致）；经 9p（host `/root/nv`，tag `hostnv`）拷入 guest，替换 `/lib/firmware/nvidia/580.173.02/gsp_ga10x.bin`（原 580 备份为 `.580`）。
- 结果：FMC **无错误**（scratch=0，无 0xaff）；**595 GSP-RM 真正启动并 panic**：`Xid 120 GSP task panic: unknown error (0) @ pc:0x10068fc`，scause=2（illegal instruction），libos partition 4#5 kernel v3.1；随后 RmInitAdapter 0x62:0x40，仅一轮（无 4 次重试）。
- 解释：595 FMC+booter+595 GSP-RM 可运行；剩余不兼容在 580 驱动与 595 GSP-RM 的 init args/queue 结构（`gsp_init_args.h`：MESSAGE_QUEUE_INIT_ARGUMENTS 增加 7 字段，GSP_ARGUMENTS_CACHED 增加 rmStateMonitorBufferArgs），libos 早崩。下一步：guest 内建 595.99.02 原生栈（host clone 源码经 9p 送入）。

**操作坑（重要）**
- `NVreg_RegistryDwords` 多项必须用**分号** `;`；用空格会被内核拆成未知模块参数（dmesg 出现 `unknown parameter '…' ignored`）。
- 9p：`mount -t 9p -o trans=virtio,version=9p2000.L hostnv /mnt/hostnv`。
- stardust→bench ssh 上行极慢（16 MB > 86 s，~0.15 MB/s），大文件不能走 ssh；bench 直连 `download.nvidia.com` 可用（`us./cn.download.nvidia.com` 会跳 `cn.download.nvidia.cn` 并 403）。部分下载 + zstd 流式解压可提前取 tar 前部条目。

**当前源码状态（再次更新）**：FRTS resume size 已改回 0；已加 BF16FmcInject（595 FMC 注入）、BF16BooterInject（595 GspRmBoot 注入）、BF16FwSkipVer（跳过固件 .fwversion 比对）；BF16_SR_MODE=2、BF16_COT_RESUME_XOR=0、BF16_SR_AINCR_DUMP=0、BF16WprOnce 支持。该 ko md5 `d72fc2362f36d22a3583519a74b8f3a9`。guest 固件当前是 595 gsp_ga10x.bin（下一步建 595 原生栈；若要回到 580 实验把 `.580` 拷回）。

## 2026-12-03（晚4 补7）：595.99.02 原生栈 + 595 FMC 原生矩阵（不比 580 宽松；bInstInSysMode 在 GB202 无效）

**台架**：host `git clone --depth 1 --branch 595.99.02` → `tar.zst` 47 MB → 9p → guest `/root/src595`；guest 全量 `make modules` 成功（nvidia.ko 33.6 MB）；固件 `/lib/firmware/nvidia/595.99.02/gsp_ga10x.bin`（sha384 `72c10db4…`，来自 595 .run 流式提取）。无 registry insmod → `open fd=3 errno=0`，**595 原生栈完整跑通**（595 driver + 595 FMC + 595 GSP-RM）。

**Harness 移植**：把 BF16WprCase/ValLo/ValHi/Once 与 BOOTPARAMS 打印插到 595 的 `kgspSetupGspFmcArgs_GH100`（gspRmParams 两行之后）；case 24 在 595 上改为写 `bInstInSysMode`。增量重编后 case 0 正常启动。

**原生矩阵**（BF16WprOnce=1，attempt1 变异、attempt2 干净；每 case 前宿主 vmup；595 驱动自带 `kgspFmcReportErrorCode_GH100` 解码）：
| case | 变异 | attempt1 错误（595 原生） | 580 对照 |
|---|---|---|---|
| 20 | gspRmDescSize=0x2000 | **0x824**（version=1, partition=1, info=0），retry 正常 | 0x1c |
| 23 | bIsGspRmBoot=0 | **0x821**，retry 正常 | 0x1c |
| 18 | sysmemAddrOfRadix3Elf+=0x1000 | **0x83e**，retry 正常 | 0x2 |
| 13 | sysmemAddrOfSignature+=0x1000 | **0xa97**，retry 正常 | 未测 |
| 16 | sizeOfRadix3Elf+=0x1000 | **0xaff info=0x0b**，retry 正常 | 0xb |
| 14 | sizeOfSignature=0x100000 | **无错误，直接启动（接受）** | 接受 |
| 24 | bInstInSysMode=1 | **无错误，直接启动（接受）** | 字段不存在 |

- 所有拒绝型 case 的 attempt2（干净参数）都正常启动，open fd=3 —— 原生栈的 retry 语义干净。
- **结论**：595 FMC 对同样结构变异全部拒绝，只是错误编码不同（formatted generic、partition 1）；不更宽松。`sizeOfSignature` 不被校验，与 580 一致。原生 case16 的 **0xaff** 与混合栈基线 0xaff 同类（radix3 ELF 尺寸/鉴权失败），佐证混合栈 0xaff = 580 ELF 被 595 boot-chain 拒绝。
- **bInstInSysMode**：设为 1（每轮生效）仍正常启动；WPR2 寄存器完全不变（0x1FA824/28/2C = `07e75e00/07f4a000/000ffff0`，与 =0 相同），scratch=0。GB202/595 上该字段无可观察效果；即使生效也只影响 GSP-RM（PL2）加载方式，不是 FMC（PL3）。

**现状**：595 原生栈 + harness 就绪（/root/src595、exp595.sh、reg.txt 驱动矩阵）；580 栈仍可从 /root/src580 + 固件 `.580` 回退。下一步等 5 个只读 agent 的新路径报告后排序（C42/615、PMU/引擎、解析器、DMA/窗口、特性差异）。

## 2026-12-03（晚4 补8）：615.78.08 原生栈建立（新 ucodes 固件拆分；为 C42/615 特性面备台）

- host clone 615.78.08 源码 → zstd tar（50 MB）→ 9p → guest `/root/src615`，全量 `make modules` 成功（nvidia.ko 36 MB）。
- 固件是 610+ 的新拆分：**必须同时有** `gsp_ga10x.bin`（27,043,992 B，sha384 `cdfc9152…`；容器 .fwimage 仅 0x19BE000 ≈ 25.8 MB，.fwversion=`615.78.08`，签名段新增 gr10x/gb20y/gb10y 等家族，.fwsignature_gb20x 仍在）和 `ucodes_ga10x.bin`（58,215,936 B，magic `NVUCODES`，version 1）。缺后者时 dmesg：`Direct firmware load for nvidia/615.78.08/ucodes_ga10x.bin failed -2` → `RmFetchGspRmImages: No firmware image found` → RmInitAdapter 0x61:0x56。
- **坑**：615 .run 的 tar 顺序是 firmware/gsp_ga10x.bin、firmware/gsp_tu10x.bin … kernel/ … 之后才出现 firmware/ucodes_ga10x.bin、ucodes_tu10x.bin；只解前部条目会漏掉 ucodes。必须下完整个 .run 再列 tar。
- 两文件就位后：`open fd=3 errno=0`，**615 原生栈完整跑通**。615 源码新增 `kernel_gsp_fwsec.c`、external bindata（ucodes）与 partitioned FMC/booter ucodes 逻辑，是后续特性面的重点。
- 现有台架：580（/root/src580 + harness）、595.99.02 原生（/root/src595 + harness）、615.78.08 原生（/root/src615，未打 harness）；固件目录 /lib/firmware/nvidia/{580.173.02,595.99.02,615.78.08}。

## 2026-12-03（晚4 补9）：新平台面首批实测——GB202 PBI postbox 无响应、PLM 0x1FA7CC 不可写

**PBI（config space postbox）**
- GB202 config space：cap list 0x40(PM)/0x48(MSI)/0x9c(vendor, ID 0x09)，PBI cap base=0x9c，PBCI=09 PBLS=14 PBCC=01；MUTEX 0xac 可读写（0↔0x15）。
- GET_CAPABILITIES（func=0,size=1,index=0,intr bit31=1 → COMMAND=0x80100000）**无响应**：fresh guest（nvidia 未加载，FSP devinit 已完成 0xAD00BC=0xFF）与 615 驱动加载后都一样，COMMAND 保持 0x80100000 达 1.3–2 s，DATAOUT=0；host 侧 sysfs config 写 EPERM（vfio-pci 绑定），但 host 读到的 COMMAND 已是 guest 写入值，说明写确实到了设备。GB202 的 PBI 是“有 cap、无服务”的 stub；驱动走 DVSEC3 PDI（`osapi.c:342` 仅在 DVSEC3 PDI 返回 NOT_SUPPORTED 时才调 PBI）。暂关（除非 suspend/FLR 另有状态）。
- 工具：guest `/root/pbi`（源码 `/root/pbi.c`）。

**PLM 0x1FA7CC**
- fresh pre-driver：`0xAD00BC=0xFF`（FSP 完成）；WPR1/WPR2 ADDR：1FA81C=0x7ffffe00/1FA820=0，1FA824=0x7ffffe00/1FA828=0（WPR2 down），1FA82C=0x000ffff0；0x1103C4/0x8403F8=0xbadf4100（拒绝）；0x590=0。
- PLM 0x1FA7C4/C8/CC 读均为 **0x0884cb8f**；写 0x1FA7CC=0x0884cb8e 后读回仍 0x0884cb8f → **PL0 写被静默丢弃**；同值写无变化。正常 pre-driver 状态不能打开 WPR2 ADDR 写；仅剩 suspend（GSP halt）/FLR 窗口未测。
- 工具：guest `/root/bar0rw`（64MB BAR0 mmap 读写，源码 `/root/bar0rw.c`）。

**Agent 报告已落盘**：`agents/vbios-devinit.md`（C42 判假；PBI/SMBPBI 等排序）、`agents/dma-mmu-mailbox.md`（C1–C12）、`agents/feature-delta.md`（CC 0x590、615 FMC ABI、DMEM log 等）、`agents/sec-parsers.md`（ACR boot params 长度/offset/carveout、615 ABI、radix3 ELF 结构 fuzz 等）；pmu-engines 待回。

## 2026-12-03（晚4 补10）：阶段总结与希望评估（5 agent 报告 + 首批新面实测）

**本轮新增关闭**
- **C42 vBIOS：假**。GB202 开源驱动不读 ROM（`_395e98` stub）；devinit 由 FSP 从 ROM 自执行；主机在 FEAT 锁前无输入面；vBIOS 版本来自 GSP-RM。
- **PBI config postbox：有 cap 无服务**。0x9c cap 存在，mutex 可写，但 GET_CAPABILITIES 在 fresh pre-driver 和 615 驱动态均不响应；host 写 EPERM。GB202 上为 stub。
- **PLM 0x1FA7CC：正常 pre-driver 态 PL0 写免疫**（写 0x0884cb8e 读回 0x0884cb8f）；WPR2 此时 down。仅 suspend/FLR 窗口未测。

**仍然开着、且成本/收益较好的面（按建议执行序）**
1. **ACR boot params 细粒度**（gspRmDescSize 0/8/0xF8/0x100/0x108/0x180/0x200/0x1000、gspRmDescOffset、target、wprCarveout*）：595 原生 harness 现成；FMC 在鉴权前解析，长度/偏移类 bug 的最佳便宜入口。
2. **CC 强制**（PMC scratch 0x590 宿主可写 + `RmConfidentialCompute` + CC FMC）：现有 595/615 栈即可；旧的 0x8f 结论没开 CC 模式，不算否证；3–5% 到 PL3，15–25% 到 SPDM。
3. **615 新 FMC ABI**（magic `'FMC '`、host `size`、bIcuEnabled/bScrubCbcSr）：615 原生栈已就绪，需移植 harness；新 size 字段是 copy-length 类 bug 的最佳候选。
4. **SMBPBI（FSP NVDM 0x18）**：SMBPBI 的 REGISTER_ACCESS/WP_MODE；需搭裸 EMEM 发送器；若 FSP 转给 PMU，就是“PMU 代写寄存器”的直路，5–15%。
5. **radix3 ELF/程序头/manifest 结构 fuzz**（明文镜像；0xaff 前解析）；booter image 的 TOCTOU 亦未测。
6. **FLR 后 WPR2 残留**（不走驱动 teardown 的裸 FLR）：若拿到 FMC 明文，可直接解锁已知的“SR 宿主可控写 + PL3 解析”通道。
7. **强制 non-FSP BootROM 路径**（BCR DMAADDR/offset/target 全宿主控）。
8. 其余：COT frtsSysmemSize/frtsVidmemOffset 布局矩阵、WprMeta crash queue PA、SEC2 DMEM 写窗口、OOB/therm 小面。

**希望评估（诚实、主观）**
- 硬门没变：FEAT/PLM 只认 PL3；WPR2 宿主读写被防火墙；FMC（签名+加密）是唯一现实的 PL3 载体。
- 单条最值得押：**SMBPBI**（5–15% 直接寄存器写，若成可能是绕过 FEAT 的捷径）与 **CC 强制**（3–5% PL3，15–25% SPDM）。
- 结构潜力最大：**FMC 预鉴权解析**（boot params 长度/offset/carveout、615 新 size/magic、radix3 ELF 结构）。单条 4–10%，但可 fuzz 空间大。
- 组合估计：本轮候选里至少一条给出“PL3 代码执行或 PMU 代写”的概率约 **25–35%**；直接写成 FEAT_OVR_PLM/SS0/SS1 的概率约 **10–15%**。若 FLR WPR2 拿到 FMC 明文，SR 通道会把上限显著抬高。
- 若便宜的面全部阴性，剩余是深 fuzz FMC 解析器/强制 BootROM，成本与风险上升；不建议 flash/PBI 方向。

**下一步**：595 原生 descSize 细粒度 + carveout/target → CC 0x590 → 615 harness（新 ABI + DMEM log）→ SMBPBI 工具 → FLR/强制 ROM（视结果）。pmu-engines agent 报告待回。

## 2026-12-03（晚4 补11）：第 5 个 agent（PMU/引擎）并入——无直接 PL3，新增 3 个可测面

**已关（重申）**：GB202 PMU block 0x8F4000（legacy 0x10A000 是毒化 stub）读屏蔽；FECS/GPCCS 在旧地址无 falcon；SEC2 空/IMEM 屏蔽；vBIOS devinit 表是 HS 鉴权。没有可信的直接 PL3 解锁。

**新增候选**
1. **`bInstInSysMode`**（FMC boot params，驱动从不设置；偏移 595/610=0x25，615=0x5D）：我们已在原生 595 上测过 =1（boot 正常、WPR2 寄存器不变），但“若 FMC 真的把执行移到宿主可写 sysmem，则 radix3 TOCTOU 在执行层复活”未测；0.5–1 天，2–3% 到 PL2 原语/低 PL3。
2. **615 `ucodes_ga10x.bin`（NVUCODES）**：host 提供、经 `bindataArgs` 作为 radix3 交给 GSP-RM；与 gsp.bin 的唯一配对是公开 64-bit 文件名 fingerprint（615 GSP-RM 内 0x10AEB30），entries 24B `{size,compSize,0,0,flags,relOffset}`；615 有 205 个非零 entry，620 有 864 个+明文描述符。无签名校验的证据；host→PL2 code/data 面，1–2 天。
3. **WprMeta `pmuReservedSize` @0xF4**：host 置 ~0x1941000，FMC 用它给 PMU 预留；我们的矩阵和前人 harness 都没测；0.5 天，2–4%。
4. GR context patch buffer：前人只解析未改；host-edit 可到 PL2 GR-domain write。

**修订后的希望**：新增面主要是 PL2（bInstInSysMode/ucodes/GR），不直接写 FEAT；直接 PL3 的希望仍由 SMBPBI、FMC 预鉴权解析、FLR WPR2 主导。组合估计维持 25–35%（至少拿到 PL3 或 PMU 代写），直接 FEAT/SS 10–15%。建议下一步先做两个 one-boot falsifier（bInstInSysMode 深测 + pmuReservedSize），再做 NVUCODES consumption。

## 2026-12-03（晚4 补12）：总状态卡（供后续会话/交接）

**目标**：在 RTX 5090（GB202，VFIO guest，无 SB）上取得 PL3 执行（FMC/ACR），写 FEAT_OVR_PLM(0x823804) 与 SS0/SS1(0x82381c/0x823820)。硬门：FEAT/PLM 只接受 PL3 写；PL0/PL2 写静默丢弃；WPR2 宿主读写被防火墙；FMC 镜像经 FSP 的 SHA-384+P-384+fuse key 鉴权。

**台架资产**
- 580.173.02：`/root/src580`（含 BF16 harness + FMC/booter/fwskip 注入；固件 `.580` 备份）；595.99.02：`/root/src595`（含 WPR harness）；615.78.08：`/root/src615`（原生，未打 harness）。
- 固件：`/lib/firmware/nvidia/{580.173.02,595.99.02,615.78.08}/`（615 需 gsp_ga10x.bin + ucodes_ga10x.bin）。
- 工具：`praminread/scan/write/mon`、`bar0read`、`bar0rw`、`gpuopen`、`pbi`；脚本 `exp*.sh`、`exp595.sh`、`exp615.sh`、`expm.sh`；宿主 `vmup.sh`。
- 关键坑：多 registry 用分号；失败 FMC boot 后必须宿主 vmup；大文件走 9p（ssh 上行 ~0.15MB/s）；bench 直连 `download.nvidia.com`；.run 是 Makeself+zstd（615 的 ucodes 在 tar 后部，需整包）。

**已关闭（本阶段新增）**
- C42 vBIOS：GB202 驱动不读 ROM（`_395e98` stub），devinit 由 FSP 从 ROM 执行 → 假。
- PBI config postbox：cap 存在（0x9c）但 GET_CAPABILITIES 无响应（fresh/驱动态）→ stub。
- PLM 0x1FA7CC：正常 pre-driver 态 PL0 写免疫；WPR2 此时 down。
- 此前已关：COT/FMC 签名变异、radix3 TOCTOU 执行层、SR 无 WPR2 写、resume COT 字段、跨版本 FMC 重放（版本耦合）、错误态 WPR2。

**开放面（主观概率，按直接 PL3/PLM 排序）**
1. SMBPBI（FSP NVDM 0x18 REGISTER_ACCESS/WP_MODE）：5–15% 直接寄存器写；需裸 EMEM 发送器。
2. FMC 预鉴权解析：boot params descSize/offset/target/carveout（只测过 0x2000）、`pmuReservedSize@0xF4`、615 新 ABI（magic `'FMC '`/host size/bScrubCbcSr）、radix3 ELF 结构 fuzz；4–10%。
3. FLR 后 WPR2 残留（不走 teardown）：3–5%，拿到 FMC 明文即解锁 SR 通道。
4. CC 强制（PMC scratch 0x590 宿主可写 + CC FMC/SPDM）：3–5% PL3，15–25% SPDM。
5. 强制 non-FSP BootROM 路径（BCR DMAADDR/offset/target）：3–6%。
6. PL2 面（不直接写 FEAT）：bInstInSysMode 执行层 TOCTOU、615 NVUCODES（仅公开 fingerprint 配对）、GR context patch。
- 组合：至少一条给 PL3 或 PMU 代写 **25–35%**；直接写 FEAT/SS **10–15%**。

**下一步（建议顺序）**
1. 595 原生 harness 加 `pmuReservedSize@0xF4` case；descSize 细粒度（0/8/0xF8/0x100/0x108/0x180/0x200/0x1000）+ carveout/target。
2. CC 0x590 强制（595/615 + RmConfidentialCompute/CC 镜像）。
3. bInstInSysMode=1 深测（radix3 hash 后翻字节，看执行是否跟随）；615 NVUCODES 消费测试。
4. 615 harness 移植（新 ABI + DMEM log 0x06）；SMBPBI 工具/framing 矩阵。
5. FLR 后 WPR2 残留；必要时强制 ROM 路径。

**报告索引**：`agents/vbios-devinit.md`、`agents/dma-mmu-mailbox.md`、`agents/feature-delta.md`、`agents/sec-parsers.md`、`agents/pmu-engines.md`。

## 2026-12-03（晚5 补13）：SMBPBI 双传输阴性；CC 强制阴性；ACR 参数细粒度首测

**SMBPBI：两条传输都阴性，基本关闭**
- **物理 SMBus 不可达**：host（AMD FCH）i2c-0..4 全扫。i2c-1 只有 DIMM/板载传感器（0x48–0x4B、0x4F、0x70–0x73）；i2c-2/3 全空；i2c-0/4 空。0x2D/0x50 在所有总线上都没有设备 → x16 槽 SMBus 没有接到 host（消费级主板），物理 SMBPBI 路不存在。
- **FSP in-band 的 0x18 是 RX-only**：`NVDM 0x18` + 合法 SMBPBI 命令（GET_CAP_DWORD `0x80000001`、GET_WP_MODE `0x80000017`、SET_MASTER_CAPS `0x8000000A`）试了 framing `[cmd]`、`[taskId][cmd]`、`[taskId][0x18][cmd]`、`[taskId][0x18][0][cmd]`，以及 bit31 清零、taskId=0、单字节 opcode；pre-driver 与 595 驱动加载后**全部无响应**。同一时刻 CAPS `0x16` 正常（sub 0x20 → `c0000000 1510de7e 00000001 00000016 00000000 00000020`），FSP scratch `0xFF` 不变，CMDQ 回到 0/0 → FSP 消费了包但不应答。驱动源码 `kern_fsp_gh100.c:486` 把 `0x18` 当“命令响应”处理，且驱动从不发送该类型。
- **PBI postbox 已死**（补9）。剩余只有 SEC2 EMEM 通道未试；SEC2 的 NVDM handler 同样把 `0x18` 当响应（`kernel_sec2_gb20b.c:365`），先验极低。
- 工具：guest `/root/fspcmd`（resource0 mmap；EMEMC/EMEMD、CMDQ/MSGQ、caps/send/smb/regs；写 dword i 用 offset=i+1+AINCW 补偿）。

**CC 0x590 强制：阴性**
- BAR0 0x590 读 0；写 bit0=1 后读回仍是 **0**（PL0 写被丢弃/硬连 0）。非 CC 卡的 CC strap 不能由 host 改。
- 仅靠 registry `RmConfidentialCompute=1;RmConfComputeSpdmPolicy=1`，驱动仍进入 CC 软件路径（BOOTPARAMS `regkeys=0x41` = CC|NVLE）：t=74 s `_kgspEstablishSpdmSession: Timeout waiting for SPDM Responder to initialize!` + `Failed to establish session with SPDM Responder!`；t=134 s `kfspWaitForResponse: FSP command timed out`（COT 已发：version=2,size=0x35c,frtsVidmemOffset=0x10560000/size=0x100000），随后 cleanup 也超时 0x65，FSP 挂死，需 FLR 恢复。
- 结论：这张非 CC 卡上 SPDM responder 不启动；CC FMC/SPDM 路径不可用且会挂 FSP。CC 方向关闭（0x590 读回 0 已否定“硬件可强制”）。

**ACR boot 参数细粒度（595 原生，每 case 前 FLR）**
- **恢复流程（重要）**：kill qemu → `echo 0000:01:00.0 > vfio-pci/unbind` → `echo 1 > /sys/bus/pci/devices/0000:01:00.0/reset`（FLR）→ `vmup.sh`。普通 vmup 不清跨 insmod 的 WPR2-up 脏状态；FLR 后 clean boot `open fd=3`。FLR 后 dmesg 有 `vfio-pci ... reset done`。
- **descSize（case 20）**：0xF8 → 0x824；0x108 → 0x824（0x2000 已知 0x824）。全部干净拒绝并自动 retry 正常启动 → FMC 对 descSize 做**精确 0x100 检查**，没有截断/越界窗。关闭。
- **wprCarveoutSize=0x4000000（offset 0，case 22）** → 正常启动，WPR2 regs 与 stock 一致（`07e75e00/07f4a000/000ffff0`）。
- **wprCarveoutOffset=0x4000000（size 0，case 21）** → 正常启动，WPR2 同上。
- **target=2（case 19）** → 正常启动，WPR2 同上；说明 target 单独不会改变 WprMeta 读取的地址语义（或 FMC 忽略 target）。
- **pmuReservedSize=0（case 29）** → FMC 接受（scratch 0），但 GSP-RM init RPC 返回 `NV_ERR_INVALID_ARGUMENT`，驱动报 “unexpected WPR2 already up”，RmInitAdapter 0x62:0x40；字段被消费且改动布局，但第一道校验在 PL2 GSP-RM，不是 PL3 原语。需 FLR。
- 观测补充：驱动成功 boot 后 **PLM 0x1FA7CC 读 `0x00008b8f`**（pre-driver 是 `0x0884cb8f`）；0x1FA7C4/C8 仍 `0x0884cb8f`。

**台架/工具改动**
- guest 新增 `/root/fspcmd`、`/root/run_guest_case.sh`；host 新增 `/root/vm/runcase.sh <case> <lo> [hi]`（guest sync → FLR → vmup → guest case run）。
- `exp595.sh` 加 `pkill -x gpuopen`（gpuopen 会 sleep 150 s 持设备，挡住 rmmod → insmod 报 File exists）。
- 坑：host runner 杀 qemu 前必须 guest sync（否则新写脚本/源码丢）；调 guest 脚本用 `sudo sh`（直接执行报 command not found）。

## 2026-12-03（晚5 补14）：guest 触发 FLR 的 WPR2 残留实测——阴性

**方法**：595 原生栈 clean boot（case 0，open fd=3）后，guest 运行 `flrwatch`：mmap BAR0，记录 WPR2_ADDR_LO/HI/PLM 与 PRAMIN 采样，fork 轮询线程，主线程写 guest config 的 PCIe Device Control FLR bit（cap 在 0x60，不在标准 cap 链里；Device Control 0x68，写 0x8000），轮询线程捕捉寄存器变化后立即 dump 旧 WPR2 范围。

**实测**
- boot 后 WPR2 范围：base=0x07e75e0000，end=0x07f4a00000，size=0xd420000（≈222 MB）。pre-FLR PRAMIN 采样（base/+0x1000/+0x100000/mid/end-0x1000）全部是 firewall fill `00 ac d0 ba`（0xbad0ac00）。
- 写 FLR bit 后（t=60.4948）寄存器立刻变化：**lo=0x7ffffe00, hi=0, sz=0x000ffff0, PLM=0x0884cb8f**（回到 reset/pre-driver 值）。同一时刻旧 WPR2 范围的所有采样变为 **全 0**（nz256=0），不是 fill、不是 0xdeaddead、也不是真实数据。
- 4 s 后仍为 lo=0x7ffffe00/hi=0，全 0。
- PRAMIN 通路本身确认在工作：base 寄存器 0x10FD40 写 0x1000 可读回 0x1000；但窗口读（PA 0x10000000 等）返回 0。pre-FLR 的 fill 证明同一通路能读；post-FLR 旧 WPR2 全 0 → 要么 FLR/FSP 已把该范围清 0，要么 reset 后 decode 变了。
- guest dmesg **没有** reset/oops 事件，nvidia 驱动仍认为设备在（QEMU/vfio 在 host 侧做了 FLR，未通知 guest）。

**结论**：裸 FLR 后 WPR2 地址寄存器回到 reset 值，但旧 WPR2 范围没有可读的 FMC/GSP 明文残留（全 0）。按 C2 的否证条件（fill/0xdeaddead/0 都是阴性），**FLR 后 WPR2 明文残留路径关闭**（至少通过 PRAMIN 读；若将来有独立的 FB 已知页可证明 decode 有效，可再复核，但优先级低）。工具：guest `/root/flrwatch`。

**备注**：guest 触发 FLR 后驱动与硬件状态不一致，必须 host kill qemu→unbind→reset→vmup 恢复。

## 2026-12-03（晚5 补15）：prior-art sweep（外部进展审计）与剩余面修正

**报告**：`agents/prior-art-sweep-2026-12-03.md`。本地 bf16 clone HEAD `f8d70e2`（2026-11-26 后 upstream 无新提交）；公开源检索到 2026-12-03。

**关键发现**
1. **SMBPBI**：公共证据也弱。OpenUBMC 2026-03-30 实测零售 5090 不答 SMBus Post-Box；驱动只把 `NVDM 0x18` 当响应（无 host 请求构造器）；没有 FSP 转发的证据。只剩 FSP **EMEM channel 4（PMU/SOE）**未试（低先验）。
2. **SR 完整性**：我们“无完整性检查（只保密）”的判断**过强**。公开 535 头文件 `GspFwSRMeta` 的 128 B `internal[32]` = HMAC(descriptor) + `wprMetaHash`/`heapFreeListHash`/`dataHash`（跳过 free heap chunks）。这正好解释我们的 0xa6（descriptor invalid）、0xa8（live data changed）和“零页被接受”（free chunk 排除）。**SR 篡改需 HMAC key → SR 路线关闭**。
3. **615 FMC boot ABI 是最好的未测解析面**：595→615 从 88→256 B，magic `'FMC '`/size、`bIcuEnabled`/`bScrubCbcSr`、`pagingConfig` 复用旧 padding 且无 rev bump；无任何硬件测试。另：`gspRmDescOffset` 跨页、`target`、`pmuReservedSize` 未测；`wprCarveout*` 被 nova-core 注释判为 Blackwell FSP 期望 0 → 我们的 null 结果符合。
4. **裸 FLR WPR2 残留是条件依赖的**：公开 2026 报告（NVIDIA forum 386790、issues #1442/#1080）称 **unclean GSP shutdown** 后 WPR2 可 survive FLR；没人读内容。我们的 guest-triggered FLR（driver/GSP 活着）读到全 0，是另一种状态；stale 状态可再试一次，但收益只是可能的 FMC/GSP 明文。
5. **强制 non-FSP BootROM 被 PL0 否**：公共 GB202 观察整个 PFALCON2 block（`BCR_CTRL`/`RISCV_CPUCTL`/IMEM/DMEM）读 `0xBADF5040`（PRIV_VIOLATION），只有 EMEM/queue 活；GB20x 无 Falcon booter → 关闭。
6. **CC**：NVML/公共分析倾向 GeForce 无 CC fuse；我们的 0x590 读回 0 + SPDM responder 超时一致。
7. **没有任何公开的 FEAT_OVR_PLM 写成功**；2026-12 无 PL3 进展；bf16 仓库自 11-26 无更新。

**真正未试（报告列表）**：615 FMC ABI；ACR `descOffset`/`target`/`pmuReservedSize`；radix3 ELF/PH 结构 fuzz；完全独立的第二签名 buffer；CC forcing（我们已做，阴性）；bare-FLR WPR2 内容（stale 状态）；crash queue PA；`frtsSysmemSize`；NVUCODES/BMSAI/GR（PL2）；channel-4 SMBPBI；620 `flags`/`SEC2_UCODE_SIDE_LOAD`/`gspTdispParams`。

**修正后的概率**：SMBPBI/CC/BootROM/SR 关闭 + FMC descSize/carveout/target 已测 → 剩余软件面合计约 **5–8%** 拿到任意 PL3 或 PMU 代写，直接 FEAT/SS 约 **2–4%**。615 ABI 单条约 3–6%。

**下一步建议**：先做 615 ABI harness（1–2 天；否证条件：magic/size/bIcu/bScrub/paging 全部 clean refusal → 关闭）；可选的 stale-WPR2 残留重测（unclean kill 后 host FLR，立即 PRAMIN 扫）；若都阴性，软件路线收束，转环境（BMC 物理 SMBPBI / 数据中心 SKU 的 CC/SPDM）或归档负结果。

## 2026-12-03（晚5 补16）：剩余面深度重扫——新路线清单、判据与优先级

**最大的新发现：PFSP 不是只有 channel 0**
- `dev_fsp_pri.h`：8 组 EMEM（`EMEMC(i)=0x8F2AC0+8i`、`EMEMD(i)=0x8F2AC4+8i`）、8 组 CMD queue（`QUEUE_HEAD(i)=0x8F2C00+8i`、TAIL +4）、8 组 MSG queue（`MSGQ_HEAD(i)=0x8F2C80+8i`、TAIL +4），i=0..7。
- 公开 nv525 `fsp_nvdm_format.h` 注释：**RM 在 EMEM channel 0，PMU/SOE 在 channel 4（1 KiB at offset 4096）**。
- 我们（和 bf16）所有 FSP 交互都在 channel/queue 0；PMU/SOE 的 channel/queue 4 从未被访问。EMEM/queue 寄存器在 host 可读写的 PFALCON 窗口内（PFALCON2/BCR/IMEM/DMEM 被 `0xBADF5040` 挡，EMEM/queue 活着）。

**新路线（按 新意×便宜×希望 排序）**

*A. 新传输/路由*
1. **EMEM channel 4（PMU/SOE）→ SMBPBI**（~1 h，2–5%）：`EMEMC(4)=0x8F2AE0/EMEMD(4)=0x8F2AE4`、`QUEUE4=0x8F2C20/24`、`MSGQ4=0x8F2CA0/A4`（也试 `EMEMC(0)+BLK=4`）。先读队列状态，再发合法 `NVDM 0x18 GET_CAP_DWORD/GET_WP_MODE`；只读，不要 REGISTER_WRITE。风险：PMU 是安全处理器，错误包可能挂死；FLR/vmup 未必清，最坏宿主重启。
2. **MCTP/SEID 路由**（~1 h，低）：`kfspNvdmToSeid_GH100` HULK→SEID 0、INFROM→SEID 1；裸包默认 SEID 0，补合法 MCTP 头（SOM/EOM/SEID/tag/seq）可能打开只对特定 SEID 的服务或修正 SMBPBI 路由。
3. **Host UEFI 变量 / GPU UEFI runtime**（离线 0.5–1 d，2–4%）：宿主 efivars 有 NVIDIA 变量 `DeploymentModeNv-97e8965f…`、`ApSyncFlagNv-ad3f6761…`、`MFlashVersionVariable-fd6b0489…`（共 121 个 efivars）。先读内容和 nv-uefi 文档；若 lockdown 允许写且变量非安全关键，改一次看下次 POST/驱动行为（需宿主重启）。vGPU 的 NV_PPRIV 熔断大概率仍挡。

*B. 未试的 host 控制字段/组合*
4. **FMC 头长度字段竞态（C20 靶心）**（0.5–1 d，5–10%）：翻 `bodySize@+4`/`codeSize@+0xC`/`dataSize@+0x14`，在哈希（~33–42 ms）后、第二遍解密/解析（~42–85 ms）前；若第二遍是无完整性流式解密，FMC 的 PL3 解析器会用错误长度拷贝/分配 → Ada BooterLoadUcode 类溢出。判据用填充区对照：干净态下翻填充区也出 `0x177` → 全局校验，关；填充区干净、头字段异常 → 无完整性，继续。
5. **COT `frtsSysmemSize` + `bInstInSysMode`**（0.5–1 d，3–5%）：prior art 只测 vidmem FRTS；sysmem size 从未变过。把 FRTS 指到 host sysmem、给非零 size，叠加 `bInstInSysMode=1`；若 FMC 把 GSP-RM/状态 stage 到 host 可读 sysmem，是新的明文泄漏/可篡改面。两字段都不在 COT 签名覆盖内。
6. **WprMeta crash queue PA**（0.5 d，2–4%）：`sysmemAddrOfCrashReportQueue`/size 指到自己控制的 host buffer，触发 FMC/GSP-RM 错误，读回 crash dump；可能泄漏状态，也可能因地址/长度未校验成为 GPU→host 写原语。
7. **615 `bScrubCbcSr`/`bIcuEnabled`（比 magic/size 更值得）**（1–2 d，3–6%）：`bScrubCbcSr=FALSE` 冷启动强制 warm 分支，可能跳过 CBC SR 擦洗/重新校验；`bIcuEnabled=1` 在无 ICU fuse 时选另一条认证路径。先移植 615 harness 测这两个字段。
8. **FMC `gspRmDescOffset` 跨页/非对齐**（0.5 d，1–3%）：descSize 精确 0x100，但 descOffset 未单独变过；描述符放页尾、size 0x100，看字段读取是否跨页进下一页。
9. **SR free-chunk smuggling**（1–2 d，2–4%）：公开 535 `GspFwSRMeta` 的 HMAC/hash 跳过 free heap chunks；这些 chunk host 可写、无完整性保护。若 FMC restore 消费 free chunk 内容，或 GSP-RM 把它当已分配使用，就是完整性旁路。

*C. 长线*
10. **615 `ucodes_ga10x.bin` 消费/注入**：host 供给、只有公开 filename fingerprint 配对；但它是引擎 uCode（FECS/GPCCS 等），不是 GSP-RM CPU；拿到的是引擎级 PL2，不是直接 FEAT。1–2 周，低。
11. **620 BMSAI 强制模式 / `SEC2_UCODE_SIDE_LOAD`**：新 host 控制位，1–3%；需 620 栈。
12. **FSP 未文档化服务**（UEFI_RM/PRC/ROMREAD；HULK/FW_UPDATE）：格式未知；UEFI_RM/PRC 可只读探；HULK/FW_UPDATE 有熔丝/闪存写风险，不建议在这张租卡上乱发。
13. **Stale-WPR2 残留重测**（unclean GSP shutdown 后 FLR）：信息收集，收益是可能的明文。

**建议顺序**：channel 4（1 h）→ FMC 头字段竞态（1 d）→ frtsSysmem+bInstInSysMode（0.5–1 d）→ crash queue PA（0.5 d）→ 615 bScrub/bIcu（1–2 d），UEFI 变量离线并行读。前四条都是“新面 + 便宜 + 明确判据”；若全阴性，host 可触面基本到底。

**修正概率**：新面把“任意新原语（PL3/PMU 写/明文泄漏）”合计从 5–8% 抬到约 **10–15%**；channel 4 和 FMC 头竞态占大头；直接 FEAT/SS 仍低个位数。

## 2026-12-03（晚6 补17）：EMEM channel 4（PMU/SOE）实测关闭；ch0 EMEM 跨 FLR 残留观察

**结论：A1 关闭，而且不是未试——bf16 已从 host 和 GSP 两侧测过，硬件防火墙挡死。**

- 工具：新写只读探针 `/root/research/gb202/fspch.c`（guest 编译到 `/tmp/fspch`），映射 BAR0，扫 8 组 EMEMC/EMEMD（`0x8F2AC0+8i`/`+4`）、8 组 CMDQ（`0x8F2C00+8i`）和 MSGQ（`0x8F2C80+8i`）；只写 EMEMC 的 AINCR 读指针，结束恢复。台架 = FLR 恢复后的 fresh pre-driver guest（nvidia 未加载，0xAD00BC=0xFF）。
- 本卡实测：
  - ch0：QH/QT/MH/MT 全 0；EMEMC=0x0200001c（AINCR+off7），1 KiB 读到真实数据：[0..6]=`c0000000 1510de7e 00000001 00000020 00000000 014d454f 00020000`（NVDM 0x15 响应，cmdNvdmType=0x20=clock-boost 能力查询），另有 10 个高熵 dword [133..142]、[215]=0x271f7000/[216]=1。
  - ch1..3：EMEMC=0；EMEMD 全 `0xdead5ed0`（dummy/unimplemented，bf16 08 已定义）。
  - ch4..7：EMEMC/EMEMD 读 `0xbadf5720`（host BADF 哨兵）；写 EMEMC(4)=AINCR 读回仍是 0xbadf5720 ⇒ 写被丢弃。
  - 别名验证：ch0 BLK=16（字节 4096）全 `0xdead5ed0`；ch4 BLK=16 全 `0xbadf5720` ⇒ 不存在“ch0+BLK 指向 PMU/SOE 窗”的通路。
- 前人证据：bf16 `specs/03_register-map.md:651`、`specs/07_memory-and-host-access.md:288`、`tools/direct-probe/README.md:225` 已记录 host ch4–7=`0xBADF5720`、GSP ch1/2/4/6/7=`0xBADF5723`、ch3/5=0/`0xdead5ed0`。即 PL0 与 PL2 两侧都挡；ch4 队列寄存器虽读 0，但没有 EMEM 数据通路，构不成 NVDM 请求。prior-art 报告“ch4 是唯一未试 framing”不成立。
- 副产物：ch0 那条 CAPS/clock-boost 响应在 guest 未加载驱动的本轮仍在，强烈提示 **PFSP EMEM（至少 ch0 的 1 KiB）不被 FLR/vmup 清空**，是上一驱动会话的残留；[133..142] 高熵 dword 来源未定，不是当前可用原语，但可做一个便宜实验（写已知图案→FLR→读回）确认持久性。
- 基建：vmup 后 9p 不自动挂载，需 guest `sudo mount -t 9p -o trans=virtio,version=9p2000.L hostnv /mnt/hostnv`；guest `/root` 不可直写，编译到 `/tmp`。
- 概率修正：补16 的 10–15% 中 ch4 贡献约 2–5%，扣除后约 **8–12%**；A 组只剩 MCTP/SEID 与 UEFI 变量。下一步按序：FMC 头字段竞态——晚3 已有 anchor7+FAST 竞态台架和 0x177/+85 ms 脏态观测，先做“填充区对照”判 0x177 是全局校验还是 PL3 崩溃。
- **对 FMC 头竞态前提的修正（重要）**：晚3 自己的数据里，干净态翻转 > 第一遍哈希(X) 时响应恒为 ~43.3 ms 且执行原明文；`0x177`+85 ms 的“第二遍”只在长时间失败后的脏 FSP 态出现，宿主重启后同样延时全部变干净。也就是说正常冷启动可能**没有第二遍解密/解析**，头部字段在 42–85 ms 的可用竞态窗口可能根本不存在；补16 给这条 5–10% 可能偏高。做之前应先用填充区/头字段在干净态做 43→150 ms 延时扫描，确认是否存在“哈希后仍被消费”的窗口，再决定是否投入 580 race 重建。

## 2026-12-03（晚7 补18）：615 表面清扫——ICU/scrub/magic/size/DMEM-log 全阴

- 台架：guest 615.78.08 原生栈（`/root/src615`），新增 `BF16FmcCase/BF16FmcVal` 覆盖 boot params：1=`bIcuEnabled`、2=`bScrubCbcSr`、4=`size`、5=`magic`、6=`reserved0`、7=`gspRmDescSize`；填完打印实际值。host `/root/vm/run615.sh`、guest `/root/run_guest_615.sh`，每个 case 前 kill qemu→unbind→FLR→`vmup.sh`。
- Baseline：`OPEN fd=3`；打印 `magic=20434d46 size=256 icu=0 scrub=0`。
  - **scrub 默认就是 0**（源码注释称 coldboot/FLR 应为 true）。本 VM/FLR 状态下 `gpuRequiresCbcSrScrub_GB20B` 走了 GC6-exit/PM-resume 的 skip 分支，所以“跳过 CBC SR 擦洗”已是默认状态，`bScrubCbcSr=0` 不是新增杠杆。
- **ICU=1**：`OPEN fd=3`，无 FMC 错误；字段被设置但不影响 stock 镜像启动。是否改变 auth 需要配篡改镜像才能判定，未做。
- **magic=0**（size=256）：`OPEN fd=3` → FMC 冷启动路径不校验 magic。
- **size=0xFFFF**（magic 有效）：`OPEN fd=3` → size 也不作为长度/版本被消费（至少不影响启动）。
- **descSize=0x2000**（case7）：`Fatal GSP-FMC Error: version=0x1, partition=0x1, error code=0x824`，4 次重试后 `OPEN fd=-1`；与 595 一致，BAR0 0x14DC=0x12000824。
- **C3（FSP DMEM log 0x06）615 阴性**：
  - 直接工具 `fsplog`（MCTP IANA type 0x7f、vendor 0x1647、cmd 0x06、msgVer1、session 0xFF）在 pre-driver 无响应；同一时刻 `fspcmd caps` 正常返回 `c0000000 1510de7e 00000001 00000016 00000153`，EMEM 队列本身没问题。
  - 给 615 驱动 FMC error 分支加 `kfspDumpDebugState_HAL`：dump 正常运行，打印 FSP microcode v4.76 与 CMS2 Log；DMEM 命令在 5 ms 和 1 s 超时下都 `FSP command timed out`。
  - 在 GSP-RM 成功启动后（`GSP FW RM ready`）再调 dump：`OPEN fd=3`，仍 `FSP command timed out`。
  - 结论：本卡 615 FSP v4.76 不服务 IANA 0x06（或该板上无 DMEM log 端点）；C3 需要 620 FSP 再验。本地已有 620.73.04 源码 tag 与 `firmware/gsp_ga10x.bin`，620 代码保留同一 0x06/5 ms。
- CMS2 log 48 B 已捕获（`dmesg_b615dump*.log`），全为结构化事件码（0x9f/0x175/0x1db/0x177 等），未见明文/密钥。
- 影响：615 的 C1（magic/size 长度字段）与 C6（ICU/scrub）静态面关闭；C3 在 615 关闭。615 只剩 PL2 向的 C4 ucodes/C5 paging/C8 vGPU。项目合计概率进一步下调到约 **5–8%**（frtsSysmem、crash queue、SR free chunk、620 C3 为主）。脚本/工具：`patch615_bootparams/magic/desc/dump/healthydump/dmemtimeout.py`、`build615.sh`、`run615.sh`、`run_guest_615.sh`、`fsplog.c`、`cleanboot.sh`、`run615healthy.sh`。
- **重要更正：620 栈不能救 C3。** FSP 与 GSP BootROM 是 **immutable ROM**（bf16 `specs/01_boot-chain.md:17,61`；`experiments/07_plaintext-corpus.md` 07.2 确认驱动包不发布 FSP/BootROM 镜像）。620.73.04 驱动只更换 FMC/GSP-RM，不会改变卡上的 FSP v4.76；DMEM-log 端点由 ROM FSP 决定，所以 0x06 在本卡是硬关闭，搭 620 栈也无法验证。620 栈只剩驱动侧 BMSAI/`SEC2_UCODE_SIDE_LOAD`/flags/paging（1–3%），不再优先。扣除 620 C3 后，剩余面合计约 **4–7%**；下一项转到便宜的 595 host 字段：COT `frtsSysmemSize`+`bInstInSysMode`，然后 WprMeta crash queue PA。

## 2026-12-03（晚8 补19）：强制 sysmem FRTS 打开 → FSP 把当前卡 vBIOS/GFW image 写进 host 可写 sysmem

**这是本次会话最重要的新面：C42 vBIOS 路线的 TOCTOU 复活点。**

- **为什么以前没看到 sysmem FRTS**：595 的 `kfspPrepareBootCommands_GH100` 只在 `!PDB_PROP_KFSP_DISABLE_FRTS_SYSMEM` 时分配 1 MB host sysmem FRTS、填 COT `frtsSysmemOffset/Size` 并 program PBUS FRTS 地址。该 property 在 **PF_KERNEL_ONLY / VF**（我们的 open-module 配置）被 NVOC HAL 默认置 TRUE（`g_kern_fsp_nvoc.c:254`；`rmVariantHal` VF|PF_KERNEL_ONLY），所以 stock 下 `pSysmemFrtsMemdesc` 根本不分配、`frtsdiag md=0`。open-module + VFIO 台架正好落在这个分支。
- **强制打开**：registry `BF16FrtsSys=1` 改写 `kernel_fsp_gh100.c:1378` 的条件（`(osReadRegistryDword(...,&data)==NV_OK && data==1) || !property`）。595 原生栈 + FLR/vmup，boot 仍 `OPEN fd=3`。
- **buffer 内容**（boot 尾部 kernel mapping 直接读，`BF16DumpFrts=1`）：
  - 1 MB buffer，前 4 KB `nz=3090`，GFWI header：`49574647 00000001 00000028 00000017 00000000 00000100 0000008c 00000044 00002700 0006fe00`。
  - vBIOS 本体从 **0x2700** 开始（`55aa`），`IBM VGA Compatible` @0x271e，board string `GV-N5090AORUSM ICE-32GD/F1/11A5` @0x33e0，`Version 98.02.2E.00.C9` @0x3431，`BIOS Certificate Check Failed!!!` @0x73fb；image size 0x6fe00，数据延伸到 ~0x6f000，之后全 0。
  - 例：`FRTS va=ffffceefc1271000 pa=12c000000`（每次 boot 变）。前 256 KB 每 4 KB 的 nz/hash 已打印；0x13000–0x2a000、0x35000–0x39000 是高熵区，0x43000–0x4e000/0x67000+ 是低熵表/code 区。
  - **本地旧 `prom_gb202.bin` 是另一张卡/另一版 vBIOS**（`IBM VGA` 在 0x37ffe、无 GV-N5090AORUSM/98.02.2E.00.C9），所以这份是这台租卡的当前 vBIOS 副本。
  - 完整 1 MB 已存：本地 `/root/research/gb202/frts_gb202.bin`（sha256 `e83be07607f98fd19a00c29f2eda028dfd6ddd05fc8f442ceafea98fa1cbbfb9`），guest `/tmp/frts.bin`，host `/root/nv/frts_gb202.bin`。
- **安全含义**：
  - vBIOS/GFW image 现在在 **host sysmem**，host/driver 可读写（kernel mapping + /proc/kcore 已验证可读；写可通过驱动或 kcore/devmem）。
  - 如果 FSP 的 devinit/GFW image parser 在认证之后仍从这个 sysmem 副本读取（而不是只读 ROM），host 就能在“已认证、未消费”窗口改 devinit 表/代码 → 可能直接写 FEAT/PLM（C42 的原目标，devinit 在 FEAT 锁前且有权写 PLM）。
  - 最低限度：如果 GSP-RM（PL2）从这份副本读 vBIOS（版本/板卡表/devinit 数据），我们有一个 PL2 的 vBIOS 篡改面。
- **下一步（时序/消费者判定）**：在 595 驱动里加 FRTS sysmem 轮询/篡改钩子——先只轮询，记录 GFWI magic 出现的时间（相对 COT/BOOTPARAMS），以及 boot 完成后 GSP-RM 是否再改它；然后篡改 vBIOS version 字符串（0x3431）或 devinit 表项，看驱动/GSP-RM 报告的 vBIOS 版本/行为是否跟着变。若 GSP-RM 读到篡改值，说明 sysmem 副本被消费；再定位 devinit 执行源，决定是否能打 FEAT。工具：`kcore_read.py`、`analyze_frts.py`、`patch595_frtssys.py`、`patch595_frtsmap.py`；registry `BF16FrtsSys=1`、`BF16DumpFrts=1`。

## 2026-12-03（晚9 补20）：FRTS sysmem vBIOS 探测时序、脏态污染与宿主重启

- **时序（干净 run b595probe）**：BOOTPARAMS 10.2222 → probe launch 10.2223 → **GFWI seen 10.2451（i=228，约 22 ms）**，当时 version byte 0x3431=0x56 ('V')；GSP-RM ready/boot-tail dump 11.026；probe 3 s 观察期结束 13.247，version byte 未再变。说明 FSP 在 boot args 后 ~22 ms 就把 vBIOS/GFWI 写进 host sysmem，之后 ~0.8 s 才到 GSP-RM ready——存在明确的“已写入、未消费”窗口。
- **强制 sysmem 的副作用**：`BF16FrtsSys=1` 走 `kfspReleaseProxyImage_IMPL` → `kfspFrtsSysmemLocationClear_GB100` → `gpuGetOneDeviceEntry`/`gpuConstructDeviceInfoTable_FWCLIENT`/`rpcRmApiControl_GSP`（boot cleanup 里的 GSP RPC）。连续多次后 GSP 进入 `0xBADF4100` 脏态，dmesg 从启动早期刷 `addr 0x110094 regvalue 0xbadf4100`；第一次 boot attempt 失败重试，probe 的 launch/GFWI 消息被 ring buffer 冲掉，第一次 attempt 的 FRTS memdesc 也被重试替换。
- **篡改判定（未完成，非阴性）**：在 probe 看到 GFWI 的同毫秒把 0x3439 的 '9' 改成 '7'。b595tamper 与 b595status 两次 run 的 `FRTS status`（buffer 0x80000 处的 BEEF/iters/A55A/回读）全 0，`blk03` hash 仍是 stock `7caa20e20c7cce6`，proc `Video BIOS` 仍是 `98.02.2e.00.c9`。因为 probe 线程在这两次里没有可靠执行（脏态/重试），**不能据此判断 GSP-RM 不消费**。
- **vBIOS 扫描**：整段 GFWI/vBIOS 里没有 `0x823804`/`0x82381c`/`0x823820`/`0x1fa7cc` 小端字面量，与 bf16 旧 PROM “无 FEAT 地址”一致；即便能改副本，也不是直接改表项写 FEAT，需要先证明 devinit/FMC 消费。
- **恢复动作**：已 sync guest/host 并 `reboot` <bench-host>（宿主电源循环清 GPU/FSP）。回来后：`modprobe vfio-pci ids=10de:2b85,10de:2e8` → `/root/vm/vmup.sh` → 用最新 status 版 595 跑**一次**干净 case。
- **判定分支**：
  - status = `BEEF + iters + A55A + 0x37` 且 proc 版本变 `78.02.2e.00.c9` → GSP-RM 消费 sysmem 副本（PL2 vBIOS 篡改面）；下一步改 GFWI header size/offset 或板卡表做功能判定。
  - status 正常但版本不变 → GSP-RM 版本可能来自 FSP 解析/其他字段；改 GFWI header（0x24/0x28）或板卡表再试。
  - status 全 0 → 不是 GPU 脏；在 launch 点加无条件打印，定位 595 里 probe launch 未执行的原因。
- 工具：`patch595_frtsprobe.py`（轮询/时序）、`patch595_frtstamper.py`（0x3439）、`patch595_frtsstatus.py`（0x80000 状态字 + 无条件 launch + boot-tail 状态打印）、`kcore_read.py`、`analyze_frts.py`；guest runner `run_guest_595dump.sh`（`BF16FrtsSys=1;BF16DumpFrts=1`），host `run595dump.sh`。已知 dump：`frts_gb202.bin`（sha256 e83be076…，GFWI+vBIOS）。

## 2026-12-03（晚10 补21）：b595delay 复测失败与 vBIOS/FRTS 线关闭——80 ms 越过 release 的 UAF、GSP 脏态跨宿主 reboot 不清、篡改证据不足

- **b595delay（80 ms 固定延时探针）**：12.3035 setup#1 → 12.3370 FSP 响应错误（Task 1, cmd 0x14, code 0x33；GSP mailbox 0xBADF4100）→ 12.3374 release dump（GFWI 完整，nz=3090 hash=ff31b455…）→ 12.3383 setup#2 → 12.3727 同一 FSP 错误 → **12.3729 GPF**：`hrtimer_active+0xd`，non-canonical 0x1c57b1da8a583bdb，栈 `kfspCleanupBootState_IMPL`←`kfspSendBootCommands_GH100`←`kgspBootstrap_GH100`←`RmInitAdapter`。探针两次 tamper 打印在 12.3837/12.4185，**晚于 release 的 unmap/free**（release 距 setup 仅 ~34 ms），第一次写已是 UAF；GPF 本身在 tamper 之前，是第二次 failed-boot cleanup 销毁被破坏的 hrtimer。
- **源码确认不安全性**：`kfspReleaseProxyImage_IMPL` dump 后无条件 `memdescUnmap`；`bFreeInitMem` 真时 `memdescFree/memdescDestroy` 并置 NULL。`BF16FrtsSkipClear=1` 跳过 `kfspFrtsSysmemLocationClear_HAL` 后，FSP 的 FRTS location 仍指向已 free 的 host 物理页；retry/第二次 setup 或 FSP 后续写会命中已回收/复用页，timer 结构被踩坏与这一模型一致。**skip-clear 是拿宿主机内存完整性换 GSP RPC 不报错，不能作为稳定台架。**
- **证据更正（重要）**：现存 guest 日志中唯一干净 run 是 b595probe（09:20）：GFWI @22 ms、无 FSP 0x33、无 0xBADF4100、boot 到 GSP-RM ready，但**没有 tamper**。其后的 b595tamper/status/clean/skip/multi/delay 全部在 0xBADF4100 脏态：tamper 要么没执行（status 全 0、blk03 hash stock `7caa20e2…`、proc 版本 stock），要么被 retry 的 FSP 第二次写覆盖（b595skip：12.1562 tamper → 12.1577 setup#2 → verbyte `56→00→56`）。**因此“GSP-RM 读到篡改版本、proc 显示 `??.??.??.??.??`”在保存的日志里没有干净证据，按未证明处理**；目前能确认的只是 FSP 在 ~22 ms 把当前卡 vBIOS/GFWI 写进 host sysmem（信息泄漏，不是注入原语）。
- **GSP 脏态跨宿主 reboot 不清**：宿主 17:25 CST（09:25 UTC）重启；09:26 的 b595clean 与 09:35 的 b595delay 仍从第一次 FSP attempt 起刷 `0xBADF4100`，boot 命令恒返回 0x33，GSP mailbox 不可读；FSP 本身有响应（microcode v4.76、CMS2 log）。**宿主 reboot/FLR 不是 GPU 电源循环，清不掉；需完整断电（host power cycle）。**09:20 干净 probe 在 09:21 首次 tamper 后即进入脏态，说明这条实验本身会把 FSP/GSP 留在坏状态。
- **结论：vBIOS/FRTS 线关闭。** 理由：(1) 消费者至多是 GSP-RM（PL2），FEAT/SS 是 PL3-only 写；(2) “GSP-RM 消费篡改副本”尚无干净证据；(3) skip-clear 设计有 host UAF/内存污染，已见 GPF；(4) 台架 GSP 已 wedge，断电前不能继续。只有“FMC/ACR 在 release 前消费同一副本”能复活 C42，但 FMC 在 release 前已启动、FRTS image 面向 GSP-RM，假设弱；且必须在 <34 ms 篡改 GFWI header 0x20/0x24 + 用不 clear/不 unmap/free 的 leak 版驱动。**断电恢复前不做任何 GPU build/run。**
- **清理**：qemu kill、01:00.0 vfio unbind、FLR；01:00.1 仍 vfio。日志本地 `dmesg_b595delay.log`/`dmesg_b595skip.log`/`dmesg_b595multi.log`，guest `/root/dmesg_b595*.log`。
- **剩余**：WprMeta crash queue PA、SR free-chunk、UEFI 变量（离线）；概率不因 vBIOS 线上调，维持约 4–7% 或更低。

## 2026-12-03（晚11 补22）：**更正：GPU 未 wedge，无需断电；stock boot 一次成功恢复**

- **背景**：用户确认平台侧无法安排断电/开机，先尝试不断电的恢复路径；写空 `/root/reg.txt`（去掉全部 BF16 键）→ `sh /root/exp595.sh b595stock`。
- **结果（成功）**：dmesg 34.9 s 模块加载 → 37.639 BOOTPARAMS（regkeys=0）→ probe 因 `pSysmemFrtsMemdesc==NULL` 打印 `skip (no memdesc)` → **无 FSP 错误、无 0x33、无 0xBADF4100**。`BF16: frtsdiag rc=56 key=0 md=0` 的打印位置在 `kgspWaitForRmInitDone` **之后**，即 GSP-RM init 已完成；`rc=56`（0x38）只是 `osReadRegistryDword("BF16DumpFrts")` 缺键的返回，不是 bootstrap 状态（补21 的“frtsdiag rc=56”不能读成 boot 失败）。`/proc/driver/nvidia/gpus/0000:00:02.0/information` 显示 `NVIDIA GeForce RTX 5090`、Video BIOS `98.02.2e.00.c9`（stock）、GPU Firmware `595.99.02`、`GPU Excluded: No`；BAR0 0x14dc=0。
- **更正补20/补21**：**“GSP 脏态跨宿主 reboot 不清、需完整断电”不成立**。0x33 脏态不是 FSP/GSP 的持久 wedge，而是 BF16 FRTS 实验配置自伤：`BF16FrtsSys=1`（强制 sysmem FRTS，COT 带 frtsSysmem 字段）+ `BF16FrtsSkipClear=1`（release 跳过 `kfspFrtsSysmemLocationClear`）+ 无条件 launch 的 delayprobe（22–80 ms 写 FRTS buffer）。b595probe（09:20）只有 FrtsSys、没有 skip-clear，COT 通过；引入 skip-clear/probe 后，后续带 sysmem FRTS 的 COT 被 FSP 以 0x33 拒绝（tamper 与 stale state 的具体权重未隔离），而 **stock COT（frtsSysmem=0）不受影响**。b595clean（09:26）的 runner 仍写 FrtsSys/Probe/SkipClear，所以它失败不能作为“需断电”的证据。
- **操作结论**：这台卡不需要断电即可回到干净态；恢复 = 空 reg.txt + 正常 insmod（stock boot），GSP-RM init 完成、procfs 正常。vBIOS/FRTS 线仍关闭（研究理由不变：消费者至多 PL2、篡改无干净证据、skip-clear 有 host UAF），但“台架 wedge / 需断电”不再是理由。
- **当前状态**：VM 在跑（vmup.sh），guest 已加载 stock 595 模块（gpuopen 持 ref），host qemu 运行中；后续 WprMeta crash queue / SR free-chunk 可直接继续。

## 2026-12-03（晚12 补23）：580 代 FMC WprMeta/ACR 矩阵——阴性；老解析器并不更松

- **台架**：guest `/root/src580`（580.173.02 源码，已带 BF16 Wpr 运行时 harness + 编译期 `COT_VARY 2` + race harness 默认关）；`/lib/firmware/nvidia/580.173.02/gsp_ga10x.bin` 原来被换成了 595 的文件，已恢复 `.orig`（75 MB）。580 栈 boot 成功：FSP 接受 570 代 FMC（SEND_DONE st=0），GSP-RM `BF16SR: P63 ready`，`/proc` Video BIOS `98.02.2e.00.c9`。**FSP 没有 anti-rollback 到 580 代。**
- **矩阵**（`BF16WprCase=<n>;ValLo/Hi;Once=0`，每次 boot 4 次 attempt 全变异；运行工具 host `/root/nv/wprrun580.sh`）：
  - `0x1c`（通用 boot-params 拒绝）：case 1 magic=0、case 2 revision=2、case 20 `gspRmDescSize=0x2000`、case 23 `bIsGspRmBoot=0`。
  - `0x8f`：case 12 `bootloaderManifestOffset=0x1000`；`0x1d`：case 13 `sysmemAddrOfSignature+=0x1000`；`0x2`：case 15 `sysmemAddrOfRadix3Elf+=0x1000`；`0x9e`：case 16 `sizeOfRadix3Elf=0x10000000`；`0xb`：case 8 `sizeOfBootloader=0x100000`、case 9 `sysmemAddrOfBootloader+=0x1000`。
  - **P63（接受/惰性）**：case 14 `sizeOfSignature=0x2000`（惰性，与 595 一致——CMP170Hx 式无界签名拷贝在 580 也关闭）；case 10/11 `bootloaderCode/DataOffset=0x100000`（惰性）；case 3 `verified=0xa0a0…`（stock image 下不影响）；case 19/25 `target=2`、case 21/22 `wprCarveout offset/size=0x4000000`。
  - **脏态**：case 26/27/28 与首次 case 20 的 run 被 `_kgspBootGspRm: unexpected WPR2 already up` 污染（guest 侧连续 rmmod/insmod 会把 WPR2 留在 up）；需 host FLR（qemu kill→unbind→`/sys/.../reset`）+ `vmup.sh` 恢复。恢复后 case 20 干净重跑 = `0x1c`（FMC 确实检查 descSize），stock case 0 = P63。
- **结论**：580 FMC（570 代，code `0x25800`）在 WprMeta/ACR 上与 595 等价地做了检查（错误码不同：0x1c/0x8f/0x1d/0x2/0x9e/0xb），没有缺失 bound；"老解析器更松"假设被否证。CMP 式无界 sig copy 在 580 也惰性。
- **剩余 PL3 面**：FMC 容器头竞态 C20（先做干净态 43→150 ms 时序扫描；补17 数据倾向无窗口）；FSP 服务面已探（CAPS 仅 sub 0x20 有效；ROMREAD 静默；INFOROM 0xc2；0x21/0x25/0x26 静默）。PL2/host 面（crash queue、SR、PRC、`bootArgsOffset`/`regkeys`/`flush`→GSP-RM 0x40）到不了 FEAT。PL3 概率下调到约 **2–4%**（仅 C13/C20，且都需额外条件）。

## 2026-12-03（晚13 补24）：C20 FMC 容器头竞态干净态扫描——无窗口；PL3 软件面全部关闭

- **台架**：580.173.02 栈 + 运行时 FMC race harness（`patch580_fmcrace.py`：`BF16_RACE 1`；anchor 7 = `pGspFmcMemdesc`；运行时 keys `BF16FmcRaceOn/Off/Us/Sweep/Mask/RevertUs`，线程里读 registry）。host `c20run.sh`（qemu kill→vfio unbind→`/sys/.../reset` FLR→vmup→guest mount→runner），guest `c20run580.sh`（rmmod/modprobe/insmod/gpuopen/dmesg）。**踩坑**：`make modules` 增量重建把 `nvidia.ko` 截成 0 字节（`file` 报 empty，insmod EINVAL = 内核 check_modinfo 找不到 vermagic）；删掉 `kernel-open/{nvidia.ko,nvidia.o,nvidia.mod.*,.nvidia.*.cmd}` 后重链正常（34,102,616B，vermagic `6.8.0-147-generic`）。
- **扫描**（off=0x0，扫 0x48 字节头 = magic `03 04 48 00` + bodySize@0x4=0x34a00 + codeSize@0xC=0x25800 + dataSize@0x14=0xe800；mask bit0；**每个 run 先 host FLR+vmup 保持干净态**）：
  - FSP 的 COT 响应（SEND_DONE）恒在 setup 后 ~42–43 ms（10.043→10.085、12.079→12.122、12.086→12.129、10.361→10.404）。
  - **150/60/50/45/43 ms**：flip 在 SEND_DONE 之后（43 ms 与响应同毫秒）→ 全部 **`P63 ready`（boot 成功）**。头被改成 `02 04 48…` 也不影响执行——FMC 消费的是校验时已加载的副本。
  - **30 ms**：flip 早于 SEND_DONE → `SEND_DONE st=ffff` + `RmInitAdapter failed 0x40`（FSP 的 COT 校验失败，哈希被改）。
- **结论**：干净态下 FSP 的 COT 校验与 FMC 容器的消费是原子的——42–43 ms 之后改 buffer 不影响执行，之前改则哈希失败；**不存在“过哈希、未消费”的窗口**。C20 关闭（与补17 的 595 干净态数据一致；脏态 42–85 ms 的“第二遍”是 retry/慢路径，不是窗口）。
- **PL3 软件面至此全部关闭**：580/595 WprMeta/ACR 有全部 bound（补23）；FSP 服务（CAPS 仅 sub 0x20、ROMREAD 静默、INFOROM 0xc2、0x21/0x25/0x26 静默）；C20 无窗口；vBIOS/FRTS 消费者至多 PL2；此前的 PBI/PLM/SMBPBI/CC/SR/EMEM ch4/615/620 均已关。剩余 crash queue/SR free chunk/PRC knob/UEFI 变量都是 PL2 或 host 侧，**到不了 FEAT（PL3-only）**。**结论：在目前可触达的软件面里找不到 FEAT_OVR_PLM/SS 的 PL3 写入路径，项目建议收束。**
- **台架**：最后一 run（30 ms）把 FSP 留在 COT 失败态；恢复 = host FLR + vmup + stock 580/595 boot。

## 项目最终结论（2026-12-03 收束）

**目标**：在租用 RTX 5090（GB202，10de:2b85，<bench-host>）上取得 PL3（FMC/ACR/FSP）代码执行，写 FEAT_OVR_PLM(0x823804) / SS0/SS1(0x82381c/0x823820)。硬门：这些寄存器 PL3-only，PL0/PL2 写被丢弃。

**台架**：宿主 SB 开着 → VFIO 直通 VM（guest 无 SB，可加载自编 unsigned 模块）。宿主 <bench-host>，guest bf16vm（`ssh -i <vm-key> -p <vm-port> ubuntu@127.0.0.1`）。三栈：580.173.02（570 代 FMC，code `0x25800`）、595.99.02（FMC `0x37000`）、615.78.08。host 共享目录 `/root/nv`（9p `hostnv`）；guest `/root/src580|src595|src615`。

**已验证关闭的面**：
1. 正常态 PL0/PL2 写 FEAT/PLM/SS、PBI、跨版本重放：硬件 PL3 门。
2. SMBPBI（host SMBus + FSP NVDM 0x18）：x16 槽无 SMBus；FSP 不响应。
3. CC（0x590/SPDM）：读回 0；驱动 CC 路径 SPDM 超时。
4. SR（suspend/resume）：COT hash 重验（0x377）；SRMeta HMAC；改 FMC/哈希即失败。
5. EMEM ch4（PMU/SOE）：PL0/PL2 双侧防火墙（0xBADF5720/0xBADF5723）。
6. 615 FMC 表面 C1/C3/C6：magic/size/ICU/scrub 阴性；620 栈救不了 C3（FSP/BootROM 是 immutable ROM）。
7. vBIOS/FRTS sysmem：FSP 在 ~22 ms 把 vBIOS/GFWI 写进 host sysmem，但消费者至多 GSP-RM（PL2）；篡改无干净证据；skip-clear 有 host UAF/GPF。线关闭。
8. 580 代 FMC WprMeta/ACR 矩阵（补23）：magic/revision/descSize/bIsGspRmBoot→0x1c；manifest→0x8f；sigptr→0x1d；radix3 ptr→0x2；radix3 size→0x9e；bootloader size/addr→0xb；sizeOfSignature/code/data offsets 惰性；target/carveout/verified 接受。老解析器与 595 等价，无缺失 bound；CMP 式无界 sig copy 关闭。
9. C20 FMC 容器头竞态（补24）：FSP 的 COT 响应恒在 ~42–43 ms；43–150 ms 改头→P63；30 ms→哈希失败。无“过哈希、未消费”窗口。
10. FSP 服务面：CAPS 仅 sub 0x20；ROMREAD 静默；INFOROM 0xc2；FSP_GSP_COMM/RM_RPC/GMCAPI 静默；HULK 报错；FW_UPDATE/TNVL/SMBPBI 无应答。

**剩余但不可达 FEAT 的面**：WprMeta crash queue PA（GPU→host 写，2–4%）、SR free chunk（PL2）、PRC knob（FSP 配置值）、UEFI 变量（host 侧，2–4%）、620 SEC2 side-load/flags（1–3%，PL2）。都到不了 PL3-only 的 FEAT。
**唯一没穷尽的直捣 PL3 面**：C13 FSP 消息解析器系统 fuzz（QUEUE_TAIL 长度 host 可控；前人标“needs sacrificial card”）。需要第二张卡或可断电窗口；不建议在本卡做。

**结论**：在目前可触达的软件面里，找不到 FEAT_OVR_PLM/SS 的 PL3 写入路径。项目收束。

**台架恢复（供未来）**：host qemu kill→vfio-pci unbind→`echo 1 > /sys/bus/pci/devices/0000:01:00.0/reset`（FLR）→`sh /root/vm/vmup.sh`；guest `sudo mount -t 9p -o trans=virtio,version=9p2000.L hostnv /mnt/hostnv`，`sudo sh /mnt/hostnv/wprrun580.sh 0 0x0 0x0 <tag> 0`（580 stock）。注意：Kbuild 增量重建可能把 `nvidia.ko` 截成 0 字节（insmod EINVAL/缺 vermagic）——删 `kernel-open/{nvidia.ko,nvidia.o,nvidia.mod.*,.nvidia.*.cmd}` 重链；WPR2-up 脏态（`_kgspBootGspRm: unexpected WPR2 already up`）需 host FLR。

**关键工具**：host share `/root/nv/`（`wprrun580.sh`、`c20run.sh`、`c20run580.sh`、`patch580_fmcrace.py`、`fspch.c`、`fsplog.c`、`run595dump.sh`）；guest `/root/fspcmd`、`/root/src580|src595|src615`；本地 `/root/research/gb202/`（`vm-lab.md`、`fsp-rpc-notes.md`、`prior-art-audit-shuttie.md`、`frts_gb202.bin` 等）。

## 2026-12-03（补25）：NVIDIA gpu-admin-tools 复核——PRC 在 GB202 上可用；FBDMA/OFA 关闭

- **背景**：收束后做了一次公开资料复核（NVIDIA `gpu-admin-tools`、nova-core FSP/PRC 文档、shuttie #4/#5、nv-uefi Blackwell status），发现三处 host 可达的 FSP 命令面：FBDMA（NVDM 0x22）+ OFA falcon DMA、PRC（NVDM 0x13）knob、INFOROM（NVDM 0x17）。三者都不在 595 驱动的使用范围里。台架仍可用，先做只读验证。
- **台架**：host `sh /root/vm/cleanboot.sh` 干净启动（qemu kill→vfio unbind→FLR→vmup→guest 无 nvidia 驱动、9p 已挂）；guest `00:02.0` 10de:2b85。工具放在 host share `/root/nv/gpu-admin-tools`（9p 内 `/mnt/hostnv/gpu-admin-tools`）。脚本 `prc_probe.py` 直接用工具的 `Gpu`/`FspRpc`；Blackwell 路径走 MNOC port 0（base `0x8f1e00`），NVDM `0x13`、子命令 `0x0c` 读 knob；`fbdma_probe.py` 复用同一 `FspRpc`。
- **PRC 结果（干净态与 580 驱动加载态完全一致）**：knob 0–43 全部有应答；44–47（PPCIE/CECA）返回 `0x1e3`（invalid knob）。
  - 值：0=0；1–5=1；6=0；7=1；8=0；9=1；10=0；11–36=1；37–40=0；41=1；42=0；43=1。
  - 具体：`CCM/CCD=0`（CC off）；`BAR0_DECOUPLER=0`（BAR0 firewall off）；`CCM/CCD/BAR0_DECOUPLER` 的 `ALLOW_INB`=1；`FORCE_RESET_COUPLING=1`；knob 41=1（nova 文档的 vGPU mode，GeForce 上值/语义需谨慎，不能直接当“已开 vGPU”）。
  - 原始命令：`sudo python3 /mnt/hostnv/prc_probe.py $(seq 0 47)`；日志见 `logs/prc-sweep-2026-12-03.txt`。
- **意义**：FSP management partition 在 GB202 上真实存在且 host 可读；#1442 的 PRC 应答不是纯私 harness 幻觉。但 knob 集是 CC/PCIe 配置，**没有 rate/feature knob**，不能直接写 FEAT；写路径（active 0x2 / persistent 0x3）未做，CC/BAR0 写有持久化/变砖风险。
- **FBDMA/OFA 负结果**：同一 FSP RPC 发 `0x22 [1]` → `GpuRpcTimeout`（无应答）；`0x8443c0=0xbadf4100`；OFA falcon `0x844100` 的 `0x84412c` 读回 `0xbadf4100`，`OfaFalcon` 在 HWCFG 读取处失败。**FBDMA/OFA 线关闭**（至少在这张 GB202 + 当前 FSP 状态）；0x22 在该 FSP 上很可能未实现/被禁用。未尝试任何 WPR2 DMA。
- **结论**：新增 host-FSP 命令面里，PRC 是真实可用的信息面，但不是 FEAT 路径；FBDMA 是干净负结果。直捣 PL3 的剩余面回到 SR 页表（PTE）/C3/C13。
- **文件**：`/root/nv/gpu-admin-tools`、`/root/nv/prc_probe.py`、`/root/nv/fbdma_probe.py`；台架现处于 cleanboot 无驱动态。

## 2026-12-03（补26）：SR 页表 PTE + C3 e_phoff——pre-save swap 接受；post-save swap 被 0xa73 拒绝

- **背景**：补25 之后转向 SR radix3 页表（descriptor HMAC 不覆盖 PTE 内容）和 C3 ELF 结构。台架 595.99.02（FMC `0x37000`），源码 `/root/src595`，stock COT；模块按补24 的 Kbuild 坑重建（`make modules` 前删 `kernel-open/{nvidia.ko,nvidia.o,nvidia.mod.*,.nvidia.*.cmd}`）。
- **SR 机制**：`kgspCreateRadix3` 在 `pSRRadix3Descriptor`（非保护 sysmem，`MEMDESC_FLAGS_ALLOC_IN_UNPROTECTED_MEMORY`）构建 root/L1/L2 + 数据页；PTE 表在 `radix3[2].offset`，数据页从 `radix3[3].offset` 开始（L2 103 页 / 52,704 PTE）。`GspFwSRMeta` 的 HMAC 覆盖 descriptor + `wprMetaHash/heapFreeListHash/dataHash`，不覆盖 PTE 内容。加两个运行时 hook：
  - `_bf16SrPteSwap`（`kgspPrepareSuspendResumeData_TU102`，GSP save 之前）—— key `BF16SrPteSwap=1`，交换 PTE0/PTE1。
  - `_bf16SrPteResume`（`kgspSetupGspFmcArgs_GH100` 的 `KGSP_BOOT_MODE_SR_RESUME` 分支，GSP save 之后、COT 之前）—— key `BF16SrPteResume`；`=2` 只打印 PTE/数据头，`=1` 交换 PTE0/PTE1。
- **pre-save swap（接受）**：`BF16SrPteSwap=1`；dmesg `BF16SR: PTE swap 0<->1 p0=0x14c06a000 p1=0x14c069000`；resume `target=2`，`PM: suspend exit`，**成功**。页表在 save 前可由 host 改，descriptor HMAC 不拒绝这种自洽置换；但 GSP 按改后映射 save，所以只是“自洽重映射”，不是攻击。
- **resume 打印控制**：`BF16SrPteResume=2`；`resume PTE p0=0x13fa69000 p1=0x13fa6a000 d0=b988f4a7/006bf69b d1=cbcc016d/9e6ea932`；两页非零且不同；resume 成功。
- **resume-time swap（拒绝）**：`BF16SrPteResume=1`；`resume swapped 0<->1`；FMC 报 **`error code=0xa73, additional info=0x0`**，`gpuPowerManagementResume: GSP boot failed at resume (bootMode 0x1): 0x55`；`PM: suspend exit`，**guest 存活，无 hang**。GSP save/HMAC 之后再改 PTE，FMC 拒绝（0xa73，新错误码）；不管是显式页表校验还是状态 hash/语义检查，简单的 post-save PTE redirect 不成立。
- **SR 结论**：pre-save 自洽置换接受；post-save 置换被 0xa73 拒绝；**简单 PTE redirect 关闭**。仅剩“pre-save 把受控数据页 redirect 到目标 VA、让 GSP 按改后映射 save”的变体——需要控制 GSP 页的明文 + 搞清 SR 加密/IV 语义，难度高、价值低；暂不追。
- **C3 e_phoff**：595 `rm.elf` 在 file `0x18f040`，`e_phoff`@`0x18f060`；stock `0x40`→`0x80`。控制：`rm.elf` 代码内一字节 flip@`0x190040` → `0xaff info 0xb`（BOOTPARAMS 后 ~0.27 s）；`e_phoff=0x80` → 同样 `0xaff info 0xb`、同样时序。GSP-RM image 先认证/哈希，ELF header 结构在认证前不被消费；C3 的 ELF-header pre-auth 假设在该字段上被否证。manifest/其他结构字段仍未测。
- **台架**：suspend/resume 后 9p 会 hang（`ls /mnt/hostnv` D 态），两次用 host `cleanboot.sh` 恢复；后续脚本走 ssh stdin 或 `/tmp`，不要依赖 9p。0xa73 的 resume 失败不 hang，guest 可继续。
- **日志**：`logs/595/dmesg_srpte1.log`、`dmesg_srres2.log`、`dmesg_srres1.log`、`dmesg_flip1.log`、`dmesg_phoff80.log`；patch 脚本 `tools/driver-patches/apply/patch595_srpte.py` / `patch595_srresume.py`。

## 2026-12-03（补27）：fuzz 风险系数——FSP 消息 fuzz 负期望；C3/FMC 是更安全的 fuzz 面

- **定义**：风险系数 = P(不可恢复卡损/需断电) / P(有用 PL3 结果)。只有一张租卡、且不能断电时，系数 >1 就是负期望。
- **表面与估计**（主观、单次 campaign）：

| 面 | P(成功) | P(卡损/需断电) | 系数 | 结论 |
|---|---:|---:|---:|---|
| FSP C13：transport length/COT/PRC/INFOROM 边界（含写/持久化） | 2–4% | 10–25% | 3–10 | 不做 |
| FSP 只读边界（PRC 非法 knob ID、CAPS/ROMREAD 读） | 0.5–1% | 0.5–2% | 1–4 | knob 枚举已做；继续价值低 |
| PRC 持久化写 / CC / BAR0 decoupler | <1% | 20–40% | >20 | 绝不做 |
| INFOROM 写 / FW_UPDATE / HULK / clock boost 边界 | <1% | 10–30% | >10 | 绝不做 |
| FMC/C3 manifest/ELF 结构字段 | 3–6% | 2–5% | 0.5–1.5 | 若继续 fuzz，选这个 |
| SR pre-save 受控页 redirect | 1–3% | 1–3% | ~1 | 难/低值 |
| GSP-RM（PL2）parser | — | 1–3% | — | 到不了 PL3 |

- **关键先例**：#1442 的 COT version/size 系列让 PRC 停止应答、留下跨断电的 stale WPR2——这是 FSP fuzz 的“卡损”原型。FSP 是 ROM，无法打补丁/恢复；坏状态只能断电（我们没有）。
- **安全规则**（若将来有牺牲卡/断电窗口）：① 一次 boot 一条消息；② 只发 well-formed 读命令，长度只做 ±小步；③ 不碰 COT length/version/hash、PRC 写、CC、INFOROM 写、FW_UPDATE/HULK、clock boost 参数；④ 任何非 `0x1e3`/`0x153` 的错误立即停；⑤ 每步前 host FLR+vmup，失败 stock boot 恢复。
- **结论**：本卡不做 FSP 消息 fuzz；C13 等牺牲卡。若还要 fuzz，选 **C3/FMC 结构字段**（VM-only、boot 失败、无 FSP 持久状态），每次一个字段，失败 stock/FLR 恢复。SR pre-save 受控页变体价值低，不做。

## 2026-12-03（补28）：C3 manifest 结构 + COT frtsSysmemSize——manifest 也是认证先行；size/offset=0 被忽略

- **C3 manifest**：595 `rm.elf` manifest 项在 file `0x6d5d0`（名字），offset@`0x6d5f0`=`0x122000`，size@`0x6d5f8`=`0xdcd000`（0x6d000 基准；`vgpu`@`0x6d6c0`、`mnoc`@`0x6d790`、`bindata`@`0x6d860`）。改 `rm.elf` offset `0x122000→0x123000`（mf1）和 size `0xdcd000→0x1000000`（mf2）→ 都是 `0xaff info 0xb`，与字节 flip/`e_phoff` 同时序（~0.27 s）。manifest 与 ELF header 一样在认证后才用；C3 结构 pre-auth 面基本关闭。仅剩 `e_phnum/p_memsz/p_offset` 等未变字段，仍在 image hash 内；唯一的 pre-auth 字段是 WprMeta 的 radix3 pointer/size（已测 `0x83e`/`0x9e`）。
- **COT frtsSysmemSize**：580 源码加 `case 8`（`BF16_COT_VARY=8`，`BF16_COT_VALUE=0x200000`）；`BF16FrtsSys=1` 传入但 580 源无 sysmem FRTS 分配（日志 `frtsS{off=0x0 sz=200000}`）。FSP 接受 COT（`SEND_DONE st=0`），GSP-RM `P63 ready`——**offset=0 时 FSP 忽略非零 size，不做 sysmem staging**。595 的有效 offset（`BF16FrtsSys=1`）未再跑 size override；消费者至多 GSP-RM，价值低。
- **构建坑**：580 `make modules` 首次 modpost 报 `kgsp*_GH100 undefined`（stale `kernel_gsp_gh100.c` object；只删 kernel-open 对象不够），`touch kernel_gsp_gh100.c` 后重链成功。580 源现在 `BF16_COT_VARY=8/0x200000`；后续 stock 580 测试前要改回/重编。
- **日志**：`logs/595/dmesg_c3_mf1.log`、`dmesg_c3_mf2.log`；`logs/wpr580/dmesg_cot8a.log`。

## 2026-12-03（补29）：WprMeta crash queue PA——FMC 错误不写 crashq；阴性

- **方法**：595 `kgspFmcReportErrorCode_GH100` 增加 crashq dump：`staticCast(pKernelGsp, KernelCrashCatEngine)` + `kcrashcatEngineGetQueueMemDesc`，FMC 错误时 map 0x40 字节打印；`BF16WprCase=20;BF16WprValLo=0x2000;BF16WprOnce=1` 触发 FMC error 0x824。
- **结果**：`crashq sz=0x1000`，前 32 字节全 0；FMC 错误没有写 crash report，也没有 fault PC/状态泄漏。GSP-RM 的 crashcat 队列是另一条（PL2）。
- **结论**：crash queue PA 的“FMC 状态泄漏”阴性；unvalidated GPU→host write 未测，但不通 FEAT。该 open item 关闭。
- **日志**：`logs/595/dmesg_crashq1.log`；patch `tools/driver-patches/apply/patch595_crashq.py`。

## 2026-12-03（补30）：615 devinit override 复核——open 驱动 `gpuReadVbiosOverrideRegkeys` 是 NOT_SUPPORTED stub

- 615 源 `src/nvidia/generated/g_gpu_nvoc.h:5922` 的 `gpuReadVbiosOverrideRegkeys` 直接 `return NV_ERR_NOT_SUPPORTED`；`gsp_init_args.h:108` 的 `vbiosOverrideArgs{pa,size}` 在 open 源中没有调用者/populator；`RMDevinitBySecureBoot` 只在 `nvrm_registry.h` 有字符串，`RMExecuteDevinitOnPmu`/`RmDevinitDmaUseSPA`/`RmDisableFbflcnDevinitBoot` 在 GSP-RM 字符串里（PL2 解析，host 无 buffer 面）。
- 含义：open 栈无法把 host vBIOS buffer 塞进 `vbiosOverrideArgs`；615 devinit-override 候选从 open-driver 角度基本不可达。要实现需自己补 stub（分配 sysmem + 读 registry image + 设 PA/size），且 GSP-RM/PMU 的 devinit 仍会 HS 鉴权；成功概率从 3–6% 下调到 ~1–2%，成本 1–2 周。
- 结论：615 devinit 不作为下一步；除非有 proprietary `nv-kernel.o` 的对应实现/可复现的 registry 格式。

## 2026-12-03（补31）：台架"假死"事件与无需断电的恢复流程

- **现象**：case 30（desc offset）最后一次成功启动后，下一次 VM 启动时 595 驱动 probe 直接报 `is not supported by open nvidia.ko because it does not include the required GPU System Processor (GSP)`；guest 内 BAR0 全 0；host 侧 VFIO mmap BAR0 在 FLR 后全 `0xbad0ac00`，PM reset 后全 0。此前同样的"杀 QEMU + unbind/reset + vmup"流程重复过几十次，未出现。
- **诊断**：host 在 Secure Boot lockdown，`setpci`/resource0 被禁（`Lockdown: direct PCI access is restricted`）。改为直接 VFIO 映射物理 BAR0（`/dev/vfio/vfio` + group 13 + device fd + region 0）读取。`0xbad0ac00` 是 NVIDIA SYS PRI poison：`(val & 0xfff00000) == 0xbad00000`（615 源 `flcnretval.h` 的 `FLCN_BAR0_PRIV_PRI_ERROR_MASK/CODE`），31:8 = `0xBAD0AC`；public Maxwell 表只有 `0xBAD0B0`/`0xBAD001` 等，0xAC 是 Blackwell 未公开码。全 0 则是 BAR 未编程/decoupler 状态（`kern_fsp_gh100.c` 注释：BAR0 decoupler 清空前 CPU 读全 0）。
- **无效尝试**：FLR（回到 poison）；PM D3hot→D0（变成 0）；`reset_subordinate`（kernel 的 SBR + save/restore，仍 poison）；移除声卡后 `reset_method=bus` + `reset`（SBR 确实发生，config BAR 被清 0，但 kernel 的 `pci_dev_restore` 没有生效）；VFIO config 写 0x10 只进 `vdev->vconfig`（`vfio_pci_config.c` 的虚拟 config），物理 BAR 仍 0。
- **恢复步骤（有效，无需断电）**：
  1. 解绑并 `remove` `0000:01:00.0` 与 `.1`；
  2. 清 root port `0000:00:01.1` 的 driver_override，重绑 `pcieport`；
  3. `echo 1 > /sys/bus/pci/rescan`，让 kernel 重新枚举并重新编程 BAR；
  4. 重新绑 vfio-pci 后读 BAR0：`0x0=0x1b2000a1`（PMC_BOOT_0）、`0x823804=0x80842bcf`（FEAT_OVR_PLM）、`0xad00bc=0x11`（FSP ready）、`0x110100=0xbadf4100`（GSP target mask locked，未启 GSP 的正常值）。
  - 关键点：**单做 SBR 不够，必须让 kernel 重新枚举/编程 BAR**。公开报告（forum 386790）的"only cold power cycle"在这台卡上可用 remove+rescan 恢复；恢复后基线 595 启动正常。
- **预防**：此后每次杀 VM 前先在 guest `pkill -f /root/gpuopen; rmmod nvidia`（干净卸载 GSP-RM），再 kill QEMU；之后 8+ 次 VM 重启未再复发。注意 `rmmod` 前必须杀 gpuopen（否则 "Module in use"）。
- **日志**：无独立 dmesg；命令序列和读数见本节与 `docs/bench-setup.md`。

## 2026-12-03（补32）：`gspRmDescOffset` 无对齐/跨页要求；`sizeOfBootloader` 上限实测在 179.5 MiB 附近

### `gspRmDescOffset`（case 30；关闭）

- **方法**：595 `kgspSetupGspFmcArgs_GH100` 加 case 30：把 0x100 字节 WprMeta 复制到映射 VA + offset，`gspRmDescOffset = phys(base) + offset`；`offset + 0x100 > 0x1000` 时 `kgspAllocBootArgs_TU102` 把 memdesc 从 0x1000 改为 0x2000，保证跨页时两页都属于该分配。
- **结果**：offset `0x100`、`0xf00`（页内最后 0x100 字节）、`0xf80`（跨 4K 页）、`0x4`（所有 64-bit 字段错位）全部正常启动（`frtsdiag rc=56`，无 FMC 错误）。
- **结论**：FMC 对 `gspRmDescOffset` 没有 4K/8 字节对齐要求，跨页读也正常；没有新的解析分支或大小检查。该 open item 关闭（阴性）。
- **日志**：`logs/595/dmesg_c30_0x100_0.log`、`dmesg_c30_0xf00_0.log`、`dmesg_c30_0xf80_0.log`、`dmesg_c30_0x4_0.log`。

### `sizeOfBootloader` 边界（case 8）

- **方法**：同一 595 harness，每次 boot 一个 4 KiB 对齐值。低于上限的值进入镜像认证并失败（`0xaff info 0xb`）；达到上限即 `0x836 info 0x0`（认证前拒绝）。
- **结果**：64 / 128 / 160 / 176 / 178 / 179 MiB → `0xaff 0xb`；179.5 / 180 / 184 / 192 / 256 MiB、256 MiB−4K → `0x836 0x0`。
- **边界**：`(0xB300000, 0xB380000)` 之间（约 179–179.5 MiB）。公开记录的"256 MiB 触发 0x836"只是该值的上界；真实上限更低。
- **注意**：该阈值是否依赖 `sysmemAddrOfBootloader`（end-address 检查）未区分；若为地址相关，换 boot/换卡阈值会漂移。价值低，未继续。
- **日志**：`logs/595/bootloader-size-sweep-2026-12-03.txt`（含逐次 dmesg 关键行）。

## 2026-12-03（补33）：C13-lite 只读 campaign——PRC 全 ID 空间关闭；INFOROM 读打通

### PRC（关闭）
- **方法**：cleanboot（pre-driver、无 nvidia 模块），gpu-admin-tools over MNOC port 0（`0x8f1e00`），NVDM `0x13` read `0x0c`；每个 ID 一条 well-formed 读；无写。
- **结果**：ID 0–43 有值（CCD/CCM=0、`BAR0_DECOUPLER`=0、ALLOW_INB 5/7/9/35=1、`FORCE_RESET_COUPLING`=1、41=1 等）；ID 44–65535 全部 `0x1e3`（invalid knob）。全程 0 timeout、0 非预期错误。0–255 共 0.3 s，256–65535 共 77.6 s。
- **结论**：16-bit knob ID 空间内没有隐藏 knob/rate knob。PRC 只读面关闭；写/持久化仍按补27 的"绝不做"。

### INFOROM（只读打通；写不碰）
- **方法**：同一 cleanboot，NVDM `0x17`，gpu-admin-tools 的 framing：subtype `0x03`、`0xFF`、3 字节对象名、16-bit size、16-bit offset。之前的 `0xc2` 是 framing/对象不匹配；正确 framing 下读通。
- **结果**：BRD/OBD/OEM/IMG/RPR 可读；其余 tag（APP/BBX/DEM/ECC/NEN/NVL/OMS/PPO/RRL/SEN/ULF）`0x9f`（对象不存在），ROM `0x10f`。对象头：`BRD`+0x03 size 0x15000、`OBD`+0x02 0xe001、`OEM`+0x01 0x20000、`IMG`+0x01 0x4000 + 版本串 `G005.0000.98.01`（与 nvidia-smi 的 InfoROM Image Version 一致）、`RPR`+0x02 0x101c010。
- **行为**：size 被遵守（4/8/0x10/0x40/0x100/0x1000 均按字节返回），受 MNOC 4160 B 包限制最大 0x1000/次；**offset 被忽略**（0x4/0x10/0x100/0x800/0x1000 均从对象头返回），所以每个对象只能读前 0x1000。size=0 返回空成功。
- **IMG 内容**：前 0x1000 含 devinit 风格脚本名（init/mclk/temp/pafl）和 RISC-V 指令。但 nova-core FSP 文档明确 Hopper/Blackwell 没有 FWSEC-FRTS/devinit 阶段；prior report 也把 devinit 放在不可变 VBIOS ROM。InfoROM 的活作用按 nova 文档是 **PRC 持久 knob 存储**。因此这不是 PL3 devinit 注入路径；INFOROM 写等价于 PRC 持久化（补27 已列为绝不做）。
- **未发送任何写/重建子命令**；原始对象字节未入库（固件数据不重分发）。
- **日志**：`logs/prc-sweep-full-2026-12-03.txt`、`logs/inforom-read-2026-12-03.txt`。
