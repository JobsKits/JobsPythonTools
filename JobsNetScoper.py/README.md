# JobsNetScoper 2.1.1 · 桌面网络拓扑

![Language Python](https://img.shields.io/badge/language-Python-0f766e) ![Type Desktop Tool](https://img.shields.io/badge/type-Desktop%20Tool-475569)

![Jobs出品，必属精品](https://picsum.photos/1500/400)

<!-- jobs-toc:start -->
<!-- jobs-toc:source {"v":2,"token":"[toc]"} -->
<details>
<summary>📚 目录（点击展开 / 收起）</summary>

- [🔥 前言](#%E5%89%8D%E8%A8%80)
- [接入拓扑与设备资料](#jobs-toc-heading-2)
- [2.0.6 窗口与抓包诊断](#jobs-toc-heading-3)
- [主题与语言选择](#jobs-toc-heading-4)
- [扫描、连接与画布功能](#jobs-toc-heading-5)
- [已有功能](#jobs-toc-heading-6)
  - [延续 2.0.1 的环境体检与自动补齐](#jobs-toc-heading-7)
- [快速启动](#jobs-toc-heading-8)
  - [手动安装完整依赖](#jobs-toc-heading-9)
- [GUI 功能](#jobs-toc-heading-10)
  - [语言选择与翻译范围](#jobs-toc-heading-11)
- [图标与拓扑的含义](#jobs-toc-heading-12)
- [报告与数据目录](#jobs-toc-heading-13)
- [可移动 Python 单文件包](#jobs-toc-heading-14)
- [保留的命令行功能](#jobs-toc-heading-15)
- [Windows EXE / macOS APP 与 DMG](#jobs-toc-heading-16)
- [源码与验证](#jobs-toc-heading-17)
- [官方参考与许可](#jobs-toc-heading-18)

</details>
<!-- jobs-toc:end -->

## 🔥 <span id="前言">前言</span>

> 当前总行数：181（有效行，不计空行、以 # 开头的行和代码围栏行，代码正文计入）

JobsNetScoper 用于查看网络拓扑和设备资料。

## <span id="jobs-toc-heading-2" data-jobs-toc="v2">接入拓扑与设备资料</span><!-- jobs-toc:heading-end -->

**界面预览**　网络拓扑演示，使用内置样例。

| macOS · JobsNetScoper | Windows · JobsNetScoper |
| :---: | :---: |
| [![macOS · JobsNetScoper](../官网/Screenshots/macOS/JobsNetScoper.png)](../官网/Screenshots/macOS/JobsNetScoper.png) | [![Windows · JobsNetScoper](../官网/Screenshots/Windows/JobsNetScoper.png)](../官网/Screenshots/Windows/JobsNetScoper.png) |

- 在「接入拓扑」将报告里的光猫、路由器或 AirPort Time Capsule 标为接入设备，再按管理端设备名单或自己已确认的接线为终端指定接入点。界面按接入点分组，显示各节点已确认的终端数。未指定归属的设备集中显示。
- 同一 IP 网段只用于逻辑视图。它不能确定终端接入了哪台设备。手动确认的关系在接入视图注明来源。
- 设备清单、详情与连接弹窗显示系统版本及来源。详情和弹窗还显示可用的主机名、MAC 与设备通告型号。本机版本由系统读取，远端缺少证据时显示「未识别」，也可按设备上的版本手动标注。
- 双击当前本机节点打开系统文件管理器的根目录。双击远端设备打开无系统标题栏的连接弹窗，标题放在内容区，底部「关闭」与 Esc 均可关闭。

## <span id="jobs-toc-heading-3" data-jobs-toc="v2">2.0.6 窗口与抓包诊断</span><!-- jobs-toc:heading-end -->

- 原生标题栏显示 JobsNetScoper。顶栏的模式、主题和语言保持同一行，跟随系统时优先使用 macOS 的首选语言。
- 「数据与工具」每行两个入口。「导入报告」读取已有 JSON，「查看报告」打开当前 HTML，「导出」仍提供完整报告及拓扑图片。
- 选择列表锚定在触发控件下方。设备详情沿用拓扑卡片的设备图标。运行终端随主题换色，右键提供「全选」「删除」「复制」，后两项需要有效选区。
- macOS 嗅探遇到 BPF 权限不足时，弹窗左侧「取消」、右侧「修复抓包权限」。应用运行环境读不到 ARP 缓存时，诊断会提示发现结果的覆盖限制。

[功能资产盘点](./.项目相关报告/JobsNetScoper功能资产盘点.md) · [macOS 抓包权限与邻居缓存](docs/macOS抓包权限.md)

## <span id="jobs-toc-heading-4" data-jobs-toc="v2">主题与语言选择</span><!-- jobs-toc:heading-end -->

- 两组选择面板都从按钮下方展开，打开与关闭使用卷帘式动画。
- 主题三项“跟随系统、白天、黑夜”一次显示完整；按钮按主题文字单独计算宽度。
- 语言列表与选中后的按钮显示内置 SVG 国旗；简体中文、繁体中文和藏文均使用中国国旗。
- 保留 18px 顶栏字号、即时切换和设置记忆；支持点击外部关闭与键盘选择。
- 设备连接窗口按内容收紧高度，正文和按钮为 18px；左侧红底白字“关闭”，右侧“连接”。

[主题与语言下拉说明](docs/2.0.5主题与语言下拉.md)

## <span id="jobs-toc-heading-5" data-jobs-toc="v2">扫描、连接与画布功能</span><!-- jobs-toc:heading-end -->

- 顶栏按实际文字度量适配长译文，主题和语言保持同一行。
- 左上角图标改为**鼠标悬停时顺时针旋转，离开立即停在当前角度**，再移入继续。
- 触控板双指捏合缩放；双指左右/上下滑动平移；普通鼠标滚轮继续缩放。
- 真实扫描加入有界、绑定所选网卡的 **ARP 发现**，不响应 Ping 但回复 ARP 的设备也可出现。只有实际应答生成响应设备，无权限/未完成会明确提示。
- 选中真实设备可点「连接设备」，也可双击卡片或设备列表。系统接收 SMB、macOS AFP 或网页连接请求后，应用自动关闭弹窗。请求失败时保留输入和错误提示，方便重试。时间胶囊可连接共享 `Data`，认证与最终结果由系统客户端处理。

[2.0.4 更新与使用说明](docs/2.0.4更新说明.md) · [扫描、嗅探与设备连接](docs/扫描嗅探与设备连接.md)

## <span id="jobs-toc-heading-6" data-jobs-toc="v2">已有功能</span><!-- jobs-toc:heading-end -->


应用名为 **JobsNetScoper**，主窗口显示原生标题和系统按钮。主要功能如下。

- **真实网络优先**：读取网卡后立即显示本机与配置网关，扫描结果逐步出现；进入演示后可点“返回真实网络”，恢复真实报告、选中设备、节点位置、缩放和报告入口，无需重扫。
- **设备识别**：增加有界 mDNS / DNS-SD / SSDP 发现，使用明确型号、服务角色和名称线索补充图标，显示判断依据；未知或矛盾的证据继续保持未知。
- **头部与提示**：主题和语言采用图标、行内标签与紧凑选择框，按钮提示带指向控件的箭头。
- **动画与手势**：左上角图标悬停时顺时针旋转、移开停止；视图菜单可关闭动画。增加触控板双指捏合缩放，保留原滚轮、节点拖动和画布平移；切换数据页不再重置缩放。
- **日志与语言**：运行中可切换十种界面语言，日志跟随主题着色。
- **macOS 嗅探**：启动及嗅探前检查 BPF 访问权限，明确区分权限问题与依赖问题；权限不足时提供“修复抓包权限”，经用户确认后使用 macOS 原生管理员授权，并复检结果。

[完整 2.0.3 更新说明](docs/2.0.3更新说明.md) · [macOS 抓包权限](docs/macOS抓包权限.md) · [画布手势](docs/画布手势.md)

### <span id="jobs-toc-heading-7" data-jobs-toc="v2">延续 2.0.1 的环境体检与自动补齐</span><!-- jobs-toc:heading-end -->

启动和打包先完成环境体检，识别 Python 版本与架构，寻找兼容环境，按需补装独立 Python 和依赖，再实际初始化 Qt 并渲染 SVG。环境通过后进入构建确认。PySide6 6.10.3 使用兼容的 CPython 3.10–3.14；升级请使用完整项目和本机构建入口。

**Python + PySide6 原生 GUI。** 左侧执行扫描、嗅探和导入，中央显示带真实设备图形的拓扑，右侧查看地址、证据和手动标注，最底部是可上下滚动的日志终端。

主入口 **`JobsNetScoper.py`** 位于本目录。完整解压后使用，保留旁边的 `JobsNetScoper/` 源码与资源目录。

![真实 GUI 窗口，合成演示数据](docs/GUI-light.png)

## <span id="jobs-toc-heading-8" data-jobs-toc="v2">快速启动</span><!-- jobs-toc:heading-end -->

GUI 使用 **64 位标准 CPython 3.10–3.14**、**PySide6 6.10.3** 和 **Scapy 2.x（≥2.6）**。平台入口可在缺少兼容 Python 时准备本应用独立的 Python 3.13；需要补齐 uv 时，先复用健康工具，缺失才查询官方稳定发布并保留同一发布的 SHA-256 核验。已有 Python 3.15 可以运行引导阶段，随后切换到兼容解释器。Windows GUI 面向 Windows 10 1809+ / Windows 11，macOS GUI 面向 macOS 13+。Linux 需要桌面图形环境和相应 Qt 系统库。系统版本依据见文末官方链接。

1. 完整解压 `JobsNetScoper_2.1.1_源码.zip`。
2. 进入 `JobsNetScoper.py` 文件夹，打开对应系统的启动脚本文件夹，再运行同名脚本：

| 平台 | 启动入口 |
| --- | --- |
| Windows | `【Windows】启动网络拓扑.bat/【Windows】启动网络拓扑.bat` |
| macOS | `【MacOS】启动网络拓扑.command/【MacOS】启动网络拓扑.command` |
| Linux | `【Linux】启动网络拓扑.sh/【Linux】启动网络拓扑.sh` |

3. 启动器先体检。已有健康环境直接复用；不足时列出修复计划，在用户缓存目录准备独立 Python / 依赖。**直接回车安装；输入任意字符（含空格）取消。** 同次修复只询问一次安装；健康环境不会被主动升级，依赖环境不放进交付工程。
4. 窗口打开后，在“网络接口”选择真实 Wi-Fi / 以太网网卡，点击“开始扫描”。可点“演示拓扑”熟悉界面，再点“返回真实网络”恢复真实结果。
5. 点击设备卡看详情，或者切到“设备清单”。底部可滚动查看过程和错误；右上角导出完整报告或 PNG / SVG。

也可在本目录运行统一 Python 入口：

```bash
python JobsNetScoper.py
```

macOS / Linux 通常使用 `python3`；Windows 也可使用 `py -3`。如果 `.command` 没保留执行权限，可在终端输入 `zsh `，再把脚本拖进去并回车。

### <span id="jobs-toc-heading-9" data-jobs-toc="v2">手动安装完整依赖</span><!-- jobs-toc:heading-end -->

已有兼容的 Python 3.10–3.14 虚拟环境时，在本目录运行：

```bash
python -m pip install -r JobsNetScoper/requirements.txt
python JobsNetScoper.py
```

启动器会验证 GUI 与 Scapy；构建时还验证 PyInstaller 6.14–6.x。所有检查在实际选定的解释器中执行，不根据外层终端的 Python 版本推测虚拟环境。安装命令、输出和错误同时显示在终端及日志中。健康体检会产生同名 `.environment.json` 结构化报告。说明见 [环境体检与修复](docs/环境体检与修复.md)。

Windows 实时嗅探需要单独安装 [Npcap](https://npcap.com/#download)；它没有包含在本包内。macOS / Linux 的捕获权限由系统配置决定。离线 PCAP 分析需要 Scapy，但不需要开启实时捕获权限。macOS 权限不足时提供“修复抓包权限”，用户确认范围后由系统请求管理员授权；权限属于当前账户，重启或设备重建后可能失效。GUI 继续以普通用户运行。

## <span id="jobs-toc-heading-10" data-jobs-toc="v2">GUI 功能</span><!-- jobs-toc:heading-end -->

| 区域 | 已实现操作 |
| --- | --- |
| 左侧网络发现 | 刷新网卡、选择源地址、指定 CIDR、开始扫描、被动嗅探、读取缓存、停止任务 |
| 扫描与嗅探设置 | 超时、并发、地址上限、可选 TCP 端口、嗅探秒数与报文数量上限 |
| 左侧数据与工具 | 两列显示导入 JSON 报告、导入 PCAP / PCAPNG、查看当前 HTML 报告、导出、演示 / 返回真实网络及环境诊断 |
| 中央拓扑 | 电脑、手机、平板、路由器、交换机、NAS、打印机、服务器等原创 SVG 图标；拖动节点、双指滑动平移、滚轮及双指捏合缩放、适应画布、重新排列；双击真实设备打开连接选择 |
| 搜索与视图 | 按名称 / IP / MAC 搜索，显示 / 隐藏通信线，设备清单与通信关系表格，排序与键盘选择 |
| 右侧设备详情 | 设备图标、IP、MAC、状态、接口、观察时间、发现依据；连接设备的 SMB / AFP / 网页服务；修改显示名称和图标，恢复自动判断 |
| 底部运行终端 | 主题配色、级别筛选、搜索、保存、清屏、跟随最新；右键全选、删除选中日志行、复制选中文字 |
| 主题与布局 | 白天、黑夜、跟随系统；监听系统外观变化；拖动上下和左右分隔条，保存窗口布局 |
| 界面语言 | 右上角选择十种语言或跟随系统，即时更新当前窗口并保存偏好；语言切换保留任务与工作状态 |
| 导出 | HTML / JSON / CSV 报告；真实画布 SVG / PNG；日志文件 |

扫描和解析在后台线程中运行，任务执行时仍可拖图、搜索和翻阅日志。点击“停止任务”请求取消，已经获得的结果仍会保存。真实预览开始后，失败或中止会保留已经取得的真实结果并标明部分；其他操作失败时保留原报告。

日志向上滚动后自动暂停跟随，新消息不会把你拉回底部；勾选“跟随最新”恢复。界面最多保留 5000 条内存记录，文件日志使用轮转保存。清屏不会删除已保存的日志。

### <span id="jobs-toc-heading-11" data-jobs-toc="v2">语言选择与翻译范围</span><!-- jobs-toc:heading-end -->

首次启动默认“跟随系统”。macOS 按系统首选语言顺序匹配，优先采用显式指定的简体或繁体文字；其他系统通过 Qt 获取首选语言。没有匹配项时使用 English。语言选项始终使用各语言的原生名称。选择结果写入 `~/JobsNetScoper/config.json` 的 `language` 项。

| 界面选项 | 语言代码 |
| --- | --- |
| 简体中文 | `zh_CN` |
| 繁體中文 | `zh_TW` |
| བོད་ཡིག（藏文） | `bo` |
| English | `en` |
| 日本語 | `ja` |
| Français | `fr` |
| Español | `es` |
| Deutsch | `de` |
| Русский | `ru` |
| 한국어 | `ko` |
| 跟随系统 | `system` |

语言切换直接更新现有窗口，不需要重启、重新扫描或重新打开报告。菜单、按钮、工具提示、表头、状态说明、应用生成的角色名称、演示名称，以及常用文件对话框控件随之更新；已输入的设备名称、网卡选择、筛选内容、选中设备、节点坐标、缩放和日志记录继续保留。

PNG / SVG 拓扑导出使用当前语言的标题、图例及可见界面文字。`network.json` 与保存的原始日志继续保留源数据和原始消息；真实主机名、用户标注、IP / MAC、路径和系统异常原文不会被翻译替换。HTML / CSV 报告沿用原有数据导出格式，界面语言切换不重写报告数据。

翻译目录和藏文字体随程序离线提供，无需联网翻译。内置 **Noto Serif Tibetan Regular 2.001** 用于藏文显示，版权为 **2018 Google LLC**，采用 **SIL Open Font License 1.1**；字体与许可独立于本项目的 MIT 源码许可，详见 [第三方声明](THIRD_PARTY_NOTICES.md)。

![真实 GUI 深色窗口，合成演示数据](docs/GUI-dark.png)

## <span id="jobs-toc-heading-12" data-jobs-toc="v2">图标与拓扑的含义</span><!-- jobs-toc:heading-end -->

图标有明确的来源：**配置角色、名称线索推测、手动指定、演示标签、未知**。本机和网关依据其角色展示；远端设备类型不可靠时保持未知。不能仅根据开放端口就断言设备一定是手机、电脑或打印机。

在右侧设备详情改名并点击「保存标注」，重新扫描或重启后，拓扑画布、设备清单与详情继续使用保存的名称。检测到有效且无冲突的 MAC 时，名称随同网段中的设备保留。暂时读不到 MAC 时，名称可按同一网卡、原始网段、网关和 IP 恢复。若识别到地址上换了设备，该地址的旧绑定不会套用。

仅靠地址保存的名称是地址别名，设备更换或 DHCP 重新分配地址后可用「恢复自动判断」清除。无稳定 MAC 时，图标和手动系统版本依然只在当次结果生效。显示名称不改变原始主机名、发现证据与网络状态。

| 元素 | 含义 |
| --- | --- |
| 默认路由配置线 | 所选接口的配置网关关系，不保证网关本次有响应 |
| 逻辑网段与归属虚线 | 基于地址范围分组；中心网络图形不是发现的一台交换机 |
| 通信观察线 | 捕获到相应地址之间的报文，不等于物理直连 |
| LLDP 通告线 | 收到邻居与端口通告；保留通告依据，不擅自推断所有物理端口 |
| 本次响应 / 本次观察 | 当前任务获得的响应或发送者证据 |
| 邻居缓存 | 系统已有 IP–MAC 记录，可能过期 |
| 历史快照 / PCAP | 当时的记录，不代表当前在线；保留原始观察时间 |
| 演示数据 | 完全合成的设备与通信，用于演示功能 |

**这版提供从当前接入点能够观察到的设备与逻辑拓扑。** 普通终端无法仅靠嗅探完整还原每台交换机、AP、VLAN 和网线接法；完整物理拓扑通常还需要设备管理信息。程序不会虚构这些不可见关系。

设备数量按地址记录统计，同一台硬件的多个地址可能分别出现。IPv4 用于设备发现；IPv6 当前保留可见通信元数据。未出现在图中不等于设备不存在，防火墙、休眠、无线隔离和覆盖范围都会影响结果。

## <span id="jobs-toc-heading-13" data-jobs-toc="v2">报告与数据目录</span><!-- jobs-toc:heading-end -->

默认数据保存在当前用户主目录中的 `JobsNetScoper/`。首次升级会读取并复制旧 `~/JobsNetScope/config.json` 的语言、主题、布局与稳定标注，新配置已有时以新配置为准；旧文件与报告保留原位。已有健康依赖缓存会继续复用。

数据目录：

| 路径 / 文件 | 用途 |
| --- | --- |
| `config.json` | 语言、主题、窗口布局、稳定设备的手动标注 |
| `logs/JobsNetScoper.log` | GUI 运行日志，按大小轮转 |
| `reports/时间戳/topology.html` | 自包含离线交互拓扑报告 |
| `reports/时间戳/network.json` | 完整节点、地址、证据、关系与通信聚合 |
| `reports/时间戳/devices.csv` | UTF-8 BOM 设备清单，包含显示名称与图标来源 |
| `reports/时间戳/netscope.log` | 该任务的处理日志 |

用户选择已有导出目录时，若发现同名报告，GUI 在该目录下建立新的子目录保护旧报告。导出 PNG / SVG 使用文件选择框。

拓扑画布最多绘制 300 个节点，超出数量明确提示，完整地址清单与 JSON 仍保留。HTML 报告的设备表分页、通信表限制前 100 条；GUI 表格使用模型加载完整报告记录。捕获数据有设备 / 通信 / LLDP 数量上限并会提示部分结果。

JSON 导入限制 20 MiB 并校验结构、端点与字段；只读取报告数据，不执行其中的内容。实时捕获默认非混杂模式，只导出网络元数据，不保存应用载荷或原始 PCAP。

## <span id="jobs-toc-heading-14" data-jobs-toc="v2">可移动 Python 单文件包</span><!-- jobs-toc:heading-end -->

<!-- NETSCOPE_PORTABLE -->
本次成品：`dist/2026.11.20 19-02-38/JobsNetScoper.pyz`。
<!-- /NETSCOPE_PORTABLE -->

`.pyz` 内包含本程序源码、环境体检模块、GUI、SVG 图标、离线翻译目录和藏文字体及其许可。它可以复制到其他目录运行，但**不是包含 Python 与 Qt 的原生安装包**。需有 Python 3.10+ 执行引导；GUI 启动时会按相同规则寻找或补齐兼容 Python 与依赖。没有任何 Python 时先使用完整包的平台入口。显式 CLI 子命令无需 Qt。

```bash
python JobsNetScoper.pyz
python JobsNetScoper.pyz gui --demo --theme dark
python JobsNetScoper.pyz gui --demo --language en
```

## <span id="jobs-toc-heading-15" data-jobs-toc="v2">保留的命令行功能</span><!-- jobs-toc:heading-end -->

GUI 是默认入口。显式 CLI 子命令仍可用于自动化，基础 CLI 扫描 / 缓存 / 报告不导入 Qt。以下示例在 `.pyz` 所在目录执行：

```bash
python JobsNetScoper.pyz interfaces
python JobsNetScoper.pyz doctor
python JobsNetScoper.pyz scan --interface 192.168.1.23 --open
python JobsNetScoper.pyz observe --interface 192.168.1.23 --open
python JobsNetScoper.pyz sniff --interface 192.168.1.23 --seconds 30 --open
python JobsNetScoper.pyz scan --interface 192.168.1.23 --cidr 192.168.1.0/24 --ports 80,443 --open
python JobsNetScoper.pyz import-pcap capture.pcapng --local-ip 192.168.1.23 --cidr 192.168.1.0/24 --open
python JobsNetScoper.pyz demo --open
python JobsNetScoper.pyz --help
```

`--interface` 可使用本机 IPv4、网卡名称或索引；同名多地址网卡使用本机 IPv4 精确选择。PCAP 的地址参数表示**抓包时**的上下文。`wizard` 子命令的网卡页可按 `←` 返回功能选择。

主动探测仅接受所选接口的直连子网。默认最多 254 个远端地址、24 个并发、单次超时 0.8 秒；大网段自动限定到本机所在 /24 或更小范围并注明部分覆盖。显式 CIDR 超过上限会报错，最大可设置 4096 地址。TCP 检测默认关闭，最多指定 16 个端口。所选源地址会绑定到探测，实际出口仍受操作系统路由影响。

## <span id="jobs-toc-heading-16" data-jobs-toc="v2">Windows EXE / macOS APP 与 DMG</span><!-- jobs-toc:heading-end -->

| 目标系统 | 本机构建入口 |
| --- | --- |
| Windows | `【Windows】📦生成exe.bat/【Windows】📦生成exe.bat` |
| macOS | `【MacOS】📦生成dmg.command/【MacOS】📦生成dmg.command` |

构建器使用 PyInstaller 的 **windowed** 模式，生成真正的 GUI 入口；Mac APP 不通过 Terminal 执行业务。原生产物包含 Python、Qt、Scapy、图标、翻译目录与藏文字体，普通 GUI 运行无需另装 Python；实时抓包驱动与权限仍由操作系统提供。

Windows 无依赖机器可完整解压 `JobsNetScoper_2.1.1_源码.zip`，再双击上表的 Windows 打包入口。BAT 优先查找可运行的 Python。缺少时调用随包 PowerShell 引导，显示来源和缓存位置，确认后准备独立 Python 3.13 及依赖。首次下载需要联网。

BAT 使用 ASCII 控制语句。随包引导以独立 Windows PowerShell 进程运行，`-ExecutionPolicy Bypass` 仅应用于该进程，受机器或用户组策略约束。执行策略拦截、安装取消和依赖失败都会返回非零状态。详见 [Windows 构建入口](【Windows】📦生成exe.bat/README.md)。

在目标操作系统、目标架构下构建。此目录的 macOS APP 和 DMG 通过顶层同名链接打开。已执行的检查和其他平台的验证范围见 [验证与交付](docs/验证与交付.md)。

构建先检查输入，再体检并按需补齐环境，随后实际运行源码 GUI 自检、检查图标及本机打包工具。终端出现“环境体检通过”后，才询问是否清理旧产物并构建。环境失败或此时取消均保留旧 `dist` 与旧入口。日志、结构化体检报告和源码 GUI 自检结果保存在 `build-logs/`。本次构建确认通过后，才清理本应用固定 `dist`，写入 `dist/YYYY.MM.DD HH-mm-ss/`。

生成之后，构建器分别验证可移动 pyz 和原生窗口，保存真实截图与自检 JSON。验证成功才创建顶层快捷入口，再打开产物目录并启动新 GUI。Windows 请分发整个生成的运行目录 ZIP；macOS 提供 APP / DMG，采用本地 ad-hoc 签名，未作开发者证书公证。

## <span id="jobs-toc-heading-17" data-jobs-toc="v2">源码与验证</span><!-- jobs-toc:heading-end -->

| 路径 | 内容 |
| --- | --- |
| `JobsNetScoper.py` | 按本目录定位源码的统一启动入口 |
| `JobsNetScoper/src/netscope/gui/` | 窗口、图形画布、日志、主题、线程、任务服务与偏好设置 |
| `JobsNetScoper/src/netscope/assets/icons/` | 原创设备与操作 SVG 图标 |
| `JobsNetScoper/src/netscope/assets/locales/` | 十种语言的离线 UTF-8 翻译目录及维护说明 |
| `JobsNetScoper/src/netscope/assets/fonts/` | Noto Serif Tibetan 字体、来源说明与 OFL 1.1 许可 |
| `JobsNetScoper/src/netscope/` | 平台发现、捕获、建模、报告、CLI、启动与构建 |
| `JobsNetScoper/tests/` | 无真实网络探测的单元与 GUI 回归测试 |
| `docs/2.0.4更新说明.md` | 本版字号、悬停旋转、触控板平移、ARP发现与设备连接 |
| `docs/扫描嗅探与设备连接.md` | 扫描/嗅探区别、漏报排查及时间胶囊连接 |
| `docs/2.0.3更新说明.md` | 上一版全部修复与真实/演示行为 |
| `docs/macOS抓包权限.md` / `docs/画布手势.md` | 系统授权范围、双指缩放与保留的交互 |
| `docs/多语言与抓包修复.md` | 2.0.2 的语言切换、数据边界、抓包兼容修复与许可说明 |
| `docs/验证与交付.md` | 已执行验证及尚未验证范围 |
| `docs/需求与实现评审.md` | 用户要求与实现映射 |
| `PRODUCT.md` / `DESIGN.md` | 产品范围、布局、视觉与交互约定 |
| `examples/demo/` | 合成演示 HTML / JSON / CSV |

在内层 `JobsNetScoper` 目录执行：

```bash
PYTHONPATH=src QT_QPA_PLATFORM=offscreen python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m compileall -q src tests
```

Windows PowerShell 先设置 `$env:PYTHONPATH = Join-Path $PWD 'src'`，可设置 `$env:QT_QPA_PLATFORM = 'offscreen'` 后再执行测试。测试数据是合成报文、系统输出夹具与 mock；没有把开发环境网络当成你的网络。

## <span id="jobs-toc-heading-18" data-jobs-toc="v2">官方参考与许可</span><!-- jobs-toc:heading-end -->

- [Qt 6.10 支持平台](https://doc.qt.io/qt-6.10/supported-platforms.html)
- [Qt 6.10 macOS 要求](https://doc.qt.io/qt-6.10/macos.html)
- [Qt for Python](https://doc.qt.io/qtforpython-6.10/)
- [PySide6 6.10.3 的 Python 版本约束](https://pypi.org/project/PySide6/6.10.3/)
- [uv Python 管理](https://docs.astral.sh/uv/guides/install-python/)
- [Scapy 安装与捕获依赖](https://scapy.readthedocs.io/en/stable/installation.html)
- [PyInstaller 官方手册](https://pyinstaller.org/en/stable/)
- [Python zipapp](https://docs.python.org/3/library/zipapp.html)

JobsNetScoper 原创源码与图标采用 MIT 许可。内置 Noto Serif Tibetan 字体采用 SIL Open Font License 1.1，许可原文位于 `JobsNetScoper/src/netscope/assets/fonts/OFL-NotoSerifTibetan.txt` 和 `LICENSES/OFL-NotoSerifTibetan.txt`。第三方组件保持自己的许可，详见 `THIRD_PARTY_NOTICES.md` 与 `LICENSES/`。
