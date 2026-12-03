# 前置研究审计（shuttie/bf16-unlock-blackwell-research）

2026-12-03。本地早有完整克隆：`/root/research/bf16`（同 repo，origin 一致）。用户确认指的就是这个库。
结论：我们 12-03 列的两条“新路”里，**换公钥/自签已有否定结论**，计划需改写。

## 前人已关闭的（本机不用重跑）

- COT 公钥替换 + 自签：`experiments/05` 05.18。self-signed P-384 对，密钥/签名双换 →
  `0x1db`（“COT public key not accepted”），且与 `0x377` 哈希失败不同码。密钥被另行
  锚定，host 不能提供；是熔丝还是 FMC 内未定，另有“按会话派生”猜测未测。
- COT payload 字段变异：`tools/driver-harness/cotkey`、`fmc_oracle.sh` 系统做过偏移/大小/
  hash384/version/size。字段是验证输入，单独改不动。
- 签名段（`experiments/09`，两卡）：
  - slot0/1 翻转 → `0xaff` info `0x1`；slot2/3 翻转 → 启动（惰性）。
  - 记录大小 `0x10` 有界 `[0x180,0x200]`；低于 → info `0x7`/`0x1`，高于 → `0xaaa`。
  - 表项 `0x814/0x818/0x81c` 与 `0x880/0x884` 均绑定鉴权（info `0x2`/`0xb`）。
  - 模式 `0x87c` 合法集 `{1,2}`；mode2 结构性接受、必达鉴权并 info `0xb`；其余 `0xa0f`。
  - 签名指针 4B 对齐 + 首字 marker（`0x885`/`0xa97`）；启动器大小须 4KiB 对齐、256MiB → `0x836`；
    radix3 实际 pin（`0x83e`）；heap `nonWprHeapSize` 1:1 杠杆；容器哈希绑定，改密文 1 字节 → `0x33`。
- 停止条件原文：uniform bounds refusals close the section; the boot race is the container's
  remaining input surface（`IDEAS.md` C34）。

## 仍开（前人自己列出的 limits / backlog）

- 签名指针指向**第二块 host buffer**（首字 marker）未试。
- **合法 mode-2 记录布局**未知（有 mode2 但无合法记录）。
- `0x836` 边界（16MiB–256MiB）未映射。
- 哈希检查与使用之间的 **TOCTOU**（C20 boot-input race）。
- FSP 帧/PRC（C13）、GSP HS 二进制加载（C44）、SR resume（C01）、跨版本移植（C37）。
- unsigned vBIOS loader（C42，Panchovix）：GB20x 可在驱动前加载改签 VBIOS，但需 Linux 615.x；
  本机 580.178.04 不够。

## 与本机台架的关系

- 前人跑 595.91.07；本机 580.178.04 的签名段行为与其 595 结论同构（我们的文件台只是复现）。
- 前人始终用**自编译驱动模块**（BF16_SIG/COT/WPR 注入点）；本机 SB 开着，任何开放项都要先
  kexec 恢复未签名模块环境。kexec 是前提，不是目标。
- 前人关键测量：FMC 容器为加密 HS 镜像（04），泄漏测试密钥的 16! 置换搜索为空（07.10），
  明文 RM 到不了 FMC——若走 ROP，链只能取自已鉴权镜像。

## 2026-12-03 补读：全部 5 条 issue（#1–#5, 均 open）

用户此前让读过一次；已重读并留档（原文缓存 `/tmp/issues/*.md`）。

- **#3（Hundsbuah）**：完成了 C39——Ada 载入 booter 的漏洞字段是**签名 blob 长度**：
  记录类型 2 之后，claimed ≤ host 且 host≠0 是仅有的检查；host 长度被 XFER 拷进
  `sp+0x48`、容量 `0x40`，canary 在 `sp+0xa8`，且**先拷贝后查 canary**，原地 XOR-0x5c
  解密同样按 host 长度。长度 (0x40,0x60] 不碰 canary——未被察觉的溢出窗 ≤0x60。
  （配套：`0x938` 写者经 engine-start→slot 计算调用可达；{5..9} 有写侧孪生
  `FUN_ram_015fee64`→0x9664/0x966C，但无读者；SS0/SS1 无宿主写也会漂移 6/7 周期，
  不能把 SS 读数当门。）
- **#4**：全 77 个 FMC bindata 阵列表：`hash[48] == SHA-384(整个容器)`（60/60）；595 上
  prod/debug 是完全不同的 286,078 字节（各自加密+签名），615 起 GB202 合并为 0 差异，
  GB10B 从不合并；PKEY 字段长度 595=97B、615+=104B；GB206 无自己的 FMC 归档。签名离线
  可验（每容器内嵌 P-384 键）——prod/debug 是构建输入问题，不是密码学差异。
- **#1（SevenKing9015）**：假设 Blackwell 的安全性固件可能按 GPU-CC 那样用每芯片熔丝私钥 +
  SPDM/ECDH **会话密钥派生**（专利 US 12,219,057 B2、arXiv 2507.02770）；可解释静态密钥
  搜索为何结构性为空。**未用加密 FMC 体验证**。
- **#2（alexandrosm，含 11-22 跟进）**：GB206 上关闭全部 RM/LPWR/PMU 路线——slot-1 捕获是
  Turing-only；`PMU_RISCV_EB` 等全是 Light Secure(PL2)、签名+全加密；RM 无处写
  `FEAT_OVR_PLM`；11 个内嵌 ELF 无 `0x8238xx` 字面量。
- **#5**：experiments/08 的 PRC-NVDM 0x13 期望已过期（现树从不发送）。

**对我方结论的影响**：issue #3 给出 Ada 类漏洞的精确字段类别（签名 blob 长度）与可检测窗口，
但 Blackwell 对应的 .fwsignature 长度字段均被边界拒绝（09.3/09.4）——要复刻 Ada 需另找
"第二把未检查长度"，与仍开清单一致（第二签名缓冲、0x836、TOCTOU）。issue #4 表明 FMC 是
加密容器、prod/debug 不同密钥，debug FMC 不是换 PKEY 就能跑（SEC2 另锚定，0x1db）。
issue #1 的会话密钥假说若成立，静态换键路线彻底关闭，需 SP 侧/运行期。
