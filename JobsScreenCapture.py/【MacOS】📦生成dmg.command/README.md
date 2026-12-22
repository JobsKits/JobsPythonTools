# `【MacOS】📦生成dmg.command`

![Jobs出品，必属精品](https://picsum.photos/1500/400)

<!-- jobs-toc:start -->
<!-- jobs-toc:source {"v":2,"token":"[toc]"} -->
<details>
<summary>📚 目录（点击展开 / 收起）</summary>

- [🔥 前言](#%E5%89%8D%E8%A8%80)
- [一、运行与依赖](#run)
- [二、输出与启动](#artifacts)
- [三、代码签名与录屏授权](#codesigning)

</details>
<!-- jobs-toc:end -->

---

## 🔥 <span id="前言">前言</span>

> 当前总行数：18（有效行，不计空行、以 # 开头的行和代码围栏行，代码正文计入）

在 MacOS 本机生成 Jobs Screen Capture 的 APP 和 DMG。使用方式和录屏权限见 [工具说明](../README.md)。

## 一、<span id="run">运行与依赖</span> <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a>

双击同名脚本，或从本说明所在目录运行。

```zsh
./【MacOS】📦生成dmg.command
```

- 入口从自身位置定位内层工程，复用当前架构的兼容 Python。完整工具目录可以挪动，打包时以当前机器架构为准。
- 缺少兼容 Python 时，回车确认经 Homebrew 准备 Python 3.13，任意非空输入或 `Ctrl+C` 停止。全新环境需要 Homebrew 时，会显示本机系统目录和用户目录两种安装位置。环境准备日志记录在运行时显示的系统临时目录。
- 内层构建器独立展示构建范围和确认提示。打包依赖缺失时，经确认后在本项目环境中安装。使用 `--help` 可在没有 Python 时查看入口用法。

## 二、<span id="artifacts">输出与启动</span> <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a>

- 构建开始前会清理本工具固定的 `dist` 旧产物。APP 和 DMG 输出到同一个 `dist/YYYY.MM.DD HH-mm-ss/` 目录。
- 验证成功后，在工具第一层更新 APP 和 DMG 的相对快捷入口，打开本次产物目录并启动 APP。
- 实际构建日志路径由内层输出。环境准备或打包失败时按终端诊断排查。WindowsOS 产物由 [WindowsOS 本机打包入口](../【Windows】📦生成exe.bat/README.md) 生成。

## 三、<span id="codesigning">代码签名与录屏授权</span> <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a>

默认临时签名会随每次编译变化。若已在钥匙串准备签名身份，可先运行 `security find-identity -v -p codesigning` 查看，再在启动打包脚本时显式指定同一个有效身份。

```zsh
JOBS_SCREEN_CAPTURE_MAC_SIGNING_IDENTITY='证书指纹或唯一全名' ./【MacOS】📦生成dmg.command
```

本机开发可使用 `Apple Development`。首次改用证书签名时，按照系统提示为这个成品授权。以后重建时沿用同一身份与应用 Bundle ID。[Apple 关于签名标识与版本更新的说明](https://developer.apple.com/documentation/technotes/tn3127-inside-code-signing-requirements/)

Homebrew 下载按当前公网出口选源。仅中国大陆出口优先测试清华和中科大镜像。境外和地区未知时只测官方线路，低速或失败重试也不访问大陆镜像。跳过更新且无需下载时不探测。保留用户显式源，不改全局配置。 交互终端的退出码零绿、非零红，日志为纯文本。

<a id="🔚" href="#前言" style="font-size:17px; color:green; font-weight:bold;">我是有底线的➤点我回到首页</a>
