# Xiaomi Pad 6 Pro · liuqin ABL diagnostics

Early AArch64 EL1 handoff diagnostics for SM8475. The read-only probes have limited device observations. The separate UEFI experiment remains simulation-only. No firmware, device dumps or flash tools are included.

研究 MIUI 14.0.6.0 TMYCNXM 的 Android Bootloader 交接。这个程序检查入口条件和设备树，在条件允许时把内存区间画到已有显存，并按检查结果延时请求重启。它无法启动 Windows，也不包含完整 UEFI。

**尚未确认实机能否使用 [0xFFC00000, 0x100000000) 这 4 MiB。** 请勿据此放置固件或清栈。COVERED 只代表设备树报告的 RAM 覆盖了候选范围，不能排除未声明的固件占用。UNKNOWN 表示信息不足，CONFLICT 表示发现冲突。

## 跨启动页面对照

[LabGuard 栈保护与准入实验](docs/labguard.md) 在 QEMU 中验证复制前拒绝冲突，以及 PrePi 和 DXE 栈越界后的复位。该分支只接受合成交接数据。

[两次同版实测](docs/page-map.md) 中，目标区域 1,024 页里有 1,023 页标签不同。单次启动内五轮未测得变化。没有在实机上复制 FD。

[ABL 交接与 UEFI 写入审计](docs/ownership.md) 包含模拟快照、页表遍历、两段栈的差异以及尚未验证的内存归属。

[LabRam 离线修订](docs/labram.md) 将早期向量和时间戳迁入专用页，统一实际栈与栈 HOB，停用两段未经验证的高地址 RAM。已通过 QEMU 复核。实机仍只测试过独立诊断。

## ELF 专项检查

[wide-elf](docs/elf.md) 实机曾观察到三处通过基本段检查的 AArch64 ET_DYN，旧固件参考库未命中。[wide-buildid 判读与复现](docs/buildid.md) 增加动态段检查和本地 MIUI 共享库 Build ID 比对。后续实机没有再次观察到这三个头，无法确认来源。

## 可选的 FD 只读采样版

[wide-fdscan 离线实验与读屏说明](docs/fd-scan.md) 使用独立的 `--fd-scan` 构建开关。默认构建仍是 EBUFF 版。上一版 wide-ebuff 实机显示 EBUFF EMPTY、COUNT 0、NO REG DECLARED 和 FD RAM HITS 1，没有列出的 FD 冲突。空节点不提供物理空闲证明。

## 先前的实机观测

以下为同一台设备不同历史构建的计时推断。零等待基线约 9.928 秒。不同版本的分支含义会变，不能跨版本套用计时表。

|历史构建|扣除基线后的秒数|当时能推断到哪一步|
|---|---:|---|
|wide / wide-reverse|10.007 / 20.005|正反计时与执行到 EL1 分支一致|
|wide-compat-model|26.988|与原厂 model 和 compatible 精确匹配分支一致|
|wide-layout|9.018|进入旧版结构错误分支|
|wide-nodes|33.007|进一步定位到 memory 下出现子节点|
|wide-mem|19.944|与旧版 48 条区域上限耗尽一致，未取得可读画面|

原厂匹配组合为 `Liuqin based on Qualcomm Technologies, Inc SM8475` 和按顺序排列的 `qcom,cape-mtp`、`qcom,cape`、`qcom,mtp`。

上一版 wide-timing.img 实机屏幕显示 EL1、入口 0xA8080000、X0 指向 0xB7DFD000、50 条记录、一个显示为 EBUFF 的子节点及 UNKNOWN。显存从 0xB8000000 开始，保留至 0xBAB00000，1800 × 2880，步长 7200，格式 A8R8G8B8。观察到的 RAM 区间 [0xF1400000, 0x100000000) 包含候选区，未看到与候选区相交的显式保留记录。该次扣除基线后为 28.749 秒，超出判读窗口，以屏幕为准。

旧版将名称转成大写，不能确定原始大小写或属性列表。旧版能画图说明解析器没有在该子树遇到 reg 等被拒绝的属性。新版对直接名为 `ebuff` 的节点增加属性面板，详见[专项读屏说明](docs/timing.md)。[独立 DXE 实验](docs/uefi.md) 复用同一绘图源码。

## 当前源码和边界

- [入口与异常向量](src/diag_entry.S) 检查 EL1、MMU、缓存、寄存器和入口地址，安装异常向量后可经 PSCI SYSTEM_RESET 请求复位。计时依赖程序继续运行。若未到入口、死循环或复位调用失败，无法保证退出。
- [设备树解析](src/diag_map.c) 最多记录 256 条。只有符合预期的 memory 子树元数据才能继续，未知描述会阻止绘图。[显示逻辑](src/diag_view.h) 优先列出候选 FD 和显存附近的六条记录，其余按地址分页。见[计时表和读屏说明](docs/timing.md)。
- 程序使用自身 RAM 和栈，通过检查后会写显存。没有 UFS 驱动、分区操作、持久变量存储或直接 PMIC 操作。无法保证外部固件的复位行为或错误内存映射下的安全性。

## 本地复现

需要 Python 3.11+、带 AArch64 后端的 Clang、LLD 和 qemu-system-aarch64，均加入 PATH。在仓库根目录运行，构建输出在 build 目录。复核环境为 Python 3.15.2、Clang 23.1.6 和 QEMU 10.2.0。

```sh
python build.py
python -B tests/smoke.py
```

测试使用 QEMU virt、3 GiB 虚拟 RAM、合成设备树和独立 EL2 → EL1 跳板，不连接平板。检查 256 条记录下的返回码、约 24 秒的复位、显存非零、无块设备以及候选 4 MiB 前后内容相同。此测试无法证明物理屏幕点亮，也不能排除临时写入后又恢复。

运行 `python -B tests/smoke.py all` 可依次验证下表14 个场景，约需七分钟。把 `all` 换成第一列的名称可单独运行。默认只运行第一项。每项使用独立的 QEMU 进程，测试共用 build 目录，请按顺序运行。

|合成样本|输入变化|预期 X22|等待秒数|显存末态|QEMU 实测秒数|
|---|---|---:|---:|---|---:|
|rows256|256 条，RAM 覆盖候选区|0|24|非零|24.063|
|last-conflict|最后登记的第 256 条 initrd 与候选区前 4 KiB 重叠|21|26|非零|26.045|
|overflow|initrd 成为第 257 条|30|20|全零|20.034|
|unsafe-child|memory 子节点含 reg|48|33|全零|33.010|
|bad-stride|显存步长由 7200 改为 7196|24|16|全零|16.014|
|empty|空 ebuff|22|28|非零|28.065|
|opaque|ebuff 未识别属性|48|33|全零|33.009|
|reg-hit|假定 2+2 编码后与目标相交|53|40|全零|40.016|
|reg-other|假定区间恰好结束于目标起点|52|39|全零|39.045|
|reg-bad|地址加长度溢出|48|33|全零|33.051|
|metadata|模拟 ebuff 子节点仅含已识别的元数据|22|28|非零|28.026|
|unterminated|节点名未终止|41|37|全零|37.040|
|root-name|根节点名非空|43|38|全零|38.032|
|exception|只在模拟副本中将调用解析器的指令替换成 BRK|未返回，初值 0|0|全零|0.001|

本次计时使用从 wide-ebuff.img 解压的载荷，异常用例单独注入断点。14 项均收到 guest-reset，候选 4 MiB 前后逐字节相同。异常样本为加载前注入的 BRK，正常镜像未被修改。

X22 是在模拟器里读取的内部状态码。本版将绘图结果分为 24 秒 COVERED、26 秒 CONFLICT、28 秒 UNKNOWN。仅适用于完整走完倒计时的路径。未通过绘图检查的分支有独立计时，例如含未知地址描述的子节点仍对应 33 秒。详见[完整计时表](docs/timing.md)。模拟的 ebuff 名称和属性不代表实机观测。显存检查只覆盖 1800 × 2880 × 4 字节的画面区域，针对空节点及单属性样本额外检查首行属性是否出现白色像素，未逐字检查。

[历史离线测试摘要](docs/offline.json) 属于旧版 wide-pages.img，不能用于新版计时判读。它记录了 28 个样本及 13 种计时。unchanged 指候选区内容前后一致，status 是内部返回码，expected_delay 和 seconds 的单位为秒。独立测试与历史样本存在重叠，历史矩阵中依赖私有固件的测试未随附。

### 可选的离线封装

仅当本地已有匹配的 board.dtb 时运行 `python pack.py /path/to/board.dtb`。脚本校验输入 SHA-256，生成 Android v2 格式的 build/wide-ebuff.img，不下发到设备。DTB 和生成镜像均不分发。不同工具链可能导致哈希变化。

|文件|参考 SHA-256|
|---|---|
|board.dtb|`12f6780ab88d91b6f9b5deff95bd1c6bb1a61dbc8538a633d68be96cc14b5d73`|
|gate.bin|`b503503f9cb227c69850ed9a25bc19a1c7d291a10df28ab0717d6c2eedca022f`|
|wide-ebuff.img|`1b71e59ae551fec9646be698d1737cb8f8e249c0fa6c86f405df485c696b1b5d`|

后续最有价值的证据是同版本固件交接时的脱敏区间表、memory 子节点属性名与显存参数。请勿提交序列号、令牌、原始设备树、固件或分区备份。

相关平台差异见 [Project Aloha #480](https://github.com/Project-Aloha/mu_aloha_platforms/issues/480) 与 [#481](https://github.com/Project-Aloha/mu_aloha_platforms/pull/481)。本项目独立于 Project Aloha。
