# `【Windows】📦生成exe.bat`

![Jobs出品，必属精品](https://picsum.photos/1500/400)

<!-- jobs-toc:start -->
<!-- jobs-toc:source {"v":2,"token":"[toc]"} -->
<details>
<summary>📚 目录（点击展开 / 收起）</summary>

- [🔥 前言](#%E5%89%8D%E8%A8%80)
- [一、启动与依赖](#windows-build)
- [二、产物与日志](#windows-artifacts)

</details>
<!-- jobs-toc:end -->

---

## 🔥 <span id="前言">前言</span>

> 当前总行数：15（有效行，不计空行、以 # 开头的行和代码围栏行，代码正文计入）

JobsScreenCapture 的 WindowsOS 本机打包入口，生成可独立运行的 EXE 和随附运行文件的 ZIP。[工具说明](../README.md)

## 一、<span id="windows-build">启动与依赖</span> <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a>

在 WindowsOS 上双击同目录的 BAT，或从本 README 所在目录执行以下命令。

```bat
".\【Windows】📦生成exe.bat"
```

- 可用的 64 位 Python 3.11 至 3.14 会直接复用。缺少兼容解释器时，入口先说明安装范围，按回车才从 WinGet 的 `winget` 源为当前用户安装 Python 3.13。输入任意内容或按 `Ctrl+C` 取消。安装后重新检查解释器，再进入构建器。[WinGet 安装说明](https://learn.microsoft.com/windows/package-manager/winget/install)
- 内层构建器确认本次构建，缺少 Python 包时会提示下载。健康依赖直接复用。首次准备 Python 需要 Windows PowerShell 和 WinGet。
- BAT 保持原控制台代码页。支持的交互终端会使用同仓的控制台配色保护，退出时恢复原值。配色子进程使用进程级 `RemoteSigned` 运行随脚本内嵌的本地助手，适用现有管理员策略。配色能力不可用时使用纯文本。
- 加 `--help` 仅显示用法。入口路径从 BAT 所在位置解析，移动或改名时保留工具内部目录结构。

## 二、<span id="windows-artifacts">产物与日志</span> <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a>

- 构建确认后清理本工具外层 `dist` 中的旧构建产物。新 EXE、运行库和 ZIP 写入同一个 `dist/YYYY.MM.DD HH-mm-ss/`。
- 成功后，构建器更新工具外层的 EXE 和 ZIP 快捷方式，再打开本次产物目录并启动新 EXE。分发时复制完整 ZIP 或完整程序目录。
- 构建器会显示本次日志路径。缺少环境、取消或构建失败时，终端返回实际状态。WindowsOS 原生打包和成品运行需要在目标机验证。

<a id="🔚" href="#前言" style="font-size:17px; color:green; font-weight:bold;">我是有底线的➤点我回到首页</a>
