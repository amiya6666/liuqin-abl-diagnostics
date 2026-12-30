# LabRam · 独立 UEFI 内存布局实验

本版针对[原版审计](ownership.md)的三个问题。仅在 QEMU 运行，未提供 Android 启动镜像。旧版的 FD、跳板和快照校验仍可使用。以下地址均为物理地址，区间右端不含。

## 更改与实测

1. 从原实验清栈区划出 [0xF9C00000, 0xF9C01000) 作为专用保留页。前 2 KiB 放 16 个异常入口，偏移 0x800 放 CNTVCT 起始值。计时仍读取 ARM 架构计数器。跳板先用自身向量，PrePi 再切到新页，DXE 采样时 VBAR_EL1 为 0xFF796000。原厂 FV 文件范围保持一致，[0xA7400000,0xA8000000) 未观察到预填值变化，包括 0xA7600000 的旧向量页。专用页内只有预期的向量片段和时间戳偏离预填值。剩余旧清栈区保留，不回收。
2. 入口汇编和 BuildStackHob 共用 PcdPrePiStackBase 与 PcdPrePiStackSize。将原有 4 MiB 栈放到堆顶 [0xFF800000,0xFFC00000)，替代原先的 256 KiB 声明。PrePi 检查实时 SP 和区域边界，HobConstructor 使用栈底作为分配上限。模拟 DXE SP 为 0xFFBFEA30。按栈 GUID 找到唯一对应 HOB，全部 1024 页都有清栈痕迹。堆底 0xFA000000 到栈底共 88 MiB，仍含 HOB、页表和已加载模块，不能全部视为空闲。
3. 移除 [0x800000000,0x830000000) 与 [0x840000000,0x980000000) 的高地址 RAM 条目。保留中间的 HYP 保留区。DXE 表中所有常规可分配段都在上述 88 MiB 内。遍历目标两段的每个 2 MiB 窗口，未见有效块或下级页表。此结论仅适用于该次模拟中的 EL1 页表。

TTBR0_EL1 为 0xFF7FF000，TCR_EL1 为 0x280803518。活动页表共 26 页，范围 [0xFF7E6000,0xFF800000)，均有类型 4 分配 HOB。检查 33 条 EFI 描述符未见区间重叠。FD 为类型 0，复制后与 4 MiB 输入一致。RMTFS 及其到专用页之间的预填区未见变化。显存净变化仅在两个预期绘制区域。快照无法检测写后恢复或同值写入。

## 保护与异常

保留旧版内层 DXE 卷全部字节和配置，未新增 UFS、SDCC、持久变量或 PMIC 模块。模拟器无块设备。只读约束面向存储，实验需要写模拟 RAM 和显存。未证明任何实机硬件级写保护。跳板额外限制模拟源地址、DTB 起址、魔数和大小。这些检查不能代替运行时内存所有权验证。

两次正常模拟均显示文字并请求 guest-reset，耗时 24.109 秒和 24.054 秒。缺原厂 FV、超长 DTB、FD 校验失败、跳板未定义指令、PrePi 未定义指令和不一致的起始计时值均在 0.05 秒内请求复位。故障只注入临时模拟副本。两处异常目标分别为 0xA8080A00 与 0xF9C00200。CRC 在复制后检查。早期超时依赖检查点，DXE 倒计时需执行到显示驱动。不能保证总线挂起或任意死循环时复位。

页表与向下增长的栈相邻，无防溢出保护页。私有页是实验布局的保留，原厂 ABL 是否交还相关内存仍未证实。尤其不能据此向实机 0xFFC00000 复制 FD。

## 本地复核

需要与原实验相同的 Mu 2412.74 工作树、私有 Early 目标、本机工具链、原实验跳板及板级输入。仓库不分发这些依赖。先运行生成器，再在该工作树的 Mu 环境中对 Platforms/PalimaPkg/LabRam/LabRam.dsc 依次执行 genc、modules、fds。目标 AARCH64、RELEASE、CLANGPDB，定义 TARGET_DEVICE=xiaomi-liuqin、FDT=liuqin、MEMORY_PROTECTION=TRUE、SHIP_MODE=FALSE、BUILDID_STRING=local。

```sh
python -B uefi/private_layout.py /path/to/mu74
# Build the LabRam DSC in the configured Mu environment before continuing.
python -B uefi/lab_image.py /path/to/mu74/Build/LabRam/RELEASE_CLANGPDB/FV/SM8475_EFI.fd build/uefi
python -B tests/labram.py
python -B tests/labram.py --snapshot
```

build/uefi 需含原 fb.fd.offline、fb.S、fb.bin、stock.fv 和 board.dtb。快照测试固定本版 FD 哈希、采样栈帧、内存表位置和已观测根表。移植到其他构建必须重新核实寄存器与地址。当前输出的 SHA-256 如下。

- lab.fd.offline 为 `422418995b41e1594728769f3e254a4a85a47fa5756fa886b9079a0dfd559249`
- lab.bin 为 `0aa1fb41330d31f871329ba45430d50ee970979f69c68df2f3b317a5d942e026`
