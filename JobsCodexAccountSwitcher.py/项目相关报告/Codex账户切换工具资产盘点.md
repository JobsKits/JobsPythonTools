# Codex账户切换工具资产盘点

![Jobs出品，必属精品](https://picsum.photos/1500/400)

---

## 🔥 <font id=前言>前言</font>

盘点更新于 2026-12-13。功能范围为 [**Codex**](https://openai.com/codex) 账户管理、授权和桌面启动。操作与构建入口见[项目 README](../README.md)，验证状态见[本轮验证](#current-verification)。

## 一、<span id="asset-inventory">功能与数据</span> <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a>

| 入口 | 行为与本轮差异 | 默认值与持久化 | 生命周期 | 源码 |
| --- | --- | --- | --- | --- |
| 窗口与数据目录 | 简体中文面板内显示“Codex账户切换工具”。[**MacOS**](https://www.apple.com/macos/) 窗口顶部移除旧品牌标题。清除已失效的打包验收目录，保留用户自定义目录 | 优先使用已保存的目录，其次是 `CODEX_HOME`，最后是用户 `.codex`。`--codex-home` 仅在本次启动生效。目标应用优先恢复已选路径，否则自动发现 | 启动时获取单实例锁并加载设置。成功保存或切换并请求启动后才记住操作所用的目录 | [窗口](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/app.py) |
| 打开 / 解锁与空态重载 | 免口令库自动打开。加密库交互输入原口令，失败会提示。已打开时重新显示列表及缓存标记，并反馈结果 | 保护默认关闭，兼容旧加密库。账户保存于应用数据目录的 `accounts.enc` | 库解锁后保留在当前窗口，进程退出后加密库需重新解锁 | [窗口](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/app.py)、[账户库](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/core.py) |
| 添加账户 / 取消授权 | 浏览器授权期间提供取消。关闭浏览器后，可回工具取消并重试。等待超过 5 分钟自动结束本轮 | CLI 路径保存为用户设置，授权使用临时 `CODEX_HOME`。只有授权成功才保存账户 | 完成、取消、失败或超时后清理临时授权目录，并按账户选择状态恢复操作 | [授权入口](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/app.py) |
| 保存当前登录账户 | 读取所选数据目录的文件登录态，同一身份更新最新缓存，备注冲突会提示。运行中的 Codex、CLI 或 IDE 后端会阻止写入 | 登录态存入账户库，口令保护按当前库设置。写入失败时恢复内存账户数据 | 完整退出桌面和相关后端后保存 | [文件切换](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/core.py)、[进程检查](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/platforms.py) |
| 删除选中账户的本地保存 | 只有选中有效账户且当前允许操作时可点。用户确认后删除对应的本地保存 | 默认无选中项。删除结果写回账户库 | 列表选择变化和授权结束后重新计算启用状态 | [列表与操作](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/app.py) |
| 双击 / 右键切换账户并启动 Codex | 预检缺少 `auth.json` 时提示核对目录。切换确认框左侧问号为红色。确认后关闭目标进程，保存现有账户最新缓存，切换到目标账户再打开桌面应用 | 默认聚焦「否」。切换依赖 `file` 凭据存储，更新账户库和所选数据目录的 `auth.json` | 预检通过后显示确认框。点击「否」或按 Esc 取消。点击「是」后依次关闭、切换、重启。正在运行的其他客户端阻止登录文件替换 | [`Window.switch`、`Window.message`](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/app.py)、[文件切换](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/core.py) |
| 切换前的客户端检查 | 原流程先关闭桌面应用才发现其他客户端。现在先列出外部后端及 PID，按扩展路径识别 [**VS Code**](https://code.visualstudio.com/) 的 Codex 后端，MacOS 提示切到编辑器按 `⌘Q`。无法识别来源时显示进程名。其他客户端由用户退出 | 默认聚焦「取消」，Esc 取消。保留账户选择，不保存进程清单或退出许可 | 「重新检查」复核路径、缓存身份及进程，检查通过后显示切换确认。关闭前再扫描一次。仅在关闭前排除所选应用的进程，登录文件写入前仍检查全部客户端 | [`Window.recheck_clients`、`Window.switch`](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/app.py)、[`require_stopped`、`close_app`](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/platforms.py)、[十语提示](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/localization.py) |
| 账户行右键启动 Codex | 新增“启动 Codex”，直接打开所选桌面应用并使用当前登录。切换与直接启动共用系统启动路径。MacOS 启动时清除继承的区域设置变量，沿用系统及应用语言偏好 | 使用配置里的桌面应用路径 | 可用于切换后重新打开应用 | [右键菜单](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/app.py)、[启动实现](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/platforms.py) |
| 右键更改备注 / 刷新缓存状态 | 账户行支持备注和刷新，列表空白处可刷新。当前缓存标记来自所选数据目录 | 备注持久化到库。缓存标记按当前文件重算 | 确认改名后更新列表。刷新时重新读取当前缓存身份 | [右键菜单](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/app.py) |
| 右上角主题 | 跟随系统、白天、黑夜 | 默认跟随系统，选择存入 `QSettings` 的 `theme` | 切换立即生效，跟随系统时响应系统外观变化 | [主题](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/appearance.py) |
| 右上角语言 | 简体中文、繁体中文、藏文、英语、日语、法语、西班牙语、德语、俄语和韩语 | 默认简体中文，选择存入 `QSettings` 的 `language` | 界面文本随选择更新，重启恢复 | [语言](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/localization.py)、[窗口](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/app.py) |

## 二、<span id="current-verification">本轮验证</span> <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a>

| 2026-12-13 | 状态 | 验证范围 |
| --- | --- | --- |
| 源码 | Qt 离屏及 MacOS Cocoa 环境各通过 81 项测试 | [进程测试](../JobsCodexAccountSwitcher/tests/test_process_switch.py/test_process_switch.py)覆盖同名外部进程、双端扩展路径、进程检查失败、确认期间新增占用。[窗口测试](../JobsCodexAccountSwitcher/tests/test_ui.py/test_ui.py)覆盖取消、保留选择、占用消失后重新检查、确认并切换临时文件。桌面退出和启动使用测试替身 |
| 界面 | 原生窗口检查通过 | 十种语言的提示框在白天和黑夜主题下均位于可用屏幕内。检查了简中、英文和藏文渲染。简中和英文验证了取消默认焦点与 Esc |
| MacOS 成品 | arm64 构建并更新本机应用，安装副本与产物逐文件比对一致 | 使用工程虚拟环境和 [构建器](../JobsCodexAccountSwitcher/scripts/build.py/build.py) 生成 `dist/2026.12.13 11-14-42/`。[App](../JobsCodexAccountSwitcher.app) 本地签名校验通过。[DMG](../JobsCodexAccountSwitcher.dmg) 完整性、只读挂载、包内签名、主程序及 Applications 链接通过核对。DMG 的 SHA-256 为 `de4ad5f40e4f48c166e917a03026b8b7b9149d2960c00236845bd02493156438` |
| 本机占用 | 项目成品和安装版均实测 | 临时账户库和虚拟登录文件配合本机真实 VS Code 扩展。双击目标，提示与实际进程一致，复查仍有占用时保持拦截。取消后保留选择，ChatGPT 和编辑器后端仍运行，测试账户库及登录文件校验值不变 |
| 待核验 | 真实授权与 Windows 原生运行 | 未关闭真实客户端，未切换真实账户。真实双账户授权、重启后的桌面账户及语言、Windows EXE 构建与实机交互仍待核验 |

### 2.1、2026-12-04 验证记录

| 层级 | 状态 | 范围 |
| --- | --- | --- |
| 源码 | 离屏和 Cocoa 环境各通过 75 项全量用例 | 覆盖失效验收目录恢复、保留自定义目录、失败路径不落盘、模拟双击切换和命令行临时覆盖。[窗口测试](../JobsCodexAccountSwitcher/tests/test_ui.py/test_ui.py) · [进程与启动测试](../JobsCodexAccountSwitcher/tests/test_process_switch.py/test_process_switch.py) |
| MacOS 原生界面 | Cocoa 回归通过 | 使用临时登录文件测试双击入口、缺文件提示及确认后的文件替换。退出和启动使用测试替身。红色问号、两套主题和取消按钮见 2026-12-02 原生渲染验收 |
| 界面尺寸 | 已做 Qt 离屏检查 | 650 × 520 窗口下，10 种语言与 3 种主题共 30 种组合的两个选择器文案均完整显示 |
| MacOS 启动 | 已做原生临时应用验证 | 旧启动入口会转发区域设置变量。新入口清除这些变量，并保留系统与临时应用自身的中文偏好 |
| MacOS 成品 | 本机 arm64 构建、隔离窗口启动和本机旧偏好恢复通过 | 构建目录为 `dist/2026.12.04 22-33-34/`。隔离环境下从无关工作目录启动并验证原生窗口。本机正常启动时清除了失效目录设置，窗口恢复 `~/.codex`，双击目标账户可进入切换确认，点击「否」取消。App 签名与 DMG 完整性通过，只读挂载后核对了包内 App 的签名、可执行文件和 `Applications` 链接。DMG 的 SHA-256 为 `bf40b818b08322308a51eff518f1b8b3e5a279e60ee4b3a9e316d4d5bc55f5a1`。[App](../JobsCodexAccountSwitcher.app) · [DMG](../JobsCodexAccountSwitcher.dmg) · [构建入口](../README.md#development) |
| 实际浏览器和 Codex | 待核验 | 本轮在切换确认框取消，保留运行中的会话。真实授权、双账户切换和 Codex 桌面语言待实机验收 |
| [**Windows**](https://www.microsoft.com/windows) 成品 | 待在目标系统核验 | EXE 构建、交互和授权 |

<a id="🔚" href="#前言" style="font-size:17px; color:green; font-weight:bold;">我是有底线的➤点我回到首页</a>
