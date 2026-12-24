# JobsPythonTools.py 窗口按钮排查

![Jobs出品，必属精品](https://picsum.photos/1500/400)

---

## 🔥 <span id="前言">前言</span>

> 当前总行数：24（有效行，不计空行、以 # 开头的行和代码围栏行，代码正文计入）

2026-12-23 在 [**macOS**](https://www.apple.com/macos/) 27.3.1 上复查账户切换器及其 11 个兄弟工程。兄弟工程的 19 个带标题栏窗口中，启用按钮的 940 个采样点全部命中对应控件，未发现空标题遮挡。兄弟工程的源码、偏好和安装包均未改动。

## 一、<span id="results">各工程实测结果</span> <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a>

红、黄、绿分别表示关闭、最小化、缩放或全屏。下表仅列出可用且命中通过的原生按钮。9 个对话框或面板的黄键禁用，远程访问请求的绿键禁用。两个无边框窗口另测自绘关闭键，不计入 19 个窗口及采样点总数。

| 工程与源码 | 窗口及可用按钮 | 通过点数 | 关闭行为实测 |
| --- | --- | ---: | --- |
| [JobsAppTrafficMonitor](../JobsAppTrafficMonitor.py/JobsAppTrafficMonitor/src/jobs_app_traffic_monitor/ui/main_window.py) | 主窗口红黄绿 | 90 | 模拟采集器正常停止后关窗 |
| [JobsCodexTokenMonitor](../JobsCodexTokenMonitor.py/JobsCodexTokenMonitor/src/jobs_codex_token_monitor/token_widget.py) | 设置、历史均为红绿 | 90 | 两个对话框均关闭，悬浮窗自绘关闭键也通过 |
| [JobsHotspot](../JobsHotspot.py/JobsHotspot/src/jobs_hotspot/ui.py) | 主窗口红黄绿 | 90 | 模拟有托盘时隐藏，无托盘且热点已关时进入退出流程 |
| [JobsMockTool](../JobsMockTool.py/app.py) | 主窗口红黄绿，节点编辑红绿 | 75 | 主窗口调用驻留确认，模拟取消后保留窗口。节点编辑正常关闭 |
| [JobsNetScoper](../JobsNetScoper.py/JobsNetScoper/src/netscope/gui/main.py) | 主窗口红黄绿，抓包修复、抓包环境均为红绿 | 150 | 空闲主窗口和两个对话框均关闭，[连接窗口](../JobsNetScoper.py/JobsNetScoper/src/netscope/gui/connections.py)自绘关闭键也通过 |
| [JobsRemoteHost](../JobsRemoteHost.py/JobsRemoteHost/JobsRemoteHost.py) | 主窗口红黄绿，访问请求红黄 | 55 | 主窗口进入停止服务和退出流程，关闭模拟访问请求触发拒绝 |
| [JobsReverseIPA](../JobsReverseIPA.py/JobsReverseIPA/ipa_reverse_tool/gui.py) | 主窗口红黄绿 | 45 | 空闲时关闭主窗口 |
| [JobsSSHKeyMgr](../JobsSSHKeyMgr.py/JobsSSHKeyMgr/src/jobs_ssh_key_mgr/app.py) | 主窗口红黄绿 | 90 | 无后台任务时关闭主窗口 |
| [JobsScreenCapture](../JobsScreenCapture.py/JobsScreenCapture/src/jobs_screen_capture/editor.py) | 编辑器红黄绿，[模式、目录、快捷键](../JobsScreenCapture.py/JobsScreenCapture/src/jobs_screen_capture/app.py)均为红绿 | 135 | 编辑器与三个对话框均关闭 |
| [JobsSystemMonitor](../JobsSystemMonitor.py/JobsSystemMonitor/src/jobs_system_monitor/ui.py) | 详情面板红绿 | 30 | 红键隐藏面板 |
| [LANFileServer](../LANFileServer.py/LANFileServer/lanfileserver/ui.py) | 主窗口红黄绿 | 90 | 无运行中服务时关窗 |

## 二、<span id="verification">复现方法与验证边界</span> <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a>

- **对照实验**　仅账户切换器向原生窗框插入玻璃视图。旧版 `1488ec9` 从玻璃主题启动后，90 个点全部被空标题 `NSTextField` 截获。[插入材质前隐藏空标题](../JobsCodexAccountSwitcher.py/JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/backdrop.py)后，90 个点全部通过。仓库内的[回归测试](../JobsCodexAccountSwitcher.py/JobsCodexAccountSwitcher/tests/test_ui.py/test_ui.py)覆盖三个按钮中心点。
- **命中测试**　从源码创建窗口，等待原生布局完成。通过 `standardWindowButton:` 取按钮，将中心及上下左右各偏移对应尺寸 21% 的点转换到窗口坐标，从最外层窗框调用 `hitTest:`。仅命中目标按钮或其子视图才通过。首次显示、调整尺寸、隐藏再显示及部分窗口的主题切换合计 73 组，固定尺寸的访问请求只测首次显示。
- **动作测试**　独立触发红键并核对关窗、隐藏、确认或退出分支。无边框窗口用 [**Qt**](https://www.qt.io/) 鼠标事件测自绘按钮。测试使用隔离配置和模拟数据，未启动真实网络服务、热点、录屏或账户操作。黄绿键只测命中，未逐个验证安装包的最小化、全屏和恢复过程。
- **运行环境**　[**Python**](https://www.python.org/) 窗口使用 Qt 6.10.3、6.12.0、6.12.1 或 [**Tkinter**](https://docs.python.org/3/library/tkinter.html)。密钥管理器本地虚拟环境依赖的 Python 3.15.2 框架已缺失，本次改用现有 Python 3.13 环境加载源码，原虚拟环境未改动。
- **远程协助原型**　表中为实际打包的 Tkinter 入口。另测 [**Swift**](https://www.swift.org/) 原型的[主窗口](../JobsRemoteHost.py/Sources/JobsRemoteHost/MainWindowController.swift)和[其他连接方式](../JobsRemoteHost.py/Sources/JobsRemoteHost/AlternativeConnectionsWindowController.swift)。前者红黄绿、后者红键的中心均命中，原型结果单列。

<a id="🔚" href="#前言" style="font-size:17px; color:green; font-weight:bold;">我是有底线的➤点我回到首页</a>
