# JobsNetScoper 功能资产盘点

![Jobs出品，必属精品](https://picsum.photos/1500/400)

<!-- jobs-toc:start -->
<!-- jobs-toc:source {"v":2,"token":"[toc]"} -->
<details>
<summary>📚 目录（点击展开 / 收起）</summary>

- [🔥 前言](#%E5%89%8D%E8%A8%80)
- [一、功能与生命周期](#inventory)
- [二、实际验证与待核](#verification)
- [三、构建产物与证据](#deliverables)

</details>
<!-- jobs-toc:end -->

---

## 🔥 <span id="前言">前言</span>

> 当前总行数：38（有效行，不计空行、以 # 开头的行和代码围栏行，代码正文计入）

当前盘点对应 2.1.1。本版修复重新扫描时手动设备名称被覆盖。运行入口见[项目 README](../README.md)。

## 一、<span id="inventory">功能与生命周期</span> <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a>

| 入口 | 行为及相对 2.0.5 的变化 | 默认与持久化 | 源码 |
| --- | --- | --- | --- |
| 终端 `wizard` | 网卡页按 `←` 返回功能选择，可重新选择运行方式 | 回车使用本页默认项。待选网卡只保留于本轮，选定后才交给报告流程 | [向导](../JobsNetScoper/src/netscope/cli.py) · [终端输入](../JobsNetScoper/src/netscope/console.py) |
| 扫描、嗅探、缓存、环境诊断 | 按所选网卡和网段采集证据。macOS 空邻居缓存增加诊断；过滤系统占位本机 MAC。ARP 发现无法运行时，报告标明部分覆盖 | 启动刷新网卡；扫描与嗅探由用户启动。真实观测、缓存、配置各有独立状态。成功任务可生成本地报告 | [系统读取](../JobsNetScoper/src/netscope/system.py) · [ARP](../JobsNetScoper/src/netscope/lan.py) · [任务](../JobsNetScoper/src/netscope/gui/service.py) |
| 嗅探权限弹窗 | macOS BPF 权限导致嗅探失败后显示说明，左「取消」，右「修复抓包权限」。后者启动原生授权并复检；已有有效拓扑和报告可继续使用 | 主界面没有常驻修复按钮。默认焦点是取消；修复仅在用户选中后执行。权限由系统管理，设备重建后可能失效 | [交互](../JobsNetScoper/src/netscope/gui/main.py) · [权限](../JobsNetScoper/src/netscope/capture_permissions.py) |
| 窗口与顶栏 | 原生窗框显示 JobsNetScoper。主题、语言和当前模式同排，长译文适配最小支持窗口 | 主题、语言默认跟随系统并记住用户选择。macOS 语言按系统首选语言顺序匹配；无匹配时回退英文 | [窗口](../JobsNetScoper/src/netscope/gui/main.py) · [语言](../JobsNetScoper/src/netscope/gui/i18n.py) · [主题](../JobsNetScoper/src/netscope/gui/theme.py) |
| 主题、语言、网卡、设备类型及日志级别选择 | 下拉从所属控件底边展开，一次显示一层列表，空间不足时在列表内滚动 | 弹层随触发控件关闭；语言、主题和网卡选择由偏好管理，设备类型仅在保存标注后生效 | [下拉组件](../JobsNetScoper/src/netscope/gui/dropdown.py) · [偏好](../JobsNetScoper/src/netscope/gui/preferences.py) |
| 左下「数据与工具」 | 两列排列。导入报告读已有 JSON，查看报告打开当前 HTML，导出保存报告或图片；同时提供导入抓包、演示与诊断 | 查看与导出是否启用取决于当前结果。导入历史或演示数据有来源标识 | [窗口与动作](../JobsNetScoper/src/netscope/gui/main.py) |
| 接入拓扑 | 标记接入点、指定终端归属及接入点上联，按节点显示直连终端数及待归属。接入关系注明手动确认 | 默认为待归属。同一原始网段内，两端均具备唯一且有效的 MAC 时保存接入关系。纯 IP 节点、手填接入点及演示／历史修改仅保留于对应报告会话 | [接入视图](../JobsNetScoper/src/netscope/gui/access_view.py) · [接入模型](../JobsNetScoper/src/netscope/gui/access_topology.py) |
| 设备清单与详情 | 显示系统版本及来源。详情还显示随选择和主题更新的设备图标、主机名、MAC 和通告型号 | 本机版本由操作系统提供。远端无来源时显示「未识别」，手动版本按现有设备标注规则保存 | [列表](../JobsNetScoper/src/netscope/gui/tables.py) · [详情及标注](../JobsNetScoper/src/netscope/gui/main.py) · [本机版本](../JobsNetScoper/src/netscope/system.py) |
| 拓扑画布改名与保存标注 | 手动名称优先于自动发现。重新扫描的预览、最终结果和重启后的结果均恢复可匹配名称 | 优先按 MAC 和原始网段。没有可靠 MAC 时，名称按当前网卡、网关、原始网段、设备角色及 IP 保存为地址别名。已知身份出现矛盾时停止匹配，演示与历史报告不套用地址别名。「恢复自动判断」清除当前匹配的手动名称 | [名称匹配与配置](../JobsNetScoper/src/netscope/gui/preferences.py) · [保存入口](../JobsNetScoper/src/netscope/gui/main.py) |
| 双击当前本机或右侧「打开本机根目录」 | 通过系统文件管理器打开根目录。macOS 路径为 `/` | 只在当前真实网络结果中识别本机。演示及历史报告中的本机记录不触发本机根目录动作 | [主窗口入口](../JobsNetScoper/src/netscope/gui/main.py) |
| 连接远端设备 | 详情按钮或双击打开无系统标题栏的对话框，由内容区显示标题和设备资料。底部「关闭」或 Esc 可退出，系统接收请求后自动关闭 | 默认 SMB，认证与最终连接结果由系统客户端处理。提交失败保留输入及错误提示，协议和共享名仅用于本次连接 | [连接窗口](../JobsNetScoper/src/netscope/gui/connections.py) |
| 底部运行终端 | 文本、级别色与背景随主题更新。右键依次提供全选、删除、复制；删除与复制要求有效选区 | 删除处理内存中选中的日志记录，磁盘上的轮转日志继续保留。终端原文依旧可以保存为文件 | [终端](../JobsNetScoper/src/netscope/gui/log_panel.py) · [主题](../JobsNetScoper/src/netscope/gui/theme.py) |
| Windows BAT 启动与构建 | 优先查找可运行的 Python。缺少时用独立 Windows PowerShell 进程调用随包引导。BAT 控制语句统一为 ASCII，失败保留原退出码 | 执行策略参数随该进程结束，组策略仍有效。用户确认后，独立解释器和依赖保存在当前用户应用缓存。环境体检通过后才提示确认构建 | [运行入口](../【Windows】启动网络拓扑.bat/【Windows】启动网络拓扑.bat) · [构建入口](../【Windows】📦生成exe.bat/【Windows】📦生成exe.bat) · [原生引导](../bootstrap/native-windows.ps1/native-windows.ps1) |
| 私有 Python 引导的 uv | Python／MacOS／Linux／Windows 源码入口先复用实际运行且具备安全安装参数的 uv；获准补齐时解析 Astral 官方稳定发布，归档与 SHA-256 固定于本次解析版本 | 应用缓存按实际版本保存。有效解释器与健康工具离线复用，正式发布、摘要及交付路径分别检查。Python 解析与摘要夹具、POSIX 引导夹具及 PowerShell 语法通过；Windows 原生冷机和现有成品另验 | [Python 引导](../JobsNetScoper/src/netscope/bootstrap.py) · [MacOS／Linux 引导](../bootstrap/native-posix.sh/README.md) · [Windows 引导](../bootstrap/native-windows.ps1/README.md) |
| macOS APP 与 DMG | 打包嵌入十种语言的本地网络授权说明，系统统一管理授权 | 现行构建为本地 ad-hoc 签名；Network Topology Observation 由 Apple 签名与描述文件另行授权 | [构建器](../JobsNetScoper/src/netscope/build.py) · [授权说明](../docs/macOS抓包权限.md) |

## 二、<span id="verification">实际验证与待核</span> <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a>

- 终端向导源码通过 19 项 CLI 测试及 macOS 伪终端回退测试。测试使用隔离网卡清单，未触发扫描。Windows 控制台实测和新版打包待核。

- 2.1.1 在 macOS Cocoa 运行 92 项相关测试，通过保存、重新扫描预览及最终结果、重启、恢复自动判断及同地址 MAC 变化的回归。用隔离配置和模拟扫描结果复现旧版名称被覆盖。
- 2.1.0 在 macOS Cocoa 完成 60 项交互及数据回归。通过合成报告验证归属、上联与计数；确认本机图形和列表双击提交根目录 URL。用系统客户端替身验证连接成功交接、失败重试和历史报告的本机记录。
- Windows 执行策略原始报错发生在引导脚本加载阶段，应用环境体检尚未运行。新版两个 BAT 使用系统原生 PowerShell 的固定路径，限定策略至单次进程，支持缺 Python 时进入体检、确认和私有环境准备。引导套件 16 项通过、Windows 专用用例跳过。Windows 10 Home 真实引导、依赖安装及 EXE 输出待目标机验收。

- 2.0.7 在 macOS Cocoa 使用系统客户端替身验证关闭、失败与重试，以及详情连接按钮和双击入口，18 项回归通过。实际 Finder 认证与挂载待用户连接时确认。复核主题与语言下拉的卷帘动效和国旗，23 项相关测试通过。

以下为 2.0.6 验证记录。

- 本机 macOS 27.2.1（arm64）复现 Qt 系统语言为 `C`，Core Foundation 首选语言为简体中文。切换手选德语后重新选择「跟随系统」，实现返回简体中文。
- 对照本机历史报告，原扫描因 BPF 权限跳过 ARP。系统邻居缓存可按图一的 IP 和 MAC 匹配该设备，应用运行环境收到空表。新版 APP 的只读缓存任务也返回空表并显示诊断提示。以当前系统权限短时被动嗅探 4 秒获得 237 帧，图一设备未出现在结果中。没有修改权限或向设备发送探测包。
- 固定 PySide6 6.10.3 在 macOS Cocoa 验证德、法、西等语言的最小窗口，实测接口下拉与导出菜单位于触发按钮下方。权限失败、取消与修复分支通过模拟验证。管理员授权本身及实体触控板未执行。
- 完整套件运行 446 项，444 项通过。两项合成捏合手势用例在 2.0.5 成品上同样失败。

## 三、<span id="deliverables">构建产物与证据</span> <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a>

- 2.1.1 提供 macOS arm64 APP、DMG、PYZ 和完整源码 ZIP。macOS 原生与可移动包通过 Cocoa 自检，Windows EXE 由目标系统构建。
- 2.1.0 本机构建包含 macOS arm64 APP、DMG、PYZ、Cocoa 截图及自检 JSON。已从无关目录启动 APP 并通过自检，DMG 通过只读挂载和签名核对。Windows 源码包包含两个 BAT、原生引导和完整 Python 项目。
- 2.0.7 的 APP 签名、Cocoa 冒烟和 DMG 校验通过。该版本的可移动 PYZ 与当时源码逐字节一致。
- 2.0.6 APP 在无关工作目录启动，系统语言解析为简体中文。DMG 的校验与只读挂载通过，挂载后的 APP 通过严格签名验证。
- [文件摘要](../SHA256SUMS.txt)覆盖当前源码与发行文件。本轮构建目标是本机 macOS arm64，Windows 和 Linux 原生成品及系统交互待各端验证。

<a id="🔚" href="#前言" style="font-size:17px; color:green; font-weight:bold;">我是有底线的➤点我回到首页</a>
