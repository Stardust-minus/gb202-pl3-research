# MSI 固件 Secure Boot 变量属性封锁（<bench-host> / 7.0.0-31）

日期：2026-12-03。目标：无 BIOS、无控制台下让内核放行自签 nvidia.ko。
结论：**固件层问题，系统内无绕过点，需要 BIOS 关闭 Secure Boot（或 SetupMode）。**

## 现象

- `SetVariable`（BootServices，经 GRUB 模块直接调 RuntimeServices）对新变量返回 SUCCESS，
  但存储丢失 RT 属性：写入的 `MokSBStateRT` 在运行时 efivarfs 不可见；请求 0x06/0x03 均如此。
- `GetVariable`（BootServices）把属性谎报为 0x07（NV|BS|RT）：连 shim 写入、运行时属性为
  0x06 的 `MokListRT`，GRUB 读回也是 0x07。
- 删除是假删除：`SetVariable(name, attrs=0, size=0)` 返回 SUCCESS，变量仍在（`delrt` 后
  `existsrt` 仍成功）。
- 更新沿用旧属性（MokListRT 的 0x06 经我们重写后仍是 0x06、能存活）。

## 后果链

1. EFI stub 判定 SB 关闭要求 `MokSBStateRT` **不含 NV** 且值 1
   （drivers/firmware/efi/libstub/secureboot.c）。属性丢失/谎报 → 永远判为 enabled。
2. shim 的导入依赖同一属性判定（mok.c `import_one_mok_state`：缺 `yes_attr` 或带 `no_attr`
   即删；`MokSBState` 的 `no_attr` 是 RT）→ 同样失效；且假删除使“删掉重建换属性”不可行。
3. MOK 登录随之不可用：MokList 不存在，我们创建后同样被 shim 当坏变量；实测把 provider
   证书以合法 ESL 追加进 MokList（SD_enr=ok）后，下次启动 MokListRT/MOKvar 表里没有它
   （`sd_enr=ok, sd_msz=ok`；dmesg 只有 Canonical 那一张）。

## 已排除

- efivarfs 直接写：0x03/0x06/0x02/0x01/0x05/0x0F 创建全部 EINVAL；仅 0x07 成功。
- `Setup`、`SecureBootSetup` 变量：EROFS；`SecureBoot` 全局变量 EINVAL。
- `/dev/efi_test`（能绕过 QueryVariableInfo 预检）：被 lockdown integrity 的
  `LOCKDOWN_EFI_TEST` 挡。
- 运行时 keyctl 注入 `.machine`/`.secondary_trusted_keys`：`.machine` 无 user-write、
  `.secondary` 要求内嵌证书签名 → ENOKEY/EACCES。`.machine` 已挂 secondary（信任开启）、
  `MokListTrustedRT` 存在，但证书仍只落 `.platform`。

## 现场资产（<bench-host>:<host-port>）

- `/boot/grub/x86_64-efi/setvar9.mod`：GRUB 模块（GPLv3，自建），命令 `setmoksb`；
  `enroll` 追加证书 ESL、`fixstate/fixrt`、还有各探针。
- `/boot/grub/grub.cfg` 末尾 `### setvar diag` 段：每次启动自动加载并执行；备份
  `/boot/grub/grub.cfg.bak-setvar`。
- `/etc/grub.d/25_setvar`：供 update-grub 持久化（当前只有 insmod+setmoksb，无诊断）。
- `/root/nv/`：efiset（efi_test 工具）、nvidia 变体与批次脚本。
- 构建树：本机 `/tmp/grubbuild`（2.12 + automake-1.15）。

## 解除条件

1. **首选**：BIOS → Security → Secure Boot = Disabled，保存（F10）。重启后
   `sig_enforce` 应为 N、lockdown 应为 none，直接恢复 d/c 批次。
2. 备选：给一次 KVM/键盘。注意 MOK 登记也可能被同一属性 bug 拖死，优先级低于 1。

## 备注

- 关机/重装 provider 侧不会清掉本结论；grub.cfg 备份存在，随时可还原。
- 诊断段每启动会写 `sd_*` 到 grubenv，无副作用；`sd_pre/sd_prert=ok` 表示上一轮变量
  跨启动存活。
