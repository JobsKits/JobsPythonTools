# ChatGPT（原CodeX）账户切换工具资产盘点

![Jobs出品，必属精品](https://picsum.photos/1500/400)

---

## 🔥 <font id=前言>前言</font>

> 当前总行数：59（有效行，不计空行、以 # 开头的行和代码围栏行，代码正文计入）

盘点更新于 2026-12-23。功能范围为 [**Codex**](https://openai.com/codex) 账户管理、授权和桌面启动。操作与构建入口见[项目 README](../README.md)，验证状态见[本轮验证](#current-verification)。

应用显示名为“ChatGPT（原CodeX）账户切换工具”。[构建器](../JobsCodexAccountSwitcher/scripts/build.py/build.py)写入并校验应用包名称和显示名，保留原文件名、Bundle ID、偏好与账户库路径。

## 一、<span id="asset-inventory">功能与数据</span> <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a>

| 入口 | 行为与本轮差异 | 默认值与持久化 | 生命周期 | 源码 |
| --- | --- | --- | --- | --- |
| macOS 原生窗框 | 红键关闭、黄键最小化、绿键全屏或缩放。首次挂载玻璃材质时隐藏空标题控件，避免它拦截按钮点击 | 保留面板内标题、原生按钮和既有主题偏好，无新增设置 | 切换主题和调整尺寸后继续隐藏空标题。切换账户时拒绝关闭，授权中关闭须确认取消 | [原生材质](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/backdrop.py) · [关闭保护](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/app.py) |
| 窗口与数据目录 | 简体中文面板、无障碍标题与启动帮助使用新名称。[**MacOS**](https://www.apple.com/macos/) 窗口顶部移除旧品牌标题。清除已失效的打包验收目录，保留用户自定义目录 | 优先使用已保存的目录，其次是 `CODEX_HOME`，最后是用户 `.codex`。`--codex-home` 仅在本次启动生效。目标应用优先恢复已选路径，否则自动发现 | 启动时获取单实例锁并加载设置。成功保存或切换并请求启动后才记住操作所用的目录 | [窗口](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/app.py) |
| 标题后蓝底白色问号 | 将原自述移入浮层，字号缩小两点、颜色弱化。保留双击切换、首次授权与事后核验说明，补充仅适用于通过 Google 账户网页登录的账户。授权和身份判断逻辑不变 | 默认隐藏，随语言和主题更新，不保存展开状态 | 悬停或 Tab 聚焦显示，移出、失焦、点击别处、Esc 或窗口失活收起。长标题与窄窗口下两个选择器一起移至第二行 | [HelpButton 和布局](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/app.py)、[十语目录](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/localization.py) |
| 是 / 否确认 | 「否」蓝底白字，「是」红底白字，按操作角色着色。各主题保留悬停、按下与焦点反馈 | 默认「否」，不记录用户确认 | 每次请求重新确认，Esc 取消，只有「是」返回同意 | [Window.message](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/app.py)、[style_confirmation](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/appearance.py) |
| 打开 / 解锁与空态重载 | 免口令库自动打开。加密库交互输入原口令，失败会提示。已打开时重新显示列表及缓存标记，并反馈结果 | 保护默认关闭，兼容旧加密库。账户保存于应用数据目录的 `accounts.enc` | 库解锁后保留在当前窗口，进程退出后加密库需重新解锁 | [窗口](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/app.py)、[账户库](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/core.py) |
| 添加账户 / 取消授权 | 浏览器授权期间提供取消。关闭浏览器后，可回工具取消并重试。等待超过 5 分钟自动结束本轮 | CLI 路径保存为用户设置，授权使用临时 `CODEX_HOME`。只有授权成功才保存账户 | 完成、取消、失败或超时后清理临时授权目录，并按账户选择状态恢复操作 | [授权入口](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/app.py) |
| 保存当前登录账户 | 读取所选数据目录的文件登录态，同一身份更新最新缓存，备注冲突会提示。运行中的 Codex、CLI 或 IDE 后端会阻止写入 | 登录态存入账户库，口令保护按当前库设置。写入失败时恢复内存账户数据 | 完整退出桌面和相关后端后保存 | [文件切换](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/core.py)、[进程检查](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/platforms.py) |
| 删除选中账户的本地保存 | 只有选中有效账户且当前允许操作时可点。用户确认后删除对应的本地保存 | 默认无选中项。删除结果写回账户库 | 列表选择变化和授权结束后重新计算启用状态 | [列表与操作](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/app.py) |
| 双击 / 右键切换账户并启动 Codex | 预检缺少 `auth.json` 时提示核对目录。切换确认框左侧问号为红色。确认后关闭目标进程，保存现有账户最新缓存，切换到目标账户再打开桌面应用 | 默认聚焦「否」。切换依赖 `file` 凭据存储，更新账户库和所选数据目录的 `auth.json` | 预检通过后显示确认框。点击「否」或按 Esc 取消。点击「是」后依次关闭、切换、重启。正在运行的其他客户端阻止登录文件替换 | [`Window.switch`、`Window.message`](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/app.py)、[文件切换](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/core.py) |
| 切换前的客户端检查 | 原流程先关闭桌面应用才发现其他客户端。现在先列出外部后端及 PID，按扩展路径识别 [**VS Code**](https://code.visualstudio.com/) 的 Codex 后端，MacOS 提示切到编辑器按 `⌘Q`。无法识别来源时显示进程名。其他客户端由用户退出 | 默认聚焦「取消」，Esc 取消。保留账户选择，不保存进程清单或退出许可 | 「重新检查」复核路径、缓存身份及进程，检查通过后显示切换确认。关闭前再扫描一次。仅在关闭前排除所选应用的进程，登录文件写入前仍检查全部客户端 | [`Window.recheck_clients`、`Window.switch`](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/app.py)、[`require_stopped`、`close_app`](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/platforms.py)、[十语提示](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/localization.py) |
| 账户行右键启动 Codex | 新增“启动 Codex”，直接打开所选桌面应用并使用当前登录。切换与直接启动共用系统启动路径。MacOS 启动时清除继承的区域设置变量，沿用系统及应用语言偏好 | 使用配置里的桌面应用路径 | 可用于切换后重新打开应用 | [右键菜单](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/app.py)、[启动实现](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/platforms.py) |
| 右键更改备注 / 刷新缓存状态 | 账户行支持备注和刷新，列表空白处可刷新。当前缓存标记来自所选数据目录 | 备注持久化到库。缓存标记按当前文件重算 | 确认改名后更新列表。刷新时重新读取当前缓存身份 | [右键菜单](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/app.py) |
| 主题与语言下拉 | 两个选择器共用一个列表，修复菜单盖住按钮和玻璃主题下黑底深色字。上沿固定在按钮底部，展开与收起各 120 毫秒。当前行蓝底白字，空间不足时可滚动。语言图标复用 JobsNetScoper 的八份本地国旗 | 默认收起。展开时定位到当前值，悬停与方向键只移动高亮。单击或按回车、空格确认后沿用原设置键 | 再次点击入口、点外部、Esc 或失焦时收起。切换入口只保留新列表。按钮重新排版时同步定位，窗口大小变化时收起 | [选择器和菜单](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/preferences.py)、[窗口](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/app.py)、[国旗与许可](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/flags/) |
| 右上角主题 | 跟随系统、白天、黑夜、液态玻璃。玻璃浅色为青蓝淡紫，深色为蓝靛紫。表单、列表、按钮与选择器采用圆角透光底，弹出说明保持实底 | 默认跟随系统，沿用 `QSettings` 的 `theme`，旧值 0～2 不变，玻璃为 3 | 切换与重启生效。跟随系统和玻璃实时响应系统明暗，固定明暗不变。切走时还原控件样式 | [主题与绘制](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/appearance.py)、[窗口](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/app.py) |
| 玻璃材质与降级 | MacOS 使用原生毛玻璃，系统提供 `NSGlassEffectView` 时叠加玻璃层。Windows 11 从 build 22621 起尝试 DWM 窗口材质，内容区在不透明基底上绘制 | 减少透明度或高对比度时退回实色。无可用原生材质时保留 Qt 绘制 | 仅在玻璃模式下定时检查辅助设置，退出该主题时停止检查。材质变化不重建账户窗口 | [平台材质](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/backdrop.py) |
| 右上角语言 | 简体中文、繁体中文、藏文、英语、日语、法语、西班牙语、德语、俄语和韩语 | 默认简体中文，选择存入 `QSettings` 的 `language` | 界面文本随选择更新，重启恢复 | [语言](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/localization.py)、[窗口](../JobsCodexAccountSwitcher/src/jobs_codex_account_switcher/app.py) |

## 二、<span id="current-verification">本轮验证</span> <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a>

| 2026-12-23 标题栏 | 状态 | 验证范围 |
| --- | --- | --- |
| 原因和回归 | 修复前 9 处均被空标题文本框挡住，修复后 9 处均命中对应按钮 | [窗口测试](../JobsCodexAccountSwitcher/tests/test_ui.py/test_ui.py)在 macOS 27.3.1 上检查玻璃启动、切到白天、再切回玻璃，窗口依次为 820 × 610、650 × 520、960 × 680。每次从原生窗框对三个按钮中心执行 `hitTest:` |
| 成品交互 | 红键正常退出，黄键最小化并恢复，绿键全屏和缩放通过 | 按 `impeccable` 检查窗口状态与玻璃外观，保留系统控件。通过系统辅助功能操作原生按钮，确认进程退出码为 0、收到最小化与恢复通知、全屏截图宽度为 3420 像素、缩放前后宽度由 1640 变为 3316 再还原。系统共享提示会覆盖按钮，未完成打包版鼠标坐标点击 |
| 源码测试 | Cocoa 界面 25 项通过。设置 `PIP_NO_INDEX=1` 后全套 Cocoa 88 项通过，离屏 87 项通过、跳过 1 项原生窗框测试 | 默认环境有两项[构建测试](../JobsCodexAccountSwitcher/tests/test_build_safety.py/test_build_safety.py)的模拟进程缺少 `stdout`，在原提交 `1488ec9` 同样复现。本次未修改构建器 |
| macOS 交付 | 本机 arm64，版本 `0.2.0`。签名校验、镜像校验和只读挂载比对通过 | [构建器](../JobsCodexAccountSwitcher/scripts/build.py/build.py)生成 `dist/2026.12.23 12-39-26/`。[App](../JobsCodexAccountSwitcher.app)、安装版、移动到含中文和空格路径的副本与 [DMG](../JobsCodexAccountSwitcher.dmg) 内应用的 364 个文件和链接一致。镜像 SHA-256 为 `23606a7a7d2ac1c713fb656fde17c4c59badcfad71682aabb9c8e0d3b7e7d40e` |
| 验收边界 | 仅修改 macOS 材质实现 | 使用临时账户库从无关目录启动。测试副本退出后系统曾按默认配置重新启动，确认空闲后关闭。未进行真实授权、切换账户或重启 ChatGPT。Windows 材质与关闭逻辑未改，未在 Windows 实机验收 |

### 2026-12-15 12-45-16 验证记录

| 2026-12-15 下拉修复 | 状态 | 验证范围 |
| --- | --- | --- |
| 源码 | Qt 离屏与 MacOS Cocoa 各通过 87 项测试 | [窗口测试](../JobsCodexAccountSwitcher/tests/test_ui.py/test_ui.py)检查菜单锚点、展开与收起中间帧、蓝底白字像素、十语图标、键盘与点击确认、Esc 和点击外部取消。使用动画时间点取样，避免固定等待造成误报 |
| 缩放与布局 | 离屏专项检查 320 次通过 | 650 × 520 窗口，1 倍和 2 倍缩放，13 和 17 点字号，四主题、十语和两个入口交叉验证。包含 40 次列表可滚动的情况，验证末项可达及取消后偏好不变 |
| MacOS 成品 | arm64 打包、签名、只读挂载与安装比对通过 | [构建器](../JobsCodexAccountSwitcher/scripts/build.py/build.py)生成 `dist/2026.12.15 12-45-16/`。隔离账户库实点两个选择器，确认玻璃主题高亮、下沿定位、互切与国旗显示。[App](../JobsCodexAccountSwitcher.app)、本机安装版与 [DMG](../JobsCodexAccountSwitcher.dmg) 内应用逐文件一致，安装版启动帮助通过。DMG 的 SHA-256 为 `5067e01702324281c0b408e02524ff417d6ccc277f1b12692b8ff88dd9df5b2a` |
| 待核 | Windows 构建与实机、多显示器跨屏、真实账户授权和切换 | 本次使用临时数据目录，未退出真实桌面客户端或替换真实登录文件 |

### 2.1、2026-12-15 11-48-25 验证记录 <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a>

| 2026-12-15 | 状态 | 验证范围 |
| --- | --- | --- |
| 源码 | Qt 离屏和 MacOS Cocoa 各通过 86 项测试 | [窗口测试](../JobsCodexAccountSwitcher/tests/test_ui.py/test_ui.py)覆盖十语标题与说明、移出及跳过移出事件、四主题下按真实像素检查确认按钮底色、Esc、重启、玻璃与白天背景区别和切回白天的还原。辅助功能设置变化使用测试替身 |
| 视觉与交互 | 源码原生窗口与打包成品分开核验 | 源码窗口检查 820 × 610 与 650 × 520，使用临时示例账户对照白天、明暗玻璃、选中项。应用内模拟明暗变化，检查四种模式。成品使用隔离账户库与临时数据目录，核对程序名、菜单栏、玻璃主题恢复、问号说明弹出和跨控件收起 |
| MacOS 成品 | arm64 打包、签名、安装与内容比对通过 | 使用项目虚拟环境和[构建器](../JobsCodexAccountSwitcher/scripts/build.py/build.py)生成 `dist/2026.12.15 11-48-25/`。[App](../JobsCodexAccountSwitcher.app) 与本机安装版逐文件一致，安装版从无关目录执行启动帮助通过。[DMG](../JobsCodexAccountSwitcher.dmg) 经完整性校验与只读挂载，核对包内 App 签名、文件及 Applications 链接。SHA-256 为 `7d78169cb9807a6720a973ff53133969e79f6dac336201108c34d1e57c9fc311` |
| 待核 | Windows 原生材质、构建与实机交互，真实账户授权与切换 | 未更改系统辅助功能开关，未退出真实桌面客户端或替换真实登录文件 |

### 2.2、2026-12-13 验证记录 <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a>

| 2026-12-13 | 状态 | 验证范围 |
| --- | --- | --- |
| 源码 | Qt 离屏及 MacOS Cocoa 环境各通过 81 项测试 | [进程测试](../JobsCodexAccountSwitcher/tests/test_process_switch.py/test_process_switch.py)覆盖同名外部进程、双端扩展路径、进程检查失败、确认期间新增占用。[窗口测试](../JobsCodexAccountSwitcher/tests/test_ui.py/test_ui.py)覆盖取消、保留选择、占用消失后重新检查、确认并切换临时文件。桌面退出和启动使用测试替身 |
| 界面 | 原生窗口检查通过 | 十种语言的提示框在白天和黑夜主题下均位于可用屏幕内。检查了简中、英文和藏文渲染。简中和英文验证了取消默认焦点与 Esc |
| MacOS 成品 | arm64 构建并更新本机应用，安装副本与产物逐文件比对一致 | 使用工程虚拟环境和 [构建器](../JobsCodexAccountSwitcher/scripts/build.py/build.py) 生成 `dist/2026.12.13 11-14-42/`。[App](../JobsCodexAccountSwitcher.app) 本地签名校验通过。[DMG](../JobsCodexAccountSwitcher.dmg) 完整性、只读挂载、包内签名、主程序及 Applications 链接通过核对。DMG 的 SHA-256 为 `de4ad5f40e4f48c166e917a03026b8b7b9149d2960c00236845bd02493156438` |
| 本机占用 | 项目成品和安装版均实测 | 临时账户库和虚拟登录文件配合本机真实 VS Code 扩展。双击目标，提示与实际进程一致，复查仍有占用时保持拦截。取消后保留选择，ChatGPT 和编辑器后端仍运行，测试账户库及登录文件校验值不变 |
| 待核验 | 真实授权与 Windows 原生运行 | 未关闭真实客户端，未切换真实账户。真实双账户授权、重启后的桌面账户及语言、Windows EXE 构建与实机交互仍待核验 |

### 2.3、2026-12-04 验证记录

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
