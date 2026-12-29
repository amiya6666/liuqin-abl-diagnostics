# wide-buildid · 识别 MIUI 共享库候选

## 为什么继续检查

旧版 wide-elf 实机画面中，相对 0xFFC00000 的偏移 0x188000、0x374000、0x377000 有 AArch64 ET_DYN 通过基本段检查（L），程序头数分别为十进制 13、9、10。旧固件指纹均未命中。0x3930C0 显示 X。旧版没有记录 GNU Build ID，无法事后补算。

按位数、机器架构和程序头数筛选，这三项在本地 MIUI 索引中分别有 5、237、490 条路径。第一组包含两条 libc.so 路径以及 ASan 和 Scudo 库。单凭程序头数量无法认定任何一项。ET_DYN 也可能是位置无关可执行文件。

## 离线复现

沿用 [ELF 测试环境](elf.md)。运行合成测试无需提供固件。后面三条命令需要自行准备解包后的库目录和板级 DTB。

```sh
python -B tests/build_id.py
python -B buildid_index.py /path/to/unpacked-libs
python -B build.py --build-id
python -B pack.py /path/to/board.dtb --build-id
```

索引器递归查找普通 .so 文件，最多读每个文件开头 1 MiB。先在本地解包 super 和所需 APEX。将 build/buildids.json 与同一次生成的 build/wide-buildid.img 配对保存。重新生成索引后须重新编译，编号可能变化。build/buildids.h 只用于编译。不要提交个人路径、原始内存、库文件或这些生成物。

## 如何读屏

在第 0、6、12 秒按 4 字节对齐扫描 [0xFFC00000, 0x100000000)，比较整窗 CRC32，最多显示前 24 条。每轮刷新明细。正常路径约 24 秒请求 PSCI 复位。沿用 EL1 异常向量和准入检查。候选区只读，输出写入已有帧缓冲，不复制 FD，不访问存储或控制 PMIC。异常处理无法保证在总线挂起或复位服务失效时退出。

除计时外数字均为十六进制。OFFSET 相对窗口起点。S 沿用[结构检查状态](elf.md)。ARCH 是 e_machine，PH 是程序头数。

|列|含义|
|---|---|
|N|PT_NOTE 内的 GNU 类型 3 标识，接受 4 到 32 字节|
|D|PT_DYNAMIC 在最多 256 项内读到 DT_NULL|
|O / P|动态段通过时，分别表示见到 DT_SONAME 标签、DF_1_PIE 标志|
|NEED|DT_NEEDED 项数，不解析字符串|
|LVL|0 无匹配，1 仅头和程序头表 CRC32 一致，2 仅 ID 一致，3 两者都一致|
|REF / TIES|最高等级首条索引编号及该等级路径数。在配套 JSON 查 id，并列时需复核其他同等级记录|

Y 表示找到，T 表示读取受限，X 表示无效，短横线表示未观察到。仅按文件偏移尝试读取，绝不跟随虚拟地址、入口或动态指针。内存页可能不连续，加载布局也可能和文件布局不同。动态段缺失不排除 ID 命中。1 级可能包含 ID 不同的记录，不能用于认定身份。

## 本轮验证仅在电脑上完成

本地 V14.0.6.0.TMYCNXM 的 system、system_ext、vendor、odm、product 及 27 个 APEX/CAPEX 中共索引 6,314 条 ET_DYN 路径，其中 6,220 条取得可用 ID，去重 6,111 个。94 条在所取前缀中未得到唯一可用 ID。范围不含 APK 内全部库或后装更新。

1. 合成样本复现了跨架构共用 ID 的歧义。加入 ELF 位数和 e_machine 过滤后，10 行画面断言通过，覆盖同架构别名、损坏的注记、缺少 DT_NULL 和窗口边界。旧版 11 行回归通过。
2. 把原厂 Runtime 的 32 位和 64 位 libc、libm、libdl、libdl_android 共八个完整文件放到模拟窗口，执行最终镜像解压后的载荷。逐行核对画面，全部为 3 级，每项两条路径（Runtime 和 bootstrap）。约 24.06 秒复位。元数据、冲突、覆盖缺口和异常注入均提前退出。
3. 与 wide.img 比较，整包 18,382,848 字节，压缩载荷 18,143,450 字节，解压后 57,027,072 字节。除内核区及 Android 头摘要外一致。EL1 向量与 wide-elf 相同。本地镜像 SHA-256 为 `71f9c8918bd780770aad85d66b69d8b30d37b704a93d425563e2e4338971a4a8`。

即使实机多处获得 3 级匹配，也只能支持这些字节与已知 Android 库有关。仅凭这些字段不能确定写入时间、上一轮运行来源、当前所有权或可覆盖性。继续保留整个窗口。
