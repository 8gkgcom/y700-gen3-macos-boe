<!-- SPDX-License-Identifier: GPL-2.0-or-later -->
# 从源码开始修改 Y700 三代 BOE 移植

[返回项目说明](README.md) · [版本和来源](NOTICE.md)

先完成第 1 节即可阅读和修改代码。第 2 节生成内核配置。后续章节需要自己准备对应设备的输入或开发工具。以下命令都从本仓库根目录执行，变量在同一个 Bash 会话里使用。

## 1. 还原设备树并跑主机测试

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

如果已按 README 还原过，只需设定 `BASE`、`OUT` 并运行测试。`prepare.py` 拒绝复用已有目录，失败后请先检查报错，再换一个新目录。不要用 `-O` 关闭断言。`SHA256SUMS` 检查下载内容的一致性，校验表本身与代码同仓。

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

`framework.py` 只执行一次。它将准备好的显示改动复制到 `UniXNU/drivers/GopFramebuffer` 并比较差异。之后内核编译读取这份副本，`check.py` 读取外层 `GopFramebuffer`。继续修改时要保持两份一致。新建显示源码文件时还要调整复制清单和组件编译清单。不要在这些目录运行 `git submodule update --force` 或上游的整套重置脚本。

预期配置产物为 `UniXNU/out/tb321fu/macos-27.3-26C5035r/tb321fu_macos/.config`。此时仍没有可启动镜像。

## 3. 选择显示路径

每种方案用独立的 OUT。源码和测试可从 `device/patches/boe-graphics/` 的各级 README 继续读。

| `--display` | 应用至 | 作用 | 本地输入 |
| --- | --- | --- | --- |
| `cpu`（默认） | 0013 | BOE 画面接管，分带转换和写屏 | 无 |
| `tiles` | 0014 | 增加分块比较与统计 | 无 |
| `direct` | 0017 | Metal 转换，支持 1280×2048 到 1600×2560 的 5∶4 缩放、64 字节差量写入和受检查的直接输出 | `output/daily/boe-present.mm` 编译产物 |
| `motion` | 0018 | 增加整数转换、导入缓存与调度试验 | `output/motion/boe-present.mm` 编译产物 |

```bash
python3 -IB prepare.py ../boe-tiles --display tiles
python3 -IB check.py ../boe-tiles
```

高级方案先用第 1 节的基础树编译自己的 `boe-present`。下例依赖提供 arm64e 头文件与 TAPI 导出列表的 macOS SDK、Zig 的 Darwin `libSystem.tbd`、Clang++、llvm-nm、PyYAML 和兼容的 Mach-O ld64。原交叉构建使用 11.3 SDK 头文件及 Zig 0.15.2 导出表，目标为 arm64e macOS 27.0。将 `SDK`、`ZIG_DIR`、`LD64` 设置为自己环境里的绝对路径。临时链接库只提供符号名，构建结束即清理。

```bash
MODE=motion
PRE="$(dirname "$BASE")/present-$MODE"
NEXT="$(dirname "$BASE")/boe-$MODE"
python3 -IB build-present.py "$OUT" "$MODE" "$PRE" \
  --sdk "$SDK" --system-tbd "$ZIG_DIR/lib/libc/darwin/libSystem.tbd" --ld64 "$LD64"
python3 -IB worker.py "$MODE" "$PRE/boe-present"
python3 -IB prepare.py "$NEXT" --display "$MODE" --worker "$PRE/boe-present"
python3 -IB check.py "$NEXT"
python3 -IB framework.py "$NEXT" --linux --metal
```

若改用 `MODE=direct`，用全新目录重新执行这一组命令。`worker.py` 检查架构、目标版本、动态依赖、代码页散列以及实验类型。验证只能说明结构与本地内容一致，不能判断程序的来源。0015 模板在本地填入最终程序的 CDHash。每次修改或重新签名都要重新生成配套驱动，勿提交 `worker.local.json`、已绑定的补丁或二进制文件。

启动集成应使用同一个 `/private/var/ngpu/bin/boe-present`。`boe/session/wait-daily.sh` 和 `wait-timed.sh` 是两种互斥的桌面就绪判断，分别检查 `kern.tb321fu_stay` 等于 2400 或 300，并确认控制台、Finder、Dock 及设置助理状态。它们依赖对应的启动服务和已有计时任务，单独运行不会创建定时器，也不能保证返回 Fastboot。屏幕仍是单一固件扫描缓冲区，未提供翻页或垂直同步。

## 4. 分开验证 USB、输入与音频

**USB 实验会改变系统级 XNU 电源管理队列。** 先保留不带实验的对照树，再创建单独工作目录。两个接口的角色、睡眠、唤醒、温度、显示都需要回归。键鼠亮灯只能说明有供电。

```bash
python3 -IB prepare.py ../boe-usb --usb
python3 -IB check.py ../boe-usb
```

要复现组合候选版，在第 3 节的 `prepare.py` 命令上追加 `--usb`，使用新目录。驱动实验参数 `boe-usb2=1` 供长边口 USB 2 测试使用，需与相应内核匹配。可向 `check.py` 传 `--xnu /path/to/patched-xnu`，指向已应用 `tb321fu-boe-usb-workloop.patch` 和 `tb321fu-boe-usb-completions.patch` 的 XNU 12377 源码，执行额外队列测试。请阅读 `device/tests/usb/BOE.md` 了解二进制对比需要的基准。

- **音频**。内核端见 `device/package/audio`，用户态插件见 `device/hal`。在配有相应 SDK、xcrun 和 codesign 的 Mac，可将 `python3 -IB "$OUT/device/scripts/build-tb321fu-audio-hal.py" "$OUT/new-hal" arm64e-apple-macos27.0` 作为入口。选择新的输出目录，该工具会替换同名插件。产物包含本地签名信息。先验证系统识别输出设备，再分别测低音量播放、静音、音量键、授权录音和结束录音，避免把插件加载当作实际发声。
- **横屏与输入**。`device/boe/io` 放置辅助功能键盘、旋转和蓝牙触控板源码。`keyboard-session.sh` 提供 `boe_user` 和 `boe_keyboard`，`device/boe/session/desktop.sh` 提供 `boe_screen`。需要机主在个人镜像内配置相应程序和用户会话，示例按控制台 UID 501 检查。只在用户登录后调用，确认身份再适配其他 UID。触控板助手需用户自愿授权，未实测该键盘的触控板协议。
- **诊断**。`boe/session/timed.sh` 是诊断片段，依赖外部会话函数和音频校验工具。它不会自动安装服务。`python3 -IB counters.py /path/to/local-console.txt` 只从一个已有普通文件提取匹配的 USB 和 GPU 数字字段。空值说明缺少证据，主机枚举也不等于按键已传入桌面。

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

默认不绑定存储。**仅对已明确将整个 userdata 专用于 macOS 的 256 GB 单系统布局**提供离线生成器。它不支持仍要保留 Android、Kubuntu、Windows、双系统或独立 `unixnu` / `unixnu_ext` 分区的平板。识别到分区名不代表分区可以覆盖。

`GPT4` 是机主自己离线备份的四个 4096 字节块拼接成的 16384 字节普通文件。顺序为主 GPT 头、主条目块、备份条目块、备份 GPT 头。不包含保护 MBR 和间隙。`ROOT_IMAGE` 是自己构建的 SHNGROOT v2 普通文件，含六项清单。严禁使用他人的分区参数。

```bash
python3 -IB storage.py "$OUT" --gpt "$GPT4" --root "$ROOT_IMAGE"
```

程序验证双份表头、CRC、条目副本、无重叠、容量范围、末尾第 16 项 userdata、根清单和边界，随后编译 C++ 检查器进行正向及七组反向测试。它只读系统镜像的清单和文件长度，未核对完整载荷或实时磁盘。它不访问块设备，不改分区，也不会自动修改设备树。

输出位于 `$OUT/private-storage`。仅在本机隔离的副本中逐一审核并按相对路径合入其中的 UFS、RamBlock 和存储构建脚本，保留全部校验。不要复制其中的 `.gitignore` 到设备树根目录。上游 `lab/` 下的地址、账号、分区和介质操作不可复用。遇到布局或清单不匹配请停止。

## 6. 继续构建内核和固件

以下是开发入口，需要额外完成工具链和私有输入准备。本次公开树验证到 `defconfig` 和主机测试。原实验环境曾构建候选内核，公开版简化后的 `build-present.py` 及完整镜像流水线尚未在新环境从头跑通。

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
