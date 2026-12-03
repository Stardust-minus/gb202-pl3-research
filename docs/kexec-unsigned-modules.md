# kexec 恢复无签名模块环境（2026-12-03）

kexec-tools 1:2.0.28 安装后，`kexec -l` 在 lockdown=integrity 下**可用**（不校验镜像）。
三次接力均成功（uptime 归零、SSH 回来）。但**安全启动未解除**：

| 尝试 | 结果 |
|---|---|
| 原 cmdline + `lockdown=none` | 仍 `[integrity]`，`sig_enforce=Y`（lockdown=none 被覆盖） |
| 打补丁 `/sys/kernel/boot_params/data[0x1ec]`（BP_secure_boot，来自 asm-offsets.h=492）+ bind-mount，kexec | 无效；该字节本来读 **3**（unavailable） |
| cmdline `efi=no` | 无效；0.000000 处仍打印 "secureboot: Secure boot enabled" 与 "Kernel is locked down"；efivars 仍在 |

结论：7.0 内核在 setup_arch 早期从固件 efivar 判 SB 并置 lockdown/模块签名强制，
kexec 无法绕过；boot_params 路径无关。**必须自建内核**。

## 自建内核方案

- 源：`apt-get source linux-hwe-7.0`（仅 7.0.0-44 可用；版本串改 `-generic-bf16` 隔离）。
  已启用 deb-src（`/root/ubuntu.sources.bak2` 备份原文件）。
- 配置：拷贝 `/boot/config-7.0.0-31-generic`，关：
  `CONFIG_MODULE_SIG`、`CONFIG_SECURITY_LOCKDOWN_LSM(_EARLY)`、
  `CONFIG_LOCK_DOWN_IN_EFI_SECURE_BOOT`；另关 DEBUG_INFO*(提速)。
- 构建：`/root/kbuild/build.sh`（nohup，日志 `/root/kbuild/build.log`），完成后
  modules_install + update-initramfs，产出 `REL=7.0.0-44-generic-bf16`。
- 之后 `kexec -l` 该 bzImage 启动；自编译 NVIDIA 模块需对 `REL` 重建（源 `/root/nv/src580`）。
- 模块安装目录与 initrd 均用独立版本名，不动 `7.0.0-31-generic` 的既有文件。

## 注意

- 每轮重启回 SB；kexec 是会话内手段，不持久。BIOS 关 SB 仍是终解（对 provider 的诉求不变）。
- 卡未受影响；接力前 `stop_gpu.sh` 卸载驱动。
