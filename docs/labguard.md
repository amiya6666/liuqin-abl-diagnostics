# LabGuard · 栈保护与复制前检查

仅用于无块设备的 QEMU virt。此分支依赖本地 Mu、LabRam 目标和实验跳板。没有生成 Android 镜像。原厂 ABL 的最终内存所有权仍未确认，本版只接受与内嵌合成 DTB 完全相同的交接数据。

## 布局与检查顺序

- 在跳板自身启用无栈 EL1 复位向量。限定源位置和 DTB 地址，检查原厂 FV 字段、DTB 头、MMU 和数据缓存关停状态。复用载荷内 16 KiB 临时栈做准入解析，本次编译 admit 栈帧 6848 字节。此时尚未写入 FD、私有向量页或 PrePi 工作区。
- 使用诊断解析器检查机型、RAM 完整覆盖、memreserve、保留区、空 EBUFF、显存、DTB 和 initrd 边界。工作区保守覆盖 [0xF9C00000,0x100000000)。源起点至显存之间不接受其他保留项。最后逐字节核对合成 DTB，拒绝未明确认可的数据。复制前后各校验 FD CRC32。此项检查针对意外损坏，不提供身份认证。
- 堆的右端从 0xFF800000 收缩至 0xFF7FF000。[0xFF7FF000,0xFF800000) 仅生成保留资源 HOB，跳过 MMU 映射。栈 [0xFF800000,0xFFC00000) 保持 4 MiB。首次模拟发现用 Conv 拆分的栈仍被 DXE 作为可分配区域，已修正为 BsData，并检查栈 GUID HOB、实时 SP 和实际 EFI 类型。
- PrePi 开启 MMU 后用 AT S1E1W 检查保护页写转换失败和 1024 个栈页可写恒等映射。DXE 的实验异常库保留 0xF9C00000 私有无栈复位向量。该固件以退出为目的，不支持通用异常恢复或后续操作系统使用的完整中断服务。

## 最终模拟结果

|试验|结果|
|---|---|
|11 个保留区冲突位置|私有页、堆、页表、保护页、栈、FD、末页、源、DTB、initrd、显存全部提前复位|
|其他输入拒绝|既有冲突样本、64 位回绕、EBUFF 元数据、RAM 缺口、未知树、initrd 跨界、超长树、缺原厂卷、CRC 损坏均在复制前退出|
|跳板及 PrePi 未定义指令，计时异常|全部请求复位|
|PrePi 开启 MMU 后与 DXE 显示驱动入口分别越界|测试副本设置 SP 到栈下界，执行一次向下 16 字节压栈。两次均报告 Data Abort，故障地址 0xFF7FFFF0，异常入口 0xF9C00200。保护页预填内容不变。约 0.042 和 0.082 秒收到 guest-reset|
|正常倒计时|显示区域有输出，约 24.064 秒收到 guest-reset|
|独立快照|35 条描述符，26 个活动表页，SP 0xFFBFEA30。表页位于 [0xFF7E5000,0xFF7FF000)。保护页末级描述符无效，栈为类型 4，FD 为类型 0，无未经验证的高地址分配|

所有注入仅修改临时模拟副本。负向测试比较完整 FD 及若干关键页的最终内容，不能排除写后恢复。未增加存储驱动，未验证物理硬件写保护。保护页仅在 MMU 开启后生效，无法覆盖跳过整页的访问、早期临时栈、DMA 或总线挂起。复位依赖同步异常可达或正常执行到倒计时。

## 复核

先按 [LabRam](labram.md) 准备本地依赖。运行生成器后用相同 Mu 参数构建 Platforms/PalimaPkg/LabGuard/LabGuard.dsc，再执行余下命令。

```sh
python -B uefi/guard_layout.py /path/to/mu74
# Build LabGuard with the local Mu toolchain.
python -B uefi/guard_image.py /path/to/mu74/Build/LabGuard/RELEASE_CLANGPDB/FV/SM8475_EFI.fd
python -B tests/labguard.py
```

固件含构建时间，快照和注入位置依赖本次二进制。更换工具链或构建后需独立核对位置和摘要。私有输入、快照和固件均未发布。

- guard.fd.offline SHA-256 `3a669f0ce73c02861f1e5d74ab5812366ef432cef28cbd24a58e5779f0f58593`
- guard.bin SHA-256 `0fbab19b09c9901845de82437d2a0f5ae2b4cc1389ef45f3345b5236d53aca14`
