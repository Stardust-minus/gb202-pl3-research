# 固件文件补丁试验台（580.178.04，SB 开启下）

日期：2026-12-03。Secure Boot 挡住自编译模块后，改用“直接改 `gsp_ga10x.bin` 的签名段 +
加载 Canonical 签名的 open 模块”。等价性已验证。

## 台架

- 模块：`linux-modules-nvidia-580-open-7.0.0-31-generic`（Canonical Signed，
  `/lib/modules/7.0.0-31-generic/kernel/nvidia-580-open/nvidia.ko`）。proprietary 版与
  DKMS 版已移到 `/root/nv/prop-off`、`/root/nv/dkms-off` 避让。
- 固件：`/lib/firmware/nvidia/580.178.04/gsp_ga10x.bin`，原厂备份 `...bin.orig`。
- 签名段：`.fwsignature_gb20x`，文件偏移 74993775，0x1000。cc 段在 74989679。
  段提取件 `sec173_orig.bin`/`sec178_orig.bin`/`sec178_cc.bin`（/root/nv）。
- 结构：`gsp_ga10x.bin` 是 RISC-V ELF（未 strip）；`.fwimage` @0x40，size 0x4783000；
  `.fwversion` 之后依次为各芯片 `.fwsignature_*`，各 0x1000。`readelf -SW` 可复核。
- 签名段布局：4×0x180 的 ECDSA P-384 区（`r||s`，0x214/0x414/0x614 步长 0x200，
  0x194/0x394/0x594 起为 0x80 零填充）；`0x10` = 记录大小（原值 0x200）；表 `0x814`；
  `0x878` = count（原值 0）；`0x87c` = mode（原值 1）；`0x880/0x884` 鉴权绑定。
  驱动侧对应物：模块内嵌 FMC 带 `PKEY(0x61)/SIG(0x60)/HASH(0x30)/IMAGE(0x34a48)`。
- `/root/nv/fwrun.sh <spec...>`：stop_gpu → 还原 → 打补丁 → modprobe（ignore-install）→
  nvidia-smi 触发初始化 → 抓 dmesg → rmmod → 还原。
  spec 形式 `off:size:val`（十六进制），另有 `overlay:<file>`、`reloc`（0x14→0x414，
  0x380B）、`swap`（0x414↔0x614，各 0x200B）。
- 触发初始化必须 `nvidia-smi -L`（模块 load 本身不 probe GPU）。

## 等价性校准（与旧模块法一致）

| 测试 | 结果 |
|---|---|
| 原段基线 | 正常启动 |
| 0x10 记录大小 0x280 | 0x1d（重试 4 次后失败），与模块法相同 |
| 0x878 count=0（原值） | 正常启动 |
| 0x878 count=0xc | 0x4a（0xb 亦报错；表为空，count≠0 即坏） |
| 0x87c=2 + 0x414 翻转 | 0xb |

## 本轮数据（580.178.04）

- 记录大小（0x10）窗口 [0x180,0x200] 复现：0x17f→0xb，0x180→启动，0x201→0x1d，0x280→0x1d。
- slot0/1 内单字节翻转 0x100/0x180/0x2a0 → 0xb（0x180 是 slot0 末记录区）。
- 填充 0x1a0/0x3a0/0x594 → 启动（填充不敏感）。
- slot2/3 内翻转 0x414/0x454/0x494/0x4d4/0x614/0x654/0x694/0x6d4/0x784 在 mode1 全部启动。
- mode2 下：0x414 翻转→0xb；reloc→0xb；swap→0xb（mode2 激活 slot2/3 校验）。
- mode1 下：reloc→启动；swap→启动。
- cc 段整段覆盖（mode1 和 mode2）→ 0xb；本固件与 cc 段不配套。

## 结论

- 178 与 173 解析器行为一致（窗口/值/错误码全部对应）。
- **mode1（驱动默认）只校验 slot0/1 对；slot2/3 完全不参与**。marker/占位改这两块不报错。
- 现有任何改动都过不了 slot0/1 对应的哈希/对账（0xb），cc 段不符。
- 攻击面仍指向：让 slot0/1 的内容在通过校验的同时影响运行行为（描述符/指针/表），或
  利用 FSP 分帧与剩余 surface。

## 注意

- 用户态是 580.173.02、内核模块 580.178.04，仅做内核侧实验可用；需要 nvidia-smi 全功能
  时应装配套用户态或恢复 DKMS（需 SB 关）。
- SB 关闭后自编译模块仍更灵活（mode 6/7 的 SCOPY 行为已用文件等价操
作复刻）。

## 2026-12-03 晚（前置研究对齐后补测）

- `.fwimage` 体字节 `0x100` 翻转：无论有无 `NVreg_RegistryDwords=RmDisableCotCmd=1`，均 `0xb`。
- `RmDisableCotCmd` 在本固件（硅片）无效：`kfspGspFmcIsEnforced_GH100` 硬返回 1；且按前置
  研究它其实是**位域**（`0x1` FRTS-sys、`0x4` FRTS-vid、`0x10` GSPFMC 宿主驱动 FMC 路径），
  我们只测了 `0x1`。`RmDisableFspFuseErrorCheck` 未测。
- 前置结论对齐见 `prior-art-audit-shuttie.md`：公钥替换 + COT 字段已被前人关闭；签名段 sweep
  已到停止条件。本文件的数据只是 178.04 对 595 结论的复现，不是新面。
- 仍开：第二 host buffer、合法 mode2 布局、`0x836` 边界、TOCTOU；kexec 是做这些的前提。
- `fwrun.sh` 已改为把原始 dmesg 落盘到 `/root/nv/fwlog/`，后续每轮可复查。
