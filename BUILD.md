<!-- SPDX-License-Identifier: GPL-2.0-or-later -->
# 从源码开始修改 Y700 三代 BOE 移植

[返回项目说明](README.md) · [版本和来源](NOTICE.md)

## 0038E 入口

要对照实机 USB 和外屏结果，先运行这一节。第 1–6 节另列早期补丁的独立用法、显示助手编译和上游工具链。两条流程使用不同的输出目录。还原和测试都无需连接设备，也不会生成可刷镜像。

### 最短复现路径

在 Linux 或 WSL2 的 Linux 文件系统中运行。需要 Git、Bash、Python 3.11+、awk、C++17 编译器及常用 GNU 工具。完整模拟还需要 Clang、LLVM 和 sanitizer 运行库。请保留 LF 行尾，确保临时目录允许执行程序。初次下载使用 GitHub 上的[固定提交](NOTICE.md)。

```bash
git -c core.autocrlf=false clone https://github.com/8gkgcom/y700-gen3-macos-boe.git
cd y700-gen3-macos-boe
umask 077
sha256sum -c SHA256SUMS
E="$(dirname "$(pwd -P)")/boe-work-0038e"
python3 -IB prepare38.py "$E"
python3 -IB check38.py "$E"
```

已有离线 Git 镜像时，在 `prepare38.py` 命令后加 `--mirror /path/to/mirrors`。镜像目录内需有名为 `unixnu-y700-gen3` 和 `GopFramebuffer` 的两个仓库，均含固定提交。每次还原需指定仓库外的新目录。不要对旧工作树重复应用补丁。

快速测试会核对 75 个文件，运行真实解析器并重放一组精简的数字状态。预期看到 `PASS DP replay: HPD, Supply / UsbPath / Changed, zero frames`。这表示成功识别了已知故障。另有控制中心、定位有效性、更新保护、桌面启动条件、USB 统计和新旧记录的隔离测试。修改驱动前请保留一份原始还原目录，以便核对差异。

### 还原出来的源码

| 相对 `$E` 的位置 | 对应内容 |
| --- | --- |
| `device/` | 含基础补丁和 [09](09-boe-device.patch)、[10](10-boe-0038e.patch)、[11](11-boe-apps.patch)、[12](12-boe-cdsp.patch) 的设备树。分版补丁在 `patches/`，不必直接编辑嵌套差异文件。 |
| `driver-0038e/package/` | 实机版本的 USB 与电源驱动源码。重点检查 `power/Tb321fuBattery.cpp`、`usb/Tb321fuUsb3.cpp` 和 `usb/Tb321fuUsbWake.cpp`。 |
| `driver-0038e/v32/` | 从 0032 至 0038E 依次叠加的公共代码。共享资源判断见 `Combo.inc` 中的 `parkHub`。目录名沿用最初的 v32。 |
| `device/patches/boe-0038e/` | 挂起后接管、故障重放、对照实验和 `observe/state.py`。USB 模式为可选整数，缺失时不推断挂起状态。 |
| `media-0038e/` | 单独合成的电源、背光、按键和音频 HAL 实验。请勿整目录覆盖已校验的驱动快照。 |
| `device/apps/` | 控制中心、定位、更新保护与旋转逻辑。会话启动脚本需要本地配置 `BOE_CONSOLE_USER` 并匹配控制台 UID 501，留空不启动。 |
| `device/package/npu/`、`device/apps/boe-npu/` | CDSP 传输、计算样例和 Core ML 模型实验。还原与测试不会给 CDSP 上电。 |
| `device/patches/boe-storage/` | 存储描述、挂载可见性与容量检查。没有重新分区步骤。 |

[prepare38.py](prepare38.py) 先调用基础脚本并启用 `--usb --media`，再按源码依赖次序合成各子目录。与前一版对照时，0038E 只重新编译了表中的 3 个 USB 和电源编译单元。相关背光、按键和休眠配套文件按固定基线还原。[driver38-files.json](driver38-files.json) 覆盖该次驱动构建的 75 个源码输入，不能用于验证整机镜像。

### 完整模拟与显示代码

在同一终端执行。下例采用 Clang 22。确保对应的 `clang`、`clang++` 和 LLVM 工具位于 PATH 中。完整模拟会多次编译 C/C++，运行耗时数分钟。

```bash
export CC=clang-22 CXX=clang++-22
python3 -IB check38.py "$E" --full
python3 -IB check.py "$E"
```

`--full` 在临时目录运行 0038E 板级模拟、旧版对照、延迟开启镜像及单次 HPD 换线测试。模拟流和模拟帧只用于回归。实机需要另外核对接收端、可见画面、键鼠输入与供电。运行 `check.py` 可覆盖旧版主机测试，选装 Node.js 可增加旋转用例。

如需还原显示侧，按照第 3 节用 `rc5` 模式构建并签名本地 `boe-present`，再使用新目录。

```bash
python3 -IB prepare38.py "${E}-display" --worker "$PRE/boe-present"
python3 -IB check38.py "${E}-display"
```

显示侧在 `display-0038e/drivers/GopFramebuffer/`，包含排空与交接补丁。签名绑定使用本地构建结果，因此不同签名会改变生成文件。无 `--worker` 时只保留相关源码和补丁。RC5 提供双缓冲实验代码，0038E 本轮实机采用单缓冲。早期 `framework.py` 不会自动把上述独立快照合进完整固件。

### 提交协作改动

请注明修改的子目录和补丁依赖，提供精简的主机用例和已验证的接线方式。新增 USB 或视频改动时，请分别保留电脑模式、无外接电源的扩展坞和直连供电显示器的对照结果。只提交对应源码差异，避免提交整个还原目录、固件、设备日志或含本地签名的生成文件。

---

## 01–08 基础组件与工具链

先完成第 1 节即可阅读和修改基础代码。第 2 节生成内核配置。后续章节需要自己准备对应设备的输入或开发工具。以下命令都从本仓库根目录执行，变量在同一个 Bash 会话里使用。

## 源码索引

下表中的目录相对于还原后的工作目录。编号对应本仓库的补丁。

| 想改什么 | 从哪里读 | 对应补丁 |
| --- | --- | --- |
| .184、内存窗口、BOE 检测、触点报告 | `device/scripts/boe184.py`、`device/package/input/Touch.cpp`、`Tb321fuTouchScreenHid.h` | [01](01-board-touch.patch) |
| 色彩转换、缩放、增量写屏、GPU 直写 | `GopFramebuffer/NativeGOPPresenter.cpp`、`device/patches/boe-graphics/present/output/` | [02](02-display.patch) |
| 扬声器、麦克风、侧键 | `device/hal/`、`device/package/audio/`、`device/package/power/Tb321fuButtons.cpp` | [03](03-audio-input.patch) |
| 横屏、软键盘、蓝牙触控板 | `device/boe/io/`、`device/boe/session/`、[会话函数](keyboard-session.sh) | [03](03-audio-input.patch) |
| 长边 USB 主机模式和 XNU 电源管理 | `device/package/usb/`、`device/tests/usb/BOE.md`、`device/patches/xnu-12377/` | [04，需显式启用](04-usb-experimental.patch) |
| Linux 内核交叉编译 | [framework.py](framework.py)、[typed_iig.py](typed_iig.py) | [05](05-linux-host.patch) |
| Wi-Fi、蓝牙和本机存储布局 | [radio.py](radio.py)、[storage.py](storage.py) | 由机主在本地生成 |
| 横屏缩放、超时恢复、双缓冲和运动测试 | `device/patches/boe-graphics/present/output/motion/rc5/`、`worker-rc5/` | [06](06-display-rc5.patch) |
| 新版音频、麦克风、按键和背光 | `device/package/audio/`、`device/package/power/`、`device/tests/boe-media/` | [07，需显式启用](07-audio-keys.patch) |
| 屏幕键盘入口、恢复横屏、离线容量估算 | `device/apps/boe-session/`、`device/scripts/boe-capacity.py` | [08](08-desktop-capacity.patch) |

## 1. 还原设备树并跑主机测试

首次下载需要访问 GitHub。可在本机完成源码还原和测试，无需连接平板。以下步骤不生成系统镜像。

```bash
git -c core.autocrlf=false clone https://github.com/8gkgcom/y700-gen3-macos-boe.git
cd y700-gen3-macos-boe
```

推荐 Linux 或 WSL2 下的 Linux 文件系统，支持区分大小写、符号链接、可执行文件和 Unix 权限。以带 Python 3.11+ 的 Debian/Ubuntu 为例，先装 Git、Bash、构建工具、LLVM、Clang 和 sanitizer 运行库。`fdtget` 由 device-tree-compiler 提供，libssl-dev 用于存储模拟，Node.js 用于旋转测试，PyYAML 用于交叉编译显示助手。

```bash
sudo apt-get install git build-essential python3 python3-yaml clang llvm libclang-rt-dev \
  libssl-dev device-tree-compiler nodejs
python3 --version
sha256sum -c SHA256SUMS
umask 077
BASE="$(pwd -P)"
OUT="$(dirname "$BASE")/boe-work"
python3 -IB prepare.py "$OUT"
python3 -IB check.py "$OUT"
python3 -IB test-storage.py
```

如果已有本次版本的基础树，只需设定 `BASE`、`OUT` 并运行测试。`prepare.py` 拒绝复用已有目录，失败后请先检查报错，再换一个新目录。不要用 `-O` 关闭断言。`SHA256SUMS` 检查下载内容的一致性，校验表本身与代码同仓。

- `device` 是固定的 PolCPP 设备树，含适配后的驱动、内核补丁、会话片段和测试。`GopFramebuffer` 是对应的独立显示源码。两个仓库都是 detached HEAD。`git -C "$OUT/device" status --short` 能同时看到已跟踪文件和新增文件。
- `prepare.py` 在应用每个补丁前后都检查上下文。设备树里的 `patches/submodules/GopFramebuffer.patch` 已经包含 0009 及之前的修改，不要重复应用。`profile.json` 记录选择。
- 修改代码后直接重跑 `check.py`。它测试触点转换、侧键状态机、HAL 音量和双工音频、键盘、旋转、桌面启动条件、帧缓冲边界与所选实验。`test-storage.py` 用纯合成输入测试分区和清单解析。
- 局域网已有可信 Git 镜像时，可给 `prepare.py`、`framework.py`、`storage.py` 传 `--mirror /path/to/mirrors`。目录下以项目名命名，例如 `unixnu-y700-gen3`、`GopFramebuffer`。Git 镜像必须有固定提交。UniXNU 的配置工具仍可能单独获取公共 feed。

## 2. 生成 UniXNU 内核工作树

```bash
python3 -IB framework.py "$OUT" --linux --metal
(
  cd "$OUT/UniXNU"
  ./unixnu defconfig tb321fu_macos_defconfig -D "$OUT/device" \
    --os macos-27.3-26C5035r --out "$OUT/UniXNU/out"
)
```

`framework.py` 固定 20 个组件，处理 ArmCpu、ArmDTPlatform、AppleKeyStoreState、Adreno740、内存和显示补丁。`--metal` 额外生成 `$OUT/NativeMetal` 并顺序应用设备树的 NativeMetal 补丁。`--linux` 针对 Linux 交叉工具链，整合 arm64e 编译选项、37 处生成的 IIG 回调和局部 patch 包装器。使用原生构建环境时省略 `--linux`，该路径需要另外验证。

`framework.py` 只执行一次。它将显示改动复制到 `UniXNU/drivers/GopFramebuffer`。之后内核编译读取这份副本，`check.py` 会先逐文件对照外层 `GopFramebuffer`。若发现内容不同或单侧缺少文件，检查会列出路径并停止。先用 `diff -ru --exclude=.git "$OUT/GopFramebuffer" "$OUT/UniXNU/drivers/GopFramebuffer"` 核对，再手动合并需要的修改。不要在这些目录运行 `git submodule update --force` 或整套重置脚本。

预期配置产物为 `UniXNU/out/tb321fu/macos-27.3-26C5035r/tb321fu_macos/.config`。此时仍没有可启动镜像。

## 3. 选择显示路径

每种方案用独立的 OUT。源码和测试可从 `device/patches/boe-graphics/` 的各级 README 继续读。

| `--display` | 应用至 | 作用 | 本地输入 |
| --- | --- | --- | --- |
| `cpu`（默认） | 0013 | BOE 画面接管，分带转换和写屏 | 无 |
| `tiles` | 0014 | 增加分块比较与统计 | 无 |
| `direct` | 0017 | Metal 转换，支持 1280×2048 到 1600×2560 的 5∶4 缩放、64 字节差量写入和受检查的直接输出 | `output/daily/boe-present.mm` 编译产物 |
| `motion` | 0019 | 包含 0018 整数转换、导入缓存与调度试验，增加静止帧比较和缓冲区回收 | `output/motion/boe-present.mm` 编译产物 |
| `rc5` | 0025 RC5 | 包含 0020 横屏缩放、0023/0024 超时处理、顺序提交、RC4 调度与 RC5 双缓冲实验 | `worker-rc5/boe-present.mm` 编译产物 |

```bash
python3 -IB prepare.py ../boe-tiles --display tiles
python3 -IB check.py ../boe-tiles
```

高级方案先用第 1 节的基础树编译自己的 `boe-present`。下例依赖提供 arm64e 头文件与 TAPI 导出列表的 macOS SDK、Zig 的 Darwin `libSystem.tbd`、Clang++、llvm-nm、PyYAML 和兼容的 Mach-O ld64。原交叉构建使用 11.3 SDK 头文件及 Zig 0.15.2 导出表，目标为 arm64e macOS 27.0。将 `SDK`、`ZIG_DIR`、`LD64` 设置为自己环境里的绝对路径。临时链接库只提供符号名，构建结束即清理。

```bash
MODE=rc5
PRE="$(dirname "$BASE")/present-$MODE"
NEXT="$(dirname "$BASE")/boe-$MODE"
python3 -IB build-present.py "$OUT" "$MODE" "$PRE" \
  --sdk "$SDK" --system-tbd "$ZIG_DIR/lib/libc/darwin/libSystem.tbd" --ld64 "$LD64"
python3 -IB worker.py "$MODE" "$PRE/boe-present"
python3 -IB prepare.py "$NEXT" --display "$MODE" --worker "$PRE/boe-present"
python3 -IB check.py "$NEXT"
python3 -IB framework.py "$NEXT" --linux --metal
```

若改用 `MODE=motion` 或 `MODE=direct`，用全新目录重新执行这一组命令。`worker.py` 检查架构、目标版本、动态依赖、代码页散列以及实验类型。验证只能说明结构与本地内容一致，不能判断程序的来源。0015 模板在本地填入最终程序的 CDHash。每次修改或重新签名都要重新生成配套驱动，勿提交 `worker.local.json`、已绑定的补丁或二进制文件。

启动集成应使用同一个 `/private/var/ngpu/bin/boe-present`。`boe/session/wait-daily.sh` 和 `wait-timed.sh` 是两种互斥的桌面就绪判断，分别检查 `kern.tb321fu_stay` 等于 2400 或 300，并确认控制台、Finder、Dock 及设置助理状态。它们依赖对应的启动服务和已有计时任务，单独运行不会创建定时器，也不能保证返回 Fastboot。除 RC5 的可选翻页实验外，各方案都向单个固件扫描缓冲区写入。

0019 沿用 0018 的用户态程序。验证直写时，完整比较已确认全帧未变且传输计数一致，就跳过第二次扫描。主机对照测试中，连续 58 帧静止画面的额外比较从 58 次降到 0 次，第 61 帧仍执行全量刷新并修复了模拟的尾像素错误。直写验证成功后，驱动在锁外释放 16,384,000 字节对照缓冲区。切换物理目标需重新验证。`direct` 维持 0017 作为对照。这些比较次数来自模拟，不能用于估计实机帧率。

### RC5 双缓冲与画面测试

第 1 节会在 `$OUT/worker-rc5` 准备独立的用户态源码，保留原始 `motion` 方案供对照。选用 `--display rc5` 后，`prepare.py` 会配对本地编译的辅助程序，逐个检查并应用驱动补丁。`framework.py` 会将新增的 `BoeFlip.h`、`BoeScan.inc` 一起传入内核树。更换用户态程序后需重新绑定，不要沿用其他构建的签名。

只运行主机测试时无需配置启动参数。选择 `rc5` 也不会自动开启硬件翻页。该实验要求单块匹配的 BOE 主屏、已核实的双页保留区、成对的驱动和辅助程序，以及匹配的启动服务。驱动会检查 `boe-flip=2`、`vsync=120`、`fb-half=2` 和 `fb-half-rate=60` 等条件。参数只是请求。禁止将其直接套用到未经核实的面板或内存布局。

- 两个显示接口都完成上一帧、刷新状态清除且地址回读匹配，才允许复用页面。启用前检查失败会沿用单缓冲路径。提交后失去确认时会停止写屏，画面可能冻结。
- `check.py` 在默认配置也会测试翻页状态机和用户态路由。RC5 配置额外测试真实提交逻辑与模拟寄存器的交互，以及缩放时的触点映射。离线覆盖 20 万次交替翻页、60 万次有序寄存器写入、4096 帧混合缩放和 600 组显示模式。模型假设两侧同步锁存，硬件仍需观测。
- 还原后在 `device/patches/boe-graphics/present/output/motion/rc5/bench` 查看 `boe-bench.m` 与 `Motion.h`。浮窗分别模拟移动、滚动和组合动作，每段 15 秒。主机测试只运行合成数据，不会打开浮窗。若有本地单次测试记录，可用 `python3 -IB analyse.py /path/to/local-console.txt` 处理。`BO7 14` 表示驱动是否接受翻页，`15` 记录提交与确认，`16` 记录恢复。日志无法证明肉眼可见的撕裂已经消失。
- 仓库没有自动回到引导器的成套服务。不要把可执行文件、签名信息、控制台原文、截图、分区数据或设备标识放进提交和问题报告。

## 4. 分开验证 USB、输入与音频

**USB 实验会改变系统级 XNU 电源管理队列。** 先保留不带实验的对照树，再创建单独工作目录。两个接口的角色、睡眠、唤醒、温度、显示都需要回归。键鼠亮灯只能说明有供电。

```bash
python3 -IB prepare.py ../boe-usb --usb
python3 -IB check.py ../boe-usb
```

0022/0023 已验证长边口无外接电源的 USB 2 扩展坞键鼠。接有电源的坞可能让平板进入取电角色，不能据此认定 USB 主机已启动。补丁覆盖上电分支中的参考时钟、PHY 复位、挂起的控制器复位和设备唤醒。`boe-phy.py`、`boe-hub.py` 验证正常路径及超时退出，`--xnu` 额外覆盖物理 USB 通知与完成队列。

控制器进入电源管理层级前，驱动保留三次唤醒机会。初始请求报告尚未就绪的当次轮询也不消耗机会。下游端口已接受电源请求但状态仍在切换时，等待 8 个半秒轮询再重试。新端口、提交失败或已唤醒后再次休眠会重新判断。在主机模拟中，同一慢速端口前 8 次轮询收到的请求从 8 组降至 1 组。

要复现组合候选版，在第 3 节的 `prepare.py` 命令上追加 `--usb`，使用新目录。驱动实验参数 `boe-usb2=1` 供长边口 USB 2 测试使用，需与相应内核匹配。可向 `check.py` 传 `--xnu /path/to/patched-xnu`，指向已应用 `tb321fu-boe-usb-workloop.patch` 和 `tb321fu-boe-usb-completions.patch` 的 XNU 12377 源码，执行额外队列测试。请阅读 `device/tests/usb/BOE.md` 了解二进制对比需要的基准。

可选的 `--media` 在 `03` 上追加 `07`。可以单独使用，或与 `--usb`、`--display rc5` 组合。下面的命令沿用第 3 节生成的 RC5 可执行文件。没有 SDK 或已打补丁的 XNU 时，可先去掉相应的 `check.py` 参数，检查输出中的 `SKIP`。

```bash
FULL="$(dirname "$BASE")/boe-rc5-full"
python3 -IB prepare.py "$FULL" --display rc5 --worker "$PRE/boe-present" --usb --media
python3 -IB check.py "$FULL" --sdk "$SDK" --xnu "$XNU"
```

- **音频**。内核端见 `device/package/audio`，用户态插件见 `device/hal`。在配有相应 SDK、xcrun 和 codesign 的 Mac，可将 `python3 -IB "$OUT/device/scripts/build-tb321fu-audio-hal.py" "$OUT/new-hal" arm64e-apple-macos27.0` 作为入口。选择新的输出目录，该工具会替换同名插件。产物包含本地签名信息。先验证系统识别输出设备，再分别测低音量播放、静音、音量键、授权录音和结束录音，避免把插件加载当作实际发声。
- **横屏与输入**。`device/boe/io` 放置辅助功能键盘、旋转和蓝牙触控板源码。`keyboard-session.sh` 提供 `boe_user` 和 `boe_keyboard`，`device/boe/session/desktop.sh` 提供 `boe_screen`。需要机主在个人镜像内配置相应程序和用户会话，示例按控制台 UID 501 检查。只在用户登录后调用，确认身份再适配其他 UID。`device/apps/boe-session/keyboard-launcher.sh` 是登录用户的可选桌面入口，依赖本地的 `boe-keyboard`。同目录下 `rotate.js` 会同时读回系统方向和实际扫描方向，支持 `read`、`restore` 和 `toggle`。测试使用模拟面板。触控板助手需用户自行授权，兼容性仍待实测。
- **诊断**。`boe/session/timed.sh` 是诊断片段，依赖外部会话函数和音频校验工具。它不会自动安装服务。`python3 -IB counters.py /path/to/local-console.txt` 只从一个已有普通文件提取匹配的 USB 和 GPU 数字字段。空值说明缺少证据，主机枚举也不等于按键已传入桌面。

`check.py` 会自动运行 `test-counters.py`，也可以单独运行 `python3 -IB test-counters.py`。查看摘要时注意以下口径。

| 字段 | 含义 |
| --- | --- |
| `usb.last_deferred_pm` | 最近一次初始电源请求的序号与实际调用返回值。没有调用的项目为空。 |
| `gpu.worker_samples` | 分辨率对应的稀疏采样条数、采样累计耗时和最大值。样本只覆盖部分任务，不能推算交互帧率。 |
| `gpu.last_coherent.staging` | 同一组完整计数中的暂存写入量，以及相对这些暂存帧每次全写节省的字节。直写帧不计入节省量。 |
| `gpu.mapping`、`gpu.exit_code` | 映射和导入结果，以及程序退出码。映射成功后仍须检查直写和回读。 |
| `gpu.launcher_return` | 启动脚本报告的返回值。程序未输出 `exit` 时，`return` 也会结束就绪后的计数区间。脚本跳过启动时也会输出 `return 80`，因此该值不单独计入故障数。 |

## 5. 机主自行准备的输入

### 面板与无线

请用自己平板的原始运行时 FDT 核对 BOE 面板和内存，不能用通用 DTB 代替。参考固定版本的 [原厂文件说明](https://github.com/PolCPP/unixnu-y700-gen3/blob/265d634c6de8aa8bb0a8d532add8c2372806d8cd/docs/EXTRACT-STOCK.md)与 `device/proprietary-files.txt`。上游示例有其他面板和布局，必须以本机为准。

```text
device/.cache/firmware/
├── dtb/006.dtb
├── xbl_config_a
├── live.dtb
├── novatek/novatek_ts_boe_fw.bin
└── firmware/
    ├── gmu_gen70900.bin
    ├── gen70900_sqe.fw
    └── gen70900_zap.mbn
```

```bash
python3 -IB "$OUT/device/scripts/boe184.py"
python3 -IB radio.py "$OUT" --wifi "$KIWI" --bt "$BT"
```

面板脚本检查 .184 的 XBL、启动 DTB、Novatek 固件、实际面板与 12 GB 内存映射，使用 8 GiB 窗口。它不会检查上面所有 GPU 文件。`ready_to_flash=false` 是预期结果。

`KIWI` 指向含 `bdwlan_prc_kirby.elf`、`regdb.bin`、`amss20.bin`、`phy_ucode20.elf` 的本地目录。`BT` 指向含 `hmtbtfw20.tlv`、`hmtnv20_Kirby_prc.bin` 的目录。`radio.py` 校验六个型号文件，构造板级归档并执行驱动侧清单检查。附加 `--stage` 才会保存到 `$OUT/private-radio`。无线固件、校准、网络配置和配对数据一律留在机主本地。

### 本机存储

`device/scripts/boe-capacity.py` 是全新安装前的只读容量估算工具。`--gpt` 读取已在本地验证的 JSON 摘要，所需字段见 `device/tests/storage/test-capacity.py`。`--root` 和 `--seed` 分别指向自己的 SHNGROOT 和 DBRDISK1 文件。该工具不读取实时分区表，也不扩展现有文件系统。规划结果和旧数据布局不兼容。200 GiB 仅在一台设备的特定全新安装布局上验证了首启和后续重启，不能直接用作其他设备的参数。

下方 `storage.py` 使用不同的二进制输入。

默认不绑定存储。**仅对已明确将整个 userdata 专用于 macOS 的 256 GB 单系统布局**提供离线生成器。它不支持仍要保留 Android、Kubuntu、Windows、双系统或独立 `unixnu` / `unixnu_ext` 分区的平板。识别到分区名不代表分区可以覆盖。

`GPT4` 是机主自己离线备份的四个 4096 字节块拼接成的 16384 字节普通文件。顺序为主 GPT 头、主条目块、备份条目块、备份 GPT 头。不包含保护 MBR 和间隙。`ROOT_IMAGE` 是自己构建的 SHNGROOT v2 普通文件，含六项清单。严禁使用他人的分区参数。

```bash
python3 -IB storage.py "$OUT" --gpt "$GPT4" --root "$ROOT_IMAGE"
```

程序验证双份表头、CRC、条目副本、无重叠、容量范围、末尾第 16 项 userdata、根清单和边界，随后编译 C++ 检查器进行正向及七组反向测试。它只读系统镜像的清单和文件长度，未核对完整载荷或实时磁盘。它不访问块设备，不改分区，也不会自动修改设备树。

输出位于 `$OUT/private-storage`。仅在本机隔离的副本中逐一审核并按相对路径合入其中的 UFS、RamBlock 和存储构建脚本，保留全部校验。不要复制其中的 `.gitignore` 到设备树根目录。上游 `lab/` 下的地址、账号、分区和介质操作不可复用。遇到布局或清单不匹配请停止。

## 6. 继续构建内核和固件

以下是开发入口，需要额外完成工具链和私有输入准备。本次 RC5 已离线验证辅助程序交叉编译、设备树与 UniXNU 内核工作树还原、驱动源文件一致性及主机测试。完整系统卷和启动镜像流水线仍需机主在本地集成。

1. 按 `device/upstream.toml` 获取 UEFI、内核参考源和相关工具。使用单独、干净的 UniXNU 固件树和对应的 uefi-sheng 子模块，按 `device/local.toml.example` 配置 Mu_Basecore。固件入口为 `device/scripts/build-tb321fu-firmware.py --help`，预检需正确部署 `firmware/overlay` 并设置 `UNIXNU_UEFI`。不要将打过内核补丁的工作树当作干净固件树。
2. 阅读 `UniXNU/scripts/linux/setup-toolchain.py`，在独立构建环境准备交叉工具。该上游工具可能安装系统级开发组件，以上还原步骤没有调用它。工具链必须支持脚本中的 arm64e 和指针认证选项。根据当前配置准备对应的 XNU 参考文件、个人系统源、kernelcache 和设备固件。
3. 已完成前述准备，且 `OUT` 指向待构建方案时，再使用下列分步入口。`KERNELCACHE` 必须来自同一系统构建号。核对上游构建记录和本机存储条件后再继续。

```bash
(
  cd "$OUT/UniXNU"
  export UNIXNU_DEVICE="$OUT/device" UNIXNU_OUT="$OUT/UniXNU/out"
  export PATH="$PWD/boe-bin:$PATH"
  ./unixnu build kernel --skip-prelink -j 6 -D "$UNIXNU_DEVICE" \
    --os macos-27.3-26C5035r --out "$UNIXNU_OUT" &&
  ./unixnu build prelink -D "$UNIXNU_DEVICE" --os macos-27.3-26C5035r \
    --out "$UNIXNU_OUT" --kernelcache "$KERNELCACHE"
)
```

最后的系统卷、用户会话、设备身份、签名和启动包必须在本地独立集成。首次测试前要备份数据并验证能返回引导器。临时启动的系统也可能写入磁盘。本项目未提供自动刷入、分区变更、解锁、自动登录或远程控制功能。
