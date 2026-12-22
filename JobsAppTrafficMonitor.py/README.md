# `JobsAppTrafficMonitor`

![Language Python](https://img.shields.io/badge/language-Python-0f766e) ![Type Desktop Tool](https://img.shields.io/badge/type-Desktop%20Tool-475569)

![Jobs出品，必属精品](https://picsum.photos/1500/400)

<!-- jobs-toc:start -->
<!-- jobs-toc:source {"v":2,"token":"[toc]"} -->
<details>
<summary>📚 目录（点击展开 / 收起）</summary>

- [🔥 前言](#jobs-toc-heading-1)
- [一、目录结构](#jobs-toc-heading-2)
- [二、当前能力](#jobs-toc-heading-3)
- [三、打包入口](#jobs-toc-heading-4)
  - [【MacOS】📦生成dmg.command/【MacOS】📦生成dmg.command](#jobs-toc-heading-5)
  - [【Windows】📦生成exe.bat/【Windows】📦生成exe.bat](#jobs-toc-heading-6)
- [四、成品运行环境](#jobs-toc-heading-7)
- [五、输出目录](#jobs-toc-heading-8)
- [六、平台边界](#jobs-toc-heading-9)
- [七、Mac Python 环境自检](#jobs-toc-heading-10)
- [八、本仓目录与脚本入口](#repository-layout-and-entrypoints)
- [九、Windows 采集验证](#windows-etw-validation)

</details>
<!-- jobs-toc:end -->

---

## <span id="jobs-toc-heading-1" data-jobs-toc="v2">🔥 <font id=前言>前言</font></span><!-- jobs-toc:heading-end -->

> 当前总行数：110（有效行，不计空行、以 # 开头的行和代码围栏行，代码正文计入）

JobsAppTrafficMonitor 在 [**macOS**](https://www.apple.com/macos/) 使用 `nettop`，在 [**Windows**](https://www.microsoft.com/windows) 使用系统 ETW 网络事件，按 App / 进程统计上下行流量。

**最低支持系统：[Windows](https://www.microsoft.com/windows) 10 64 位（x64）。** 这是当前最低支持目标；具体最低 build 尚未锁定，完整实机兼容性仍待验证。

## <span id="jobs-toc-heading-2" data-jobs-toc="v2">一、目录结构 <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a></span><!-- jobs-toc:heading-end -->

**界面预览**　应用收发速率表，采用示例数据。

| macOS · JobsAppTrafficMonitor | Windows · JobsAppTrafficMonitor |
| :---: | :---: |
| [![macOS · JobsAppTrafficMonitor](../官网/Screenshots/macOS/JobsAppTrafficMonitor.png)](../官网/Screenshots/macOS/JobsAppTrafficMonitor.png) | [![Windows · JobsAppTrafficMonitor](../官网/Screenshots/Windows/JobsAppTrafficMonitor.png)](../官网/Screenshots/Windows/JobsAppTrafficMonitor.png) |

```text
.
├── README.md
├── 【MacOS】📦生成dmg.command/【MacOS】📦生成dmg.command
├── 【Windows】📦生成exe.bat/【Windows】📦生成exe.bat
└── JobsAppTrafficMonitor/
    ├── pyproject.toml
    ├── icon.png
    ├── assets/
    ├── scripts/
    │   └── artifact_shortcuts.py
    ├── src/
    │   └── jobs_app_traffic_monitor/
    └── tests/
```

- `./README.md`：外层总说明，统一解释 Python 工程、macOS 入口和 Windows 入口。
- `./【MacOS】📦生成dmg.command/【MacOS】📦生成dmg.command`：macOS 打包入口，双击后生成 `.app` 和 `.dmg`。
- `./【Windows】📦生成exe.bat/【Windows】📦生成exe.bat`：Windows 打包入口，在 Windows 本机生成 `.exe`。
- `./JobsAppTrafficMonitor/`：内层 Python 工程目录，保存源码、测试、配置、资源和构建辅助脚本。

外层 `.bat` / `.command` 直接放在本目录；平台入口说明统一收口在本文件。

## <span id="jobs-toc-heading-3" data-jobs-toc="v2">二、当前能力 <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a></span><!-- jobs-toc:heading-end -->

**Windows 网络采集需以管理员身份运行。** 权限不足、会话冲突或事件丢失会在窗口显示错误，空态按钮可重新加载；不会自动提权、修改用户组或把采集失败显示成零流量。[项目配置](./JobsAppTrafficMonitor/pyproject.toml)声明 `Python>=3.11`、`PySide6>=6.8,<7`；ETW 采集只用 Python 标准库与 Windows API。Windows 构建脚本安装 [**PySide6**](https://doc.qt.io/qtforpython-6/) / [**PyInstaller**](https://pyinstaller.org/)，缺少 Python 时尝试通过 [**winget**](https://learn.microsoft.com/windows/package-manager/winget/) 安装 Python 3.13。

![image-20260622150607027](./JobsAppTrafficMonitor/assets/image-20260622150607027.png)

- macOS 使用系统自带 `nettop` 获取每个进程的累计接收/发送字节数。
- 自动计算采样字节数、实时上传/下载速度和累计流量。
- 将 App 内的 Helper / XPC 进程归并到所属 `.app`。
- 外源 App 名称标红，系统 App 与系统进程使用默认颜色。
- App 行支持右键在 Finder / Windows 资源管理器中显示实际程序。
- 提供 [**PySide6**](https://doc.qt.io/qtforpython-6/) 桌面界面。
- macOS 点击黄色最小化按钮后隐藏主窗口并驻留系统顶部菜单栏；点击图标可恢复，菜单可退出并停止采集器。
- Windows 按 TCP / UDP、IPv4 / IPv6 网络事件中的 PID 累计收发字节，同一 EXE 路径的进程归组。统计从本次采集启动开始，超过 12 秒无事件的行隐藏，累计账本仍保留；同一程序恢复流量或启动新进程后，继续显示本次采集的累计值。速率按快照间隔计算，空闲时归零。
- Windows 只创建 `JobsAppTrafficMonitor.Network` 实时会话，关闭 / 退出时停止自己的会话，不接管系统 `NT Kernel Logger`，不生成 ETL 或修改持久配置。

## <span id="jobs-toc-heading-4" data-jobs-toc="v2">三、打包入口 <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a></span><!-- jobs-toc:heading-end -->

程序只读取进程身份与字节计数，不读取、解析或保存数据包内容。

[**Windows**](https://www.microsoft.com/windows) **兼容范围：当前构建与成品测试目标为 Windows 10 / 11 x64；Windows XP、Vista、7、8、8.1 不支持当前图形依赖。** [**Qt 6.8 官方 Windows 平台表**](https://doc.qt.io/qt-6.8/windows.html)列出的 x64 基线为 Windows 10 1809+ / Windows 11；本项目未锁定具体运行库版本，不能据此承诺每次构建都兼容同一最低系统版本。

成品已包含 [**Python**](https://www.python.org) 与图形依赖，运行成品无需另外安装 Python；源码运行和打包才需要开发依赖。EXE 架构随构建所用 Python 和依赖 wheel 决定，x86 / ARM64 尚无统一交付验收；Windows 原生界面与分发仍须在对应目标机验证。

JobsAppTrafficMonitor 不提供外层源码运行入口；用户运行程序时，应先通过对应平台脚本生成 `.dmg` 或 `.exe`，再从打包产物启动。

### <span id="jobs-toc-heading-5" data-jobs-toc="v2">[【MacOS】📦生成dmg.command/【MacOS】📦生成dmg.command](./【MacOS】📦生成dmg.command/【MacOS】📦生成dmg.command)</span><!-- jobs-toc:heading-end -->

> **目的：** 生成按 App 流量监控工具的 macOS APP / DMG。

* 阅读自述并回车，检查 Homebrew、Python 3.11+ 和 macOS 构建工具。
* 准备项目虚拟环境与 Qt / 打包依赖。
  * 必需依赖缺失：回车安装，任意非空输入取消；安装或复检失败时停止。
* 清理本工具外层旧 `dist/`，构建 APP，核验 Qt 平台插件并执行本地临时签名。
* 在构建时间目录中封装 DMG，更新快捷方式，打开产物目录并启动 APP；日志位于系统临时目录。

双击外层脚本：

```text
./【MacOS】📦生成dmg.command/【MacOS】📦生成dmg.command
```

脚本自动补齐构建环境，通过 [**PyInstaller**](https://pyinstaller.org/) 生成 `.app`，再封装为自包含 `.dmg`。构建结束后 Finder 自动定位安装包。脚本执行本机临时签名，不包含 Apple Developer ID 和苹果公证。

运行前脚本会打印内置自述并等待回车确认；确认前不会安装依赖或生成构建产物。日志写入系统临时目录中的 `【MacOS】📦生成dmg.log`。

### <span id="jobs-toc-heading-6" data-jobs-toc="v2">[【Windows】📦生成exe.bat/【Windows】📦生成exe.bat](./【Windows】📦生成exe.bat/【Windows】📦生成exe.bat)</span><!-- jobs-toc:heading-end -->

> **目的：** 在 Windows 本机构建按进程流量监控 EXE；采集需管理员权限。

* 阅读说明后继续，查找 `py -3` 或 `python`。
  * Python 缺失：确认后通过 winget 安装；winget 不可用或安装失败时停止。
* 创建或复用构建虚拟环境，检查 PySide6 与 PyInstaller。
  * 依赖缺失：回车安装，任意非空输入取消；安装后复检。
* 清理外层旧 `dist/`，在构建时间目录生成并核验单文件 EXE。
* 更新快捷方式，打开产物目录并启动本次 EXE；失败时保留终端错误。

把完整项目放到 Windows 电脑，双击外层脚本：

```text
./【Windows】📦生成exe.bat/【Windows】📦生成exe.bat
```

脚本自动检查 Python，创建内部构建环境并生成自包含 `.exe`。Windows 安装包必须在 Windows 上构建，macOS 不负责交叉生成 EXE。

Windows 脚本会暂停展示内置说明，继续后可能通过 `winget` 安装 Python，并从 PyPI 下载 PySide6 与 PyInstaller。未进行 Windows 代码签名，SmartScreen 可能提示未知发布者。

## <span id="jobs-toc-heading-7" data-jobs-toc="v2">四、成品运行环境 <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a></span><!-- jobs-toc:heading-end -->

由构建脚本生成的 `.dmg/.exe` 已包含 Python、PySide6 和项目代码。普通用户运行成品时：

- 不需要安装 Homebrew。
- 不需要安装 Python。
- 不需要安装 PySide6。
- 不会修改用户的开发环境。

环境体检与自动安装只发生在构建脚本中。

## <span id="jobs-toc-heading-8" data-jobs-toc="v2">五、输出目录 <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a></span><!-- jobs-toc:heading-end -->

| 平台 | 输出位置 |
| --- | --- |
| macOS App | `./dist/YYYY.MM.DD HH-mm-ss/JobsAppTrafficMonitor.app` |
| macOS DMG | `./dist/YYYY.MM.DD HH-mm-ss/JobsAppTrafficMonitor-版本号-macOS-架构.dmg` |
| Windows EXE | `./dist/YYYY.MM.DD HH-mm-ss/JobsAppTrafficMonitor.exe` |

## <span id="jobs-toc-heading-9" data-jobs-toc="v2">六、平台边界 <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a></span><!-- jobs-toc:heading-end -->

- macOS 版本已经具备按 App 实时统计能力。
- Windows 解码微软公开的 v2 [TCP 事件](https://learn.microsoft.com/windows/win32/etw/tcpip-typegroup1)与 [UDP 事件](https://learn.microsoft.com/windows/win32/etw/udpip-typegroup1)，累计其中的 `PID` / `size`；忽略连接、重传与未知事件版本。计数反映系统网络事件中的包大小，不是网卡总计或账单流量，也不追溯程序启动前的历史。
- Windows 将事件时间与同一系统句柄取得的[进程创建时间](https://learn.microsoft.com/windows/win32/api/processthreadsapi/nf-processthreadsapi-getprocesstimes)、EXE 身份绑定，保留各生命周期账本；PID 被复用时不会把旧程序累计归给新 EXE。缓冲事件早于当前进程出生、进程已退出或权限不足而无法证明历史身份时，字节保留在“PID（身份未验证）”行，不猜测对应应用。
- Windows 普通权限启动会保留窗口与管理员权限提示；退出后通过右键“以管理员身份运行”重开。另一个本工具实例正在采集时不会抢占或停止它。若异常终止留下同名会话，确认所有本工具实例已退出后，在管理员终端执行 `logman stop JobsAppTrafficMonitor.Network -ets`，再重开。
- 会话启动失败与撤回失败会同时保留诊断；撤回尚未成功时保留清理句柄。关闭窗口或托盘退出遇到清理失败会保留窗口和重试入口，不将尚未撤回的会话当作退出成功。
- ETW 缓冲区丢失事件时停止显示统计并提示重新加载，避免继续显示不完整的精确计数。Windows 10 / 11 各架构的图形界面、打包成品和高负载持续采集仍需分别验收。
- VPN、代理进程可能隐藏内部转发流量的原始 App 身份。
- macOS 构建脚本只执行本机临时签名，没有 Apple Developer ID 和苹果公证。
- Windows EXE 没有代码签名，SmartScreen 可能提示未知发布者。

打包前会清理该应用工程的旧 `dist` 产物，清理失败则停止；成功后自动打开当前平台产物的磁盘位置并运行本次生成的 APP / EXE，结尾无需回车。失败时不启动软件；运行前的防误触确认保留。

必需依赖缺失时，直接回车联网安装；输入任意字符后回车取消整个流程。安装失败或复检仍不可用时停止，不继续清理旧产物或打包。健康依赖直接复用；可选升级和词库更新仍为回车跳过、任意字符执行。

第一层交付目录与平台打包脚本同层保存 `dist/`，以及最新 APP / DMG 的相对符号链接（Mac）或 EXE / 分发包的 `.lnk`（Windows）。双击快捷方式即可接触成品，真实文件保留在 `dist/`；成功构建自动更新入口，清理旧产物时移除对应旧入口。尚无成品时不生成无效快捷方式。

构建产物使用本机本地构建时间，格式为 `YYYY.MM.DD HH-mm-ss`（年月日时分秒），例如 `2020.06.04 12-23-21`。每次构建的 APP、DMG、EXE、ZIP 和配套文件统一保存到交付层 `./dist/YYYY.MM.DD HH-mm-ss/`，同次构建只取一次时间；第一层快捷方式指向本次时间目录，成功后打开该目录并启动其中的软件。旧产物沿用原有清理规则；历史产物缺少可靠构建时间时，不补写推测时间。

## <span id="jobs-toc-heading-10" data-jobs-toc="v2">七、Mac Python 环境自检 <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a></span><!-- jobs-toc:heading-end -->

实际使用 Python 的 Mac 入口通过脚本内部的具名函数执行环境自检，完整自检实现随该脚本携带。先阅读自述并确认，再自检 [**Homebrew**](https://brew.sh/)：已有安装执行 `brew update`，只更新自身和配方索引，不全量升级其它软件；缺少时安装并复检。安装路径精确输入 `YES` 选择系统标准目录，其它输入或回车选择用户目录；失败停止，不自动改换路线。新系统缺少 Command Line Tools 时按系统提示完成安装后重试。

[**Python**](https://www.python.org) 使用 Homebrew 配方；实际版本和标准库满足工具要求时复用，不兼容时才安装 / 升级并复检。必需修复直接回车执行，任意非空输入（含空格）、EOF 或非交互缺失环境均停止。旧虚拟环境不兼容时完整改名备份后重建，保留备份。Homebrew 安装路径选择、更新、Python 版本与健康检查均封装在实际执行脚本内部，不依赖外部环境支持库、同步脚本或父仓文件。Windows 入口保持原有平台环境流程；运行已打包成品无需准备构建环境。

## 八、<span id="repository-layout-and-entrypoints">本仓目录与脚本入口</span> <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a>

以下为本工具的源码与维护入口，由父仓 `JobsPythonTools.py` 统一跟踪；依赖环境、Git 元数据、构建缓存和生成产物略去。

```text
.
├── .gitignore
├── 【MacOS】📦生成dmg.command/【MacOS】📦生成dmg.command
├── 【Windows】📦生成exe.bat/【Windows】📦生成exe.bat
├── JobsAppTrafficMonitor/
│   ├── assets/
│   ├── icon.png
│   ├── pyproject.toml
│   ├── scripts/
│   ├── src/
│   └── tests/
└── README.md
```

* `JobsAppTrafficMonitor/src/` 保存采集器与桌面界面；`scripts/` 保存产物快捷方式辅助代码，`tests/` 保存回归用例。

## 九、<span id="windows-etw-validation">Windows 采集验证</span> <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a>

隔离用例 [`test_windows_etw.py`](./JobsAppTrafficMonitor/tests/test_windows_etw.py/test_windows_etw.py) 检查 Win64 结构布局、事件解码、payload PID、PID 复用与历史归属、EXE 归组、空闲后累计保留、速率归零、启动与撤回双失败后的清理重试，不启动系统跟踪。在内层工程运行时设置 `PYTHONPATH=src`，执行 `python -m unittest discover -s tests -t . -p test_windows_etw.py`；Windows PowerShell 用 `$env:PYTHONPATH='src'` 设置当前进程环境。

原生验收只需 64 位 Python 3.11+，无需安装 Qt。管理员终端在本文目录执行：

```powershell
python -B .\JobsAppTrafficMonitor\tests\windows_etw_smoke.py\windows_etw_smoke.py
```

该脚本创建本机 TCP echo 与 UDP 回环，检查真实 ETW 当前 PID 收发计数，再停止会话并按系统命名查询确认撤回；不访问互联网，不修改网络或代理。正常结果包含 `status: PASS`、实际 PID / EXE / 收发字节数和会话清理结果；权限不足和采集失败返回非零。二进制解码夹具通过不代表真实 Windows 采集、图形界面或 EXE 打包已经通过。

<a id="🔚" href="#前言" style="font-size:17px; color:green; font-weight:bold;">我是有底线的➤点我回到首页</a>
