# liuqin DXE 文字显示实验

[驱动](../uefi/FbGuard.c) 和 [ABL 诊断](../src/diag_view.h) 共用 [fb_text.h](../src/fb_text.h) 的像素填充、字形、字符串与十六进制输出。诊断镜像不包含 DXE 或 FD。这个 DXE 仅适用于隔离的模拟实验，未实机验证。

## 离线构建

在仓库根目录使用 Clang 与 LLD，指定本地 Mu 或 EDK2 的 MdePkg/Include 目录，其中应包含 AArch64 子目录。

```sh
python -B uefi/build.py /path/to/MdePkg/Include
python -B uefi/build.py /path/to/MdePkg/Include --fd /path/to/early.fd.offline
```

第一条生成 build/uefi/FbGuard.efi。第二条需要已有的实验基线 FD，脚本锁定 SHA-256，只替换最后一个显示模块，重新核对 PrePi、配置、其他内部文件和嵌入的 PE。输出 build/uefi/fb.fd.offline，大小 4 MiB。仓库没有提供基线、设备固件、模拟用启动跳板或 Android 封装。更改 FD 后需要同步实验跳板的 CRC。单独编译驱动无需基线 FD。

## 保护与局限

- 保留诊断 GOP 的小区域填充和心跳。文字在独立的 1620 × 128 区域绘制，先校验 UEFI 保留描述符和对应页的可写恒等映射。清理数据缓存并执行屏障。没有接管面板控制器或提供完整 GOP。
- 依赖固定显存及平台映射。这个实验驱动不解析 EBUFF，不从实机动态取得新地址。显示前的 UEFI 入口已在模拟 RAM 里复制 FD，因此不能用来探测真实地址是否可写。
- 保留原实验工程的早期异常向量及 PSCI 退出路径。DXE 倒计时 24 秒，计数器等待有循环上限。不能保证任意死循环、屏蔽异常或复位调用失败时仍可退出。
- 不添加 UFS、持久变量、分区或 PMIC 模块。模拟测试没有挂块设备，无法证明真机硬件写保护。

## 本地 QEMU 测试

使用私有实验基线和原有模拟跳板，更新 CRC 后在 QEMU virt 的 EL1 运行。正常路径采样确认出现文字、显存参数、倒计时与移动亮块。所有六项均收到 guest-reset。完整流程依赖未分发的输入。

|测试|秒数|
|---|---:|
|正常进入 DXE|24.243|
|FD 校验失败|0.175|
|缺少原厂卷|0.158|
|原厂卷字段无效|0.163|
|DTB 指针落入 FD|0.160|
|模拟未定义指令|0.159|

本次 DXE SHA-256 为 `6a16ca463f5191405f19eced6ff10aa3c48f26c639a34fd6a7771b7f52adbbc1`，FD 为 `c9caf41fcb15c084086ce08a4d7cf7771049e4e1b9666ac4549f51d73dffcba9`。
