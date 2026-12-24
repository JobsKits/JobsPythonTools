# ChatGPT（原CodeX）账户切换工具

![Language Python](https://img.shields.io/badge/language-Python-0f766e) ![Type Desktop Tool](https://img.shields.io/badge/type-Desktop%20Tool-475569)

![Jobs出品，必属精品](https://picsum.photos/1500/400)

<!-- jobs-toc:start -->
<!-- jobs-toc:source {"v":2,"token":"[toc]"} -->
<details>
<summary>📚 目录（点击展开 / 收起）</summary>

- [🔥 前言](#jobs-toc-heading-1)
- [一、功能与工程归属](#features)
- [二、目录与入口](#layout)
- [三、账户设置与操作](#account-operations)
- [四、开发与打包](#development)
  - [【MacOS】📦生成dmg.command/【MacOS】📦生成dmg.command](#jobs-toc-heading-6)
  - [【Windows】📦生成exe.bat/【Windows】📦生成exe.bat](#jobs-toc-heading-7)
- [五、数据、日志与恢复](#data-recovery)
- [六、验证与常见问题](#verification)
- [七、本仓目录与脚本入口](#repository-layout-and-entrypoints)

</details>
<!-- jobs-toc:end -->

---

## <span id="jobs-toc-heading-1" data-jobs-toc="v2">🔥 <font id=前言>前言</font></span><!-- jobs-toc:heading-end -->

> 当前总行数：137（有效行，不计空行、以 # 开头的行和代码围栏行，代码正文计入）

使用 [**Python**](https://www.python.org/) 和 [**PySide6**](https://doc.qt.io/qtforpython-6/) 编写的 [**macOS**](https://www.apple.com/macos/) / [**Windows**](https://www.microsoft.com/windows) 账户切换工具。

**最低支持系统：[Windows](https://www.microsoft.com/windows) 10 64 位（x64）。** 这是当前最低支持目标；具体最低 build 尚未锁定，完整实机兼容性仍待验证。

## 一、<span id="features">功能与工程归属</span> <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a>

Token 上下行监控由同级 [JobsCodexTokenMonitor](../JobsCodexTokenMonitor.py/README.md) 独立提供；本工程只提供账户管理，不包含用量监控或钩子配置功能。启动器保留旧钩子的退役应答，避免已运行会话因缓存旧命令而报错。

**兼容条件：桌面应用必须实际使用所选 Codex 数据目录中的 `auth.json`，凭据存储为 `file`。文件切换不等于桌面授权成功，真实双账户端到端切换仍需实机核验。** `keyring` / `auto` / `ephemeral` 拒绝账户操作。默认免口令，开启保护后账户库加密；不自动退出登录或撤销授权。

入口导航：[功能](#features) · [账户操作](#account-operations) · [开发与打包](#development) · [数据与恢复](#data-recovery) · [验证](#verification) · [资产盘点](./.项目相关报告/Codex账户切换工具资产盘点.md)。

**界面预览**　账户列表采用两个示例账户。

| macOS · JobsCodexAccountSwitcher | Windows · JobsCodexAccountSwitcher |
| :---: | :---: |
| [![macOS · JobsCodexAccountSwitcher](../官网/Screenshots/macOS/JobsCodexAccountSwitcher.png)](../官网/Screenshots/macOS/JobsCodexAccountSwitcher.png) | [![Windows · JobsCodexAccountSwitcher](../官网/Screenshots/Windows/JobsCodexAccountSwitcher.png)](../官网/Screenshots/Windows/JobsCodexAccountSwitcher.png) |

| 功能 | 行为 |
| --- | --- |
| 打开 / 解锁账户库 | 未打开时加载账户库，加密库提示输入原口令。已打开时刷新列表与当前缓存状态 |
| 添加账户 | 在独立浏览器中正常授权，可在工具内取消并重试。等待授权超过 5 分钟后自动结束本轮 |
| 保存账户 | 同一账户更新最新缓存，名称冲突拒绝覆盖 |
| 可选口令保护 | 默认免口令。开启后使用 Scrypt / Fernet 加密，关闭后以明文保存 |
| 切换 | 关闭所选桌面应用，保存当前最新凭据，原子替换目标缓存并重启 |
| 账户列表 | 双击切换，右键可切换、启动 Codex、更改备注或刷新。选中账户后可删除对应本地保存 |
| 进程保护 | 关闭桌面应用前列出仍在运行的其他客户端及 PID，识别 [**VS Code**](https://code.visualstudio.com/) 的 Codex 扩展。退出相应客户端后可重新检查。写入前再次核对 |
| 使用说明 | 鼠标悬停在标题后的蓝色问号上，查看切换、授权与账户范围说明。移开即收起。键盘可用 Tab 聚焦、Esc 收起 |
| 界面偏好 | 右上角可选跟随系统、白天、黑夜、液态玻璃和十种界面语言。重启恢复所选偏好 |
| macOS 窗口 | 左上角红键关闭、黄键最小化、绿键全屏，按住 Option 点绿键可缩放。切换账户时需等操作结束后再关闭。浏览器授权期间关闭会先询问是否取消授权 |
| 下拉操作 | 菜单从按钮下沿展开，蓝底白字标出当前行。点击选项或用方向键选择后按回车确认。按 Esc 或点击其他区域可取消 |

本工程是 [JobsPythonTools.py](../README.md#single-repository-management) 中的普通源码目录。源码、文档与版本由父仓统一管理，取得总仓即可获得本工具；独立运行和双端打包能力保留。忽略规则统一维护在父仓 `../.gitignore`，文档目录转换使用父仓的外置工具。

## 二、<span id="layout">目录与入口</span> <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a>

```text
JobsCodexAccountSwitcher.py/
├── README.md
├── .项目相关报告/Codex账户切换工具资产盘点.md
├── icon.png
├── 【MacOS】📦生成dmg.command/【MacOS】📦生成dmg.command
├── 【Windows】📦生成exe.bat/【Windows】📦生成exe.bat
├── dist/YYYY.MM.DD HH-mm-ss/
│   ├── JobsCodexAccountSwitcher.app         # macOS
│   ├── JobsCodexAccountSwitcher/            # Windows 完整运行目录
│   │   ├── JobsCodexAccountSwitcher.exe
│   │   └── _internal/
│   └── JobsCodexAccountSwitcher.dmg / .zip
└── JobsCodexAccountSwitcher/
    ├── pyproject.toml
    ├── src/jobs_codex_account_switcher/
    │   ├── app.py / core.py / platforms.py
    │   ├── appearance.py / backdrop.py / localization.py
    │   └── preferences.py / flags/         # 主题、语言下拉与本地国旗
    ├── scripts/
    └── tests/
```

第一层 APP / DMG 相对链接或 EXE / ZIP 快捷方式指向当前真实产物。APP 自带 Python 和依赖；Windows ZIP 包含完整运行目录，分发时保留 EXE 与 `_internal/`，不能只复制 EXE。不需要 Token 工具，macOS 与 Windows 分别在对应系统构建。

## 三、<span id="account-operations">账户设置与操作</span> <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a>

- 打开“ChatGPT（原CodeX）账户切换工具”，确认 Codex 数据目录与桌面程序路径。优先使用已保存的目录，其次读取 `CODEX_HOME`，最后使用当前用户的 `.codex`。已失效的打包验收临时路径会在启动时清除。修改后的目录在成功保存账户或完成切换并请求启动后保存。MacOS 按 Bundle ID 发现应用，兼容桌面应用更名为 `ChatGPT.app`。Windows 提供候选安装路径和手动选择 EXE。

- 免口令账户库默认自动打开。已加密时，点击“打开 / 解锁账户库”并输入原口令。库已打开时点击同一按钮会刷新账户列表和当前缓存标记，状态区会确认刷新结果。需要加密时勾选“启用口令保护”，设置并确认至少 12 字符的口令。解锁后可取消勾选关闭保护，已有账户会保留。口令不保存，忘记后无法解密已有加密库。关闭保护后，账户凭据以明文保存。请勿将账户库或真实登录文件提交到 Git。

- 在 Codex 正常登录账户 A，结束任务并完整退出桌面应用、CLI 和 IDE 后端。点击“保存当前登录账户”，在“账户备注”中填写 A。

- 选择“添加账户（独立浏览器授权）”，填写备注 B，再在浏览器中选择另一个账户并授权。关闭浏览器后，可回到工具点击“取消授权”，结束本轮 CLI 并恢复添加和保存操作。等待授权超过 5 分钟同样会自动结束本轮。授权使用独立临时目录，成功后写入账户库，当前桌面登录保持原样。MacOS 自动发现桌面应用内置 CLI，Windows 可手动选择原生 `codex.exe`。CLI 不可用时，可手动在 Codex 登录 B 后完整退出并保存。退出登录可能撤销原会话，需要重新授权。

- 双击目标账户，或右键选择“切换账户并启动 Codex”。如果出现“以下客户端仍在运行”，先保存工作，完全退出列出的客户端，再点“重新检查”。切换器保留目标选择，点“取消”或按 Esc 可返回列表。

- 检查通过后，默认选中蓝色的“否”，按回车或 Esc 均可取消。点击红色的“是”才会关闭所选应用、切换缓存并重启。正常退出失败时会终止该应用残留进程，运行中的任务会中断，请先保存工作。启动失败可调整应用路径后点击右键菜单的“启动 Codex”。“启动 Codex”直接打开所选桌面应用，使用当前登录缓存。

- 在桌面应用检查目标邮箱和工作区，并正常发起任务。需要切回时，再双击原账户。

“完整退出”不等于关闭窗口；Mac 使用退出应用，Windows 退出窗口及后台进程。任务、云端聊天、连接、远程配对、插件权限与订阅可能属于账户或工作区，工具不迁移这些数据，不保证切换后仍可使用原账户资源。

在账户列表中右键目标账户，选择“更改备注”。输入框预填原备注，确定后立即保存并保持选中。备注为 1～80 个字符，必须唯一。账户行及列表空白处的右键菜单均提供“刷新缓存状态”。空列表可点“重新加载”。列表可滚动。选中账户后，“删除选中账户的本地保存”才可点击，确认后删除账户库内的保存。

面板右上角提供主题和语言。主题默认跟随系统。白天和黑夜固定明暗，液态玻璃随系统切换明暗，浅色用青蓝与淡紫渐变，深色用深蓝与靛紫渐变。圆角输入框、列表和按钮透出底色，切回白天或黑夜恢复原有控件。MacOS 在支持的版本使用原生玻璃或毛玻璃。Windows 11 在支持的版本使用系统窗口材质，内容区保持不透明。开启减少透明度或增强对比度时保留不透明底色。缺少原生材质时由 Qt 在不透明底色上绘制。语言默认简体中文，还支持繁体中文、藏文、英语、日语、法语、西班牙语、德语、俄语和韩语，切换立即生效。重启后恢复已保存的主题与语言。

MacOS 上两种启动入口均通过系统 `/usr/bin/open` 打开所选应用。启动时清除切换器进程继承的区域设置环境变量，Codex 使用自身和系统的语言偏好。

## 四、<span id="development">开发与打包</span> <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a>

适用范围限于通过 [**Google**](https://accounts.google.com/) 账户网页登录的 [**ChatGPT**](https://chatgpt.com/) 账户。通过保存、恢复 [**Codex**](https://openai.com/codex) 的文件登录缓存并重启桌面应用，减少重复浏览器授权。添加账户在独立临时 `CODEX_HOME` 中授权，不覆盖当前桌面登录文件。

[**Windows**](https://www.microsoft.com/windows) **兼容范围：当前构建与成品测试目标为 Windows 10 / 11 x64；Windows XP、Vista、7、8、8.1 不支持当前图形依赖。** [**Qt 6.8 官方 Windows 平台表**](https://doc.qt.io/qt-6.8/windows.html)列出的 x64 基线为 Windows 10 1809+ / Windows 11；本项目未锁定具体运行库版本，不能据此承诺每次构建都兼容同一最低系统版本。

成品已包含 [**Python**](https://www.python.org) 与图形依赖，运行成品无需另外安装 Python；源码运行和打包才需要开发依赖。EXE 架构随构建所用 Python 和依赖 wheel 决定，x86 / ARM64 尚无统一交付验收；Windows 原生界面与分发仍须在对应目标机验证。

构建要求为 `Python>=3.11`、`PySide6>=6.8,<7`、`PyInstaller>=6.10,<7`，另含账户加密与进程依赖，详见[依赖配置](./JobsCodexAccountSwitcher/pyproject.toml)。Windows 使用 `onedir` 分发，保留 EXE 与 `_internal/` 完整目录，不能只拷 EXE。

| 入口 | 环境、操作与输出 |
| --- | --- |
| `./【MacOS】📦生成dmg.command/【MacOS】📦生成dmg.command` | 内置 Homebrew / Python 自检，构建账户 APP / DMG |
| `./【Windows】📦生成exe.bat/【Windows】📦生成exe.bat` | 检查 Python 与 PowerShell，构建账户 EXE / ZIP |
| `./JobsCodexAccountSwitcher/scripts/build.py/build.py` | 内层构建器，同样要求阅读自述并确认 |

需要 Python 3.11+，依赖为 PySide6、[**cryptography**](https://cryptography.io/) 和 [**psutil**](https://psutil.readthedocs.io/)，构建另需 [**PyInstaller**](https://pyinstaller.org/)。健康依赖复用；缺少必需依赖时直接回车安装，任意非空输入、EOF 或非交互均取消；失败立即停止。

MacOS 打包入口在脚本内完成 [**Homebrew**](https://brew.sh/) 与 Python 环境自检。已有健康 Homebrew 时默认跳过更新，可单独确认执行 `brew update` 刷新本体与公式索引。缺失 Homebrew 时，精确输入 `YES` 选择系统安装目录，其它输入或回车选择用户目录。新系统缺少 Command Line Tools 时按系统提示完成安装后重试。已有 Homebrew Python 通过版本及标准库检查后直接复用，缺少兼容版本时按提示安装或修复并复检。不兼容的旧虚拟环境会改名备份后重建。

开始构建前提示并确认清理本工程固定 `./dist/` 的旧产物；拒绝外部或符号链接目录。不会清理账户库、源码或其它工具。产物使用 `YYYY.MM.DD HH-mm-ss` 时间目录，成功后发布第一层入口、打开产物位置并启动账户 APP / EXE；成功结尾无需回车，失败不启动旧包。包未正式签名 / 公证。

macOS 源码运行：

```shell
python3 -m venv ./JobsCodexAccountSwitcher/.venv
./JobsCodexAccountSwitcher/.venv/bin/python -m pip install \
    -e ./JobsCodexAccountSwitcher
./JobsCodexAccountSwitcher/.venv/bin/python \
    ./JobsCodexAccountSwitcher/scripts/launch.py/launch.py
```

Windows PowerShell：

```powershell
& .\JobsCodexAccountSwitcher\.venv\Scripts\python.exe `
    .\JobsCodexAccountSwitcher\scripts\launch.py\launch.py
```

`--codex-home PATH` 仅为本次启动指定数据目录。下次正常启动仍使用原偏好。账户库使用工具的系统应用数据目录。Token 参数已移到独立监控工程，旧命令应改用独立工具。

已打开的客户端可能继续执行旧钩子：旧 `--hook-report` 只输出合法 JSON 迁移提示并退出，旧 `--hook-launch` 静默退出。这两条退役路径只使用标准库，不读取会话、账户或输入事件，不启动 / 调用监控工具，也不打开账户窗口。监控 GUI、安装或移除钩子的参数仍拒绝；新钩子只应指向独立监控 APP。

### <span id="jobs-toc-heading-6" data-jobs-toc="v2">[【MacOS】📦生成dmg.command/【MacOS】📦生成dmg.command](./【MacOS】📦生成dmg.command/【MacOS】📦生成dmg.command)</span><!-- jobs-toc:heading-end -->

> **目的：** 在本机生成 JobsCodexAccountSwitcher 的 APP / DMG，并打开本次成品。

- 阅读自述后按回车准备环境。已有健康 Homebrew 时，脚本会单独询问是否更新。直接回车跳过并检查本机 Python，输入任意字符（含空格）后回车执行更新。更新失败会记录警告，Homebrew 复检通过后继续检查 Python。
- 必需依赖缺失时按回车安装，任意非空输入取消。环境或复检失败时停止。
- 确认构建范围后准备虚拟环境与依赖，仅清理本工具外层 `dist/` 的旧产物。
- 打包并校验 APP，封装 DMG，统一输出到 `dist/YYYY.MM.DD HH-mm-ss/`。
- 更新第一层产物快捷方式，打开产物目录，再启动本次 APP。失败时查看系统临时目录中的构建日志。 [MacOS 打包脚本说明](./【MacOS】📦生成dmg.command/README.md)

### <span id="jobs-toc-heading-7" data-jobs-toc="v2">[【Windows】📦生成exe.bat/【Windows】📦生成exe.bat](./【Windows】📦生成exe.bat/【Windows】📦生成exe.bat)</span><!-- jobs-toc:heading-end -->

> **目的：** 在 Windows 本机生成 JobsCodexAccountSwitcher 的 EXE 分发目录与 ZIP。

Windows 构建输出与日志统一 UTF-8，仅设置当前构建进程及子进程；直接调用内层构建器同样处理 GBK 重定向。[构建辅助脚本说明](./JobsCodexAccountSwitcher/scripts/README.md)列出入口、边界与隔离测试。

* 显示构建说明，依次检查 `py -3` 和 `python`，转交本工程构建器。
  * 没有可用 Python 3.11+：提示安装并停止；`--help` 只显示说明。
* 确认后准备项目虚拟环境；必需依赖缺失时回车安装，任意非空输入取消。
* 清理本工具外层 `dist/`，生成并核验 EXE 目录和 ZIP，保存到同一构建时间目录。
* 更新 EXE / ZIP 快捷方式，打开产物目录并启动新 EXE；失败时停止并保留日志。

## 五、<span id="data-recovery">数据、日志与恢复</span> <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a>

- `accounts.enc`：系统应用数据目录 `Jobs/CodexAccountSwitcher` 中的账户库，保留原位置与格式。免口令时为明文，开启口令后加密；忘记口令无法解密。重新打包与功能拆分不迁移或清空账户数据。
- [**Qt**](https://www.qt.io/) `QSettings` 保存主题、语言、数据目录和应用路径，口令只在本次解锁时使用。显示名与内部标识分开，程序文件名和数据目录仍沿用原名。
- 构建日志：系统临时目录中的 `JobsCodexAccountSwitcher-build.log`；终端显示依赖与构建进度。
- `enroll-*` 临时授权目录：正常完成或取消后删除。崩溃后确认工具退出再人工清理；删除本地文件不会撤销服务器授权。
- 实例与操作锁：`instance.lock` 和所选 Codex 目录中的 `.jobs-account-switch.lock`；确认无相关进程后再处理异常残留，不能并发切换时删锁。

JWT 仅用于本地身份匹配，不进行服务器验签，也不代表授权仍有效。不要把账户库、`auth.json` 或其它凭据提交入库、上传或写进日志。

## 六、<span id="verification">验证与常见问题</span> <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a>

测试使用临时目录和虚拟授权，覆盖账户库、关闭浏览器后的取消入口、列表选中态、账户菜单、主题与语言偏好、文件操作以及进程保护。macOS 原生窗口另有[标题栏按钮命中测试](./JobsCodexAccountSwitcher/tests/test_ui.py/README.md)，并已用临时原生应用核验启动语言环境。真实双账户授权、Codex 重启后的界面语言和 Windows 成品运行状态见[资产盘点](./.项目相关报告/Codex账户切换工具资产盘点.md#current-verification)。

```shell
cd ./JobsCodexAccountSwitcher
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src .venv/bin/python \
    -m unittest discover \
    -s tests \
    -t . \
    -v
```

**为什么切换要关闭桌面应用？** 应用或后端可能持有旧凭据并刷新写回。工具确认进程停止后再替换；当前 Codex 任务会中断，先保存工作。

**提示“VS Code · Codex”怎么办？** 等编辑器里的任务结束并保存文件。MacOS 上切到 VS Code 按 `⌘Q` 完全退出，Windows 上退出所有相关编辑器窗口。回到切换器点“重新检查”。如果只显示 `codex`，按 PID 核对正在运行的命令行或编辑器任务。切换器不会替你结束其他客户端。切换完成后可重新打开编辑器。

**所选目录中没有 `auth.json`？** 先核对“Codex 数据目录”和桌面应用实际使用的目录。默认安装通常使用当前用户的 `.codex`。确认目录后，再检查登录状态与凭据存储方式。切换预检通过后才会请求关闭应用。

**缓存匹配但桌面没有切换？** 桌面可能使用独立登录层或受管策略；重新正常授权，工具不绕过认证。

**Token 监控去哪了？** 使用独立 [JobsCodexTokenMonitor](../JobsCodexTokenMonitor.py/README.md)，在主面板直接切换“窗口置顶”，从 `⋯ → 设置…` 控制外观和联动。

## 七、<span id="repository-layout-and-entrypoints">本仓目录与脚本入口</span> <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a>

以下为本工具的源码与维护入口，由父仓 `JobsPythonTools.py` 统一跟踪；依赖环境、Git 元数据、构建缓存和生成产物略去。

```text
.
├── .gitignore
├── 【MacOS】📦生成dmg.command/【MacOS】📦生成dmg.command
├── 【Windows】📦生成exe.bat/【Windows】📦生成exe.bat
├── assets/
├── icon.png
├── JobsCodexAccountSwitcher/
│   ├── JobsCodexAccountSwitcher.py/
│   ├── pyproject.toml
│   ├── scripts/
│   ├── src/
│   └── tests/
├── .项目相关报告/
└── README.md
```

* `JobsCodexAccountSwitcher/src/` 保存账户管理实现；`scripts/` 保存构建、启动和快捷方式辅助代码，`tests/` 保存回归用例，`assets/` 与图标目录保存资源。



<!-- JOBS_TERMINAL_STYLE_V1:BEGIN -->

> Windows 终端配色保护：支持完整颜色查询的交互控制台会先保存当前会话默认前景、背景与16色色表，再临时使用黑底白字和统一强调色；正常结束、业务失败及可捕获中断后恢复。用户运行中自行改动的颜色保留并提示，不修改用户主题、共享 Profile、注册表或全局策略。快照不包含进入前任意叠加的临时文字样式。非控制台、重定向、`NO_COLOR`、Sourcetree 及无法可靠保存／恢复颜色的环境保持原状态或降级为纯文本。

> `.cmd`／`.bat` 入口内嵌完整会话守护：黑底白字及强调色保护就绪或明确降级后才开始业务，全部退出路径同步等待恢复回执；同时核对父进程身份。原 PowerShell／Python 启动命令和业务参数不经过再次解析，保护初始化后恢复进入时的延迟扩展模式，原业务自己的 `setlocal` 保留；嵌套 PowerShell 复用同一会话保护。守护脚本只写入本轮系统临时目录，成功恢复后清理控制文件。

> 强制结束进程或终端崩溃无法保证自动恢复。恢复失败时保留并提示本轮 `%TEMP%\JobsTerminalStyle-<PID>-*.ps1` 恢复脚本，需在原控制台核对后运行；不要通过重置用户配置恢复。`-ExecutionPolicy Bypass` 如被入口使用，仅作用于本次子进程，不持久修改策略。

> 验证范围：已完成 PowerShell 语法、参数／退出与隔离生命周期核验；Windows 原生控制台的显示、按键与 `Ctrl+C` 实机验证尚未完成。

<!-- JOBS_TERMINAL_STYLE_V1:END -->

<a id="🔚" href="#前言" style="font-size:17px; color:green; font-weight:bold;">我是有底线的➤点我回到首页</a>
