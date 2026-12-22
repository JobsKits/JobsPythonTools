# macOS 启动 / DMG 入口修复（2026-11-20）

## 🔥 <span id="前言">前言</span>

> 当前总行数：22（有效行，不计空行、以 # 开头的行和代码围栏行，代码正文计入）

这是 2.0.0 的路径修复记录。当前 2.0.2 继续保留环境体检与自动补齐，并增加多语言界面，升级需使用完整更新包；请参阅 [环境体检与修复](环境体检与修复.md) 与 [多语言更新](多语言与抓包修复.md)。

修复两份 `.command` 在源码完整时仍报“源码不完整”的错误。GUI 业务版本保持 2.0.0，本次修复发布标识为 macOS fix。

## 更新现有工程

把补丁中的两份真正的 `.command` 文件，分别复制进现有工程的同名文件夹，替换原文件：

- `【MacOS】📦生成dmg.command/【MacOS】📦生成dmg.command`
- `【MacOS】启动网络拓扑.command/【MacOS】启动网络拓扑.command`

随后重新双击生成 DMG 的脚本。首次进入构建时，按原有提示完成构建确认和依赖检查。单独运行 GUI 则使用启动网络拓扑的脚本。

本次替换范围是这两个入口脚本。已有源码改动、dist 产物、用户配置、设备标注与报告无需为修复此错误而替换。完整修订包也提供了相同修复、回归测试与说明。

## 根因

zsh 默认启用 FUNCTION_ARGZERO，进入 initialize_paths 函数后，$0 变为函数名 initialize_paths。旧代码在函数内使用 `${0:A:h}`，于是将调用者的工作目录当成脚本目录。从 Desktop 运行时，就在错误目录下寻找 bootstrap.py。此前 zsh -n 语法检查无法识别这种运行时错误。

修复后在脚本顶层提前记录入口文件：

```zsh
typeset -r JOBSNETSCOPE_ENTRY_FILE="${0:A}"
```

initialize_paths 内从记录的完整路径计算目录：

```zsh
SCRIPT_DIR="${JOBSNETSCOPE_ENTRY_FILE:h}"
JOBSNETSCOPE_ROOT="${SCRIPT_DIR:h}"
```

真正缺少文件时，报错列出实际入口、解析后的工程目录和具体缺失路径。

## 本次验证

- 使用真实 zsh 执行两份入口，包含 Desktop、工程根目录、入口目录、绝对/相对路径、中文、空格、emoji、符号链接、FUNCTION_ARGZERO 开/关。
- 11 项专项回归覆盖 30 次脚本实际执行；Python 调用使用只记录参数的替身，确认参数、PYTHONPATH 和退出码正确，无安装或真实构建。
- 从独立 Desktop 工作目录经修复后的 macOS GUI 启动脚本调用真实 Python / PySide6，真实窗口自检通过。
- 从独立 Desktop 工作目录经修复后的 DMG 脚本进入真实 Python 构建模块，--help 正常返回。
- 本次执行主机为 Linux + zsh；未将这些验证说成 macOS APP / DMG 真机构建成功。

证据：`docs/verification/macos-launcher-regression.txt`、`docs/verification/macos-command-gui-check.json`。既有 `unittest.txt` 是原版 205 项应用测试记录，新增入口回归单独记录。

官方说明：https://zsh.sourceforge.io/Doc/Release/Options.html#Functions
