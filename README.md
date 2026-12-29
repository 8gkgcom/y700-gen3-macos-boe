<!-- SPDX-License-Identifier: GPL-2.0-or-later -->
# 联想 Y700 三代 BOE 屏的 macOS 27.3 移植

**TB321FU · 国行 PRC .184 · 12 GB + 256 GB · BOE / NT36523 · SM8650 / Adreno 750**

这个仓库把一台 Y700 三代的适配整理成可编辑的源码。基于 [PolCPP 的设备树](https://github.com/PolCPP/unixnu-y700-gen3/tree/265d634c6de8aa8bb0a8d532add8c2372806d8cd)和 [UniXNU](https://github.com/UniXNU/UniXNU/tree/0c1bac3d51a3009dca1708b15a5198f4b43d057a)，目标系统为 **macOS 27.3（26C5035r）**。如果你想改触控、显示、USB 或声音，从下面三条校验和还原命令开始。无需连接平板。

> **先核对屏幕和固件。** 同型号有不同面板。本项目未验证 CSOT 屏、其他内存或容量、其他地区固件或双系统布局。下载内容只有源码、补丁和文档。没有可直接刷入的镜像、Apple 系统文件、厂商固件、预置账户或刷机脚本。

## 还原源码和运行测试

在 Linux 或 WSL2 的 Linux 文件系统里，使用 Python 3.11+、Git、Clang/Clang++（C++20 与 ASan、UBSan）、Bash 和常规构建工具。Node.js 用于额外的旋转测试。首次还原需要访问 GitHub。请保留 LF 换行。

```bash
git -c core.autocrlf=false clone https://github.com/8gkgcom/y700-gen3-macos-boe.git
cd y700-gen3-macos-boe
sha256sum -c SHA256SUMS
python3 -IB prepare.py ../boe-work
python3 -IB check.py ../boe-work
```

看到 `PASS selected host tests` 即表示选定的主机测试通过。留意 `SKIP`。`../boe-work` 必须是新目录。默认使用 CPU 显示路径，方便把触控或帧缓冲问题和 GPU 调度问题分开。还原不会生成镜像，也不会运行上游的设备操作脚本。

**想直接改代码？** 打开 `../boe-work`。每个目录都是固定上游版本加未提交的本地改动。以下路径相对于这个工作目录。

| 想改什么 | 从哪里读 | 对应补丁 |
| --- | --- | --- |
| .184、内存窗口、BOE 检测、触点报告 | `device/scripts/boe184.py`、`device/package/input/Touch.cpp`、`Tb321fuTouchScreenHid.h` | [01](01-board-touch.patch) |
| 色彩转换、缩放、增量写屏、GPU 直写 | `GopFramebuffer/NativeGOPPresenter.cpp`、`device/patches/boe-graphics/present/output/` | [02](02-display.patch) |
| 扬声器、麦克风、侧键 | `device/hal/`、`device/package/audio/`、`device/package/power/Tb321fuButtons.cpp` | [03](03-audio-input.patch) |
| 横屏、软键盘、蓝牙触控板 | `device/boe/io/`、`device/boe/session/`、[会话函数](keyboard-session.sh) | [03](03-audio-input.patch) |
| 长边 USB 主机模式和 XNU 电源管理 | `device/package/usb/`、`device/tests/usb/BOE.md`、`device/patches/xnu-12377/` | [04，需显式启用](04-usb-experimental.patch) |
| Linux 内核交叉编译 | [framework.py](framework.py)、[typed_iig.py](typed_iig.py) | [05](05-linux-host.patch) |
| Wi-Fi、蓝牙和本机存储布局 | [radio.py](radio.py)、[storage.py](storage.py) | 由机主在本地生成 |

## 哪些功能有实机依据

下表记录同一台 BOE 平板在**不同轮次**的结果，不能用来推断全部功能已在最新组合上同时工作。

| 功能 | 已知结果 |
| --- | --- |
| 桌面、屏幕、触控 | 早期实机进入过桌面，90° 横屏下点按位置正确。控制器报告 10 个触点，未完成十指及全套触摸手势测试。 |
| 屏幕键盘、无线网络 | 实机见到浮动键盘自动显示，可输入。Wi-Fi 成功连接并重连。蓝牙键盘可打字，触控板未验证。 |
| GPU 输出 | 0017 限时测试记录到 345 帧直接写屏。该数值是累计帧数。没有测得交互帧率，也没有证据证明应用启动卡顿已解决。0018 自适应版本待实机验证。 |
| USB 扩展坞 | 旧版在长边接口上无法使用键鼠。工作循环和完成队列修订已在本地构建并做过模拟测试，仍待实机复测。默认关闭此实验。 |
| 声音、麦克风、侧键 | 旧版没有可靠的内置扬声器输出，音量调节和电源键异常。新版有主机测试，播放、采音和唤醒仍需实测。 |
| 初始化和自动登录 | 不提供预置用户或密码。早期进入桌面不代表重装后会跳过初始化。 |

## 下一步

- [构建指南](BUILD.md)涵盖四种显示方案、USB 开关、驱动编译入口、私有输入和故障定位。
- [来源及许可](NOTICE.md)列出固定版本和第三方组件。部分文件适用不同许可，请保留原文件头。
- 提交问题时，请注明机型、容量、面板、系统构建号、显示方案、USB 开关、预期行为和实际现象。可用 [counters.py](counters.py) 提取数字摘要，人工检查后再分享。不要粘贴整份日志、分区表、序列号、芯片标识、网络信息或任何镜像。

**English** · Experimental source overlay for Lenovo Legion Tab Y700 Gen 3, 12/256 GB, PRC .184, BOE panel only. Run the commands above to reconstruct editable sources and run host tests without a tablet. See [BUILD.md](BUILD.md) for local requirements. No OS images, firmware or per-device data are distributed.
