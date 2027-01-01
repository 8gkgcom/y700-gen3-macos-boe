# 来源、修改与许可

本仓库发布的是 截至 0038E 的 BOE 适配差异和开发工具。保留上游版权信息和各文件的 SPDX 标记。设备树的一般适用条款见 [GPL-2.0-or-later](LICENSE)。具体组件遵循各自的原许可，补丁文件同时涉及多个组件时请分别查看目标文件和新增文件头。

## 固定源码版本

| 组件 | 固定版本与用途 |
| --- | --- |
| [PolCPP/unixnu-y700-gen3](https://github.com/PolCPP/unixnu-y700-gen3/tree/265d634c6de8aa8bb0a8d532add8c2372806d8cd) | `265d634c6de8aa8bb0a8d532add8c2372806d8cd`。设备树补丁的基线，延续 [wzfh001 的项目](https://github.com/wzfh001/unixnu-y700-gen3)。参见[来源清单](https://github.com/PolCPP/unixnu-y700-gen3/blob/265d634c6de8aa8bb0a8d532add8c2372806d8cd/docs/SOURCES.md)。 |
| [UniXNU/UniXNU](https://github.com/UniXNU/UniXNU/tree/0c1bac3d51a3009dca1708b15a5198f4b43d057a) | `0c1bac3d51a3009dca1708b15a5198f4b43d057a`。核心、组件清单、构建脚本和 05 的基线。 |
| [UniXNU/GopFramebuffer](https://github.com/UniXNU/GopFramebuffer/tree/b0d812d578efa2acb005b66f73168891719af09a) | `b0d812d578efa2acb005b66f73168891719af09a`。显示补丁按序依赖上游设备树的合并补丁。 |
| [UniXNU/AppleKeyStoreState](https://github.com/UniXNU/AppleKeyStoreState/tree/2051df32d057e101848fee7ed94020df1ddce129) | `2051df32d057e101848fee7ed94020df1ddce129`。设备树配套的组件版本。 |
| [UniXNU/ShengUfs](https://github.com/UniXNU/ShengUfs/tree/99d8bcd3e43dd24fc3c8437c67b5d4cc71ab94d0) | `99d8bcd3e43dd24fc3c8437c67b5d4cc71ab94d0`。供本机布局生成和测试使用。 |
| [UniXNU/NativeMetal](https://github.com/UniXNU/NativeMetal/tree/72721e42c3b943c3dc0a0b46ad97ef3c4d8eae8a) | `72721e42c3b943c3dc0a0b46ad97ef3c4d8eae8a`。可选的用户态组件。 |
| [UniXNU/uefi-sheng](https://github.com/UniXNU/uefi-sheng/tree/66421cb7bb5694843aec8de1ca3d1de4c20cca38) | `66421cb7bb5694843aec8de1ca3d1de4c20cca38`。独立的固件开发树。相关 Linux DTS 和 Rust 版本见 [upstream.toml](https://github.com/PolCPP/unixnu-y700-gen3/blob/265d634c6de8aa8bb0a8d532add8c2372806d8cd/upstream.toml)。 |

## 修改范围与版权

- [09](09-boe-device.patch) 和 [10](10-boe-0038e.patch) 发布三代 USB、DP、供电与外设改动、模拟测试及离线故障判读。驱动文件和内层补丁的许可见对应 SPDX 标记和相邻的 `.patch.license`。0035 参考 [四代 Elden 的端口与显示实现](https://github.com/chenyuhao0628/legion-y700-gen4-macos/tree/fb72446d534653f43018ac1134ca3efd29b043ac)，保留了 chenyuhao0628、yzddMr6 及贡献者的声明，见还原后的 `device/patches/boe-0035/ELDEN-LICENSE`。三代所用端口、时钟和资源条件需独立验证。
- [11](11-boe-apps.patch) 包含控制中心、定位、会话策略和更新保护。应用参考见 [EldenStatus](https://github.com/chenyuhao0628/legion-y700-gen4-macos/tree/55cc1773e4248e36fc996d033c6da0f47958c2dd/tools/EldenStatus) 和还原后的 `device/apps/boe-panel/README.md`。[12](12-boe-cdsp.patch) 包含三代 CDSP / Core ML 实验源码和测试。未附带芯片固件或模型编译产物。
- [prepare38.py](prepare38.py)、[check38.py](check38.py) 与驱动源码清单用于独立复现和回归。本次公开版将控制中心所用的本地账号名改为环境变量，补充解析器对可选 USB 模式的校验。外屏示例只保留判读所需的数字状态，使用合成的相对时间。

- `01` 调整 PRC .184 引导资料校验、BOE 面板、触控报告、内存配置与存储边界。`02` 调整帧缓冲、Metal 转换、增量写入、直接输出及调度。`03` 修改 HAL、采音、侧键、输入与桌面辅助程序。`04` 包含 USB 主机和 XNU 队列实验。`05` 修改 Linux 工具链和内核构建。`06` 增加显示补丁、RC5 双缓冲和模拟测试，包含 BSD-2-Clause-Patent 与 MIT 组件。`07` 更新音频、按键与背光，保留 BSD-2-Clause-Patent 声明。`08` 提供 GPL-2.0-or-later 桌面辅助工具与离线容量规划。
- Copyright (c) 2026, UniXNU contributors. All rights reserved. Copyright (c) 2026, ArmVirtPlatform contributors. All rights reserved. 参见 [BSD-2-Clause-Patent](BSD-2-Clause-Patent.txt)。音频和部分板级代码源自 [limingerf/UniXNU-tb710fu](https://github.com/limingerf/UniXNU-tb710fu)。显示助手及标明 MIT 的部分见 [MIT](MIT.txt)。
- Copyright (c) 2026, blu-sharky. All rights reserved. ShengUfs 相关来源见 [BSD-2-Clause](BSD-2-Clause.txt)。存储生成器仅为本地的固定版本生成差异。
- `04` 中两个 XNU 12377 补丁修改电源管理事件源和工作循环的队列处理。对应 Apple 开源代码及其修改遵循 [APSL 2.0](APSL-2.0.txt)，保留 [Apple XNU](https://github.com/apple-oss-distributions/xnu) 原文件版权及许可声明。修改源码以可读差异形式发布在[本项目](https://github.com/8gkgcom/y700-gen3-macos-boe/blob/main/04-usb-experimental.patch)。
- `prepare.py` 从公开上游检出完整设备树。上游包含 `drivers/Ath12kWifi`，其许可问题见[上游说明](https://github.com/PolCPP/unixnu-y700-gen3/blob/265d634c6de8aa8bb0a8d532add8c2372806d8cd/docs/SOURCES.md)及[讨论](https://github.com/UniXNU/Ath12kWifi/issues/17)。本仓库未复制该驱动目录。请先核对各组件的许可再另行分发。

本项目由社区独立开发，与 Lenovo、Qualcomm、Apple 无官方隶属关系。仓库不分发专有系统、芯片固件、SDK、用户数据、设备身份、分区转储、启动镜像或开发机的 Git 历史。
