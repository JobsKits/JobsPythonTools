# Jobs Screen Capture

![Language Python](https://img.shields.io/badge/language-Python-0f766e) ![Type Desktop Tool](https://img.shields.io/badge/type-Desktop%20Tool-475569)

![Jobs出品，必属精品](https://picsum.photos/1500/400)

<!-- jobs-toc:start -->
<!-- jobs-toc:source {"v":2,"token":"[toc]"} -->
<details>
<summary>📚 目录（点击展开 / 收起）</summary>

- [🔥 前言](#%E5%89%8D%E8%A8%80)
- [一、成品与打包](#package)
- [二、源码运行](#run)
- [三、快捷键与录屏](#shortcuts)
- [四、截图与贴图](#capture-and-pins)

</details>
<!-- jobs-toc:end -->

---

## 🔥 <span id="前言">前言</span>

> 当前总行数：50（有效行，不计空行、以 # 开头的行和代码围栏行，代码正文计入）

Jobs Screen Capture 是一款用 Python 编写的 MacOS／WindowsOS 托盘工具。它提供日常截图、贴图和框选录制，录制时可选择是否保存系统声音。

## 一、<span id="package">成品与打包</span> <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a>

| 平台 | 本机打包入口 | 构建后第一层入口 |
| --- | --- | --- |
| MacOS | [【MacOS】📦生成dmg.command](./【MacOS】📦生成dmg.command/【MacOS】📦生成dmg.command) | `JobsScreenCapture.app`、`JobsScreenCapture.dmg` |
| WindowsOS | [【Windows】📦生成exe.bat](./【Windows】📦生成exe.bat/【Windows】📦生成exe.bat) | `JobsScreenCapture.exe.lnk`、`JobsScreenCapture.zip.lnk` |

- 双击第一层的 APP 或 EXE 快捷方式运行。使用 DMG 安装时，把 APP 拖入「应用程序」。分发 Windows ZIP 时将整个目录解压，保持 EXE 和 `_internal` 同目录。成品自带运行时和依赖。
- 两端在各自系统上打包。真实产物统一放在 `dist/YYYY.MM.DD HH-mm-ss/`，第一层仅放指向当次成品的入口。构建时先确认清理本工具旧产物，成功后打开本次目录并启动成品。
- MacOS 第一次使用时，在「系统设置 → 隐私与安全性 → 屏幕与系统音频录制」允许 `JobsScreenCapture`，然后退出并重开 APP。
- 若替换 APP 后开关已打开却仍然触发原生授权提示，可先退出 JobsScreenCapture，再在该页面移除旧的 `JobsScreenCapture.app` 条目。打开当前 APP 并按截图快捷键，按新提示授权后退出并重新打开。临时签名会随重新构建变化。希望多次打包沿用同一身份时，可按 [MacOS 签名说明](./【MacOS】📦生成dmg.command/README.md#codesigning) 指定自己的签名证书。[Apple 的屏幕与系统音频授权说明](https://support.apple.com/zh-cn/guide/mac-help/mchld6aa7d23/mac)

## 二、<span id="run">源码运行</span> <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a>

**界面预览**　截图编辑器打开了 Token 监控窗口的示例截图。

| macOS · JobsScreenCapture | Windows · JobsScreenCapture |
| :---: | :---: |
| [![macOS · JobsScreenCapture](../官网/Screenshots/macOS/JobsScreenCapture.png)](../官网/Screenshots/macOS/JobsScreenCapture.png) | [![Windows · JobsScreenCapture](../官网/Screenshots/Windows/JobsScreenCapture.png)](../官网/Screenshots/Windows/JobsScreenCapture.png) |

源码运行需要 Python 3.11 至 3.14。以下命令从本 README 所在目录执行。安装命令只写入本工具自己的虚拟环境。

**MacOS**

```zsh
cd JobsScreenCapture
python3.13 -m venv .venv
./.venv/bin/python -m pip install -e .
./.venv/bin/python -m jobs_screen_capture
```

当前 MacOS 工作区已经准备好 `.venv`，可直接执行最后一条命令。如果系统首次提示屏幕录制权限，在「系统设置 → 隐私与安全性 → 屏幕与系统音频录制」允许启动程序的应用，然后重新启动工具。

**WindowsOS**

```powershell
Set-Location JobsScreenCapture
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m jobs_screen_capture
```

启动后在 MacOS 菜单栏或 WindowsOS 通知区域找工具图标。再次启动会把操作交给当前实例。模块命令可加 `screenshot` 或 `record` 直接进入相应流程。

## 三、<span id="shortcuts">快捷键与录屏</span> <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a>

| 功能 | MacOS | WindowsOS |
| --- | --- | --- |
| 截图 | `Control+Command+A` | `Ctrl+Alt+A` |
| 录制（带声音） | `Control+Command+S` | `Ctrl+Alt+S` |
| 从剪贴板贴图 | `Control+Command+D` | `Ctrl+Alt+D` |
| 停止录屏并保存 | `Esc` | `Esc` |

若 Snipaste 仍在运行并占用截图快捷键，可退出 Snipaste 后再启动本程序，或者从托盘选「快捷键设置」改键。截图和录屏也可通过托盘菜单触发。

- 两组快捷键都打开同一个选区。拖动后按 `Enter`、双击选区或点击「下一步」，再选择「截图」「录制（带声音）」或「录制（不带声音）」。两个快捷键只决定弹窗的默认选项，仍可改选。按 `Esc` 或点击「取消」可退出。
- 选择任一录制方式后询问保存位置。直接按 `Enter` 使用系统桌面，也可输入已有目录的绝对路径或点击「浏览」。
- 选区所在屏幕中央显示 `3 → 2 → 1`。每个数字和外圈从小到大，逐渐出现并淡出。倒计时结束后开始采集，托盘图标变为红点。
- 录制期间可切到其它应用操作。按 `Esc` 或使用托盘「停止录屏并保存」，等 MP4 封装完成后打开 Finder 或文件资源管理器中的保存目录。倒计时期间按 `Esc` 取消。
- 两种录制都保存 H.264 MP4。带声音时写入系统播放声音的 AAC 音轨，MacOS 13 及以上使用 ScreenCaptureKit，WindowsOS 使用默认播放设备的 WASAPI 回环。静音录制只产生视频轨。
- 菜单栏或托盘可打开「快捷键设置」和「语言」。默认简体中文，可切换到繁体中文、藏文、英文、日文、法文、西班牙文、德文、俄文、韩文或跟随系统，应用会记住选择。

## 四、<span id="capture-and-pins">截图与贴图</span> <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a>

- 可拖选区域或点击自动识别的窗口。方向键微调，`Shift` 加方向键调整边界，`A` 选中光标所在显示器，`C` 复制光标像素的颜色值，`Esc` 取消。
- 选择「截图」进入编辑器，可直接复制，或用矩形、椭圆、直线、箭头、画笔、高亮、文字、马赛克、模糊和擦除标注，支持撤销和重做。截图成功保存后会自动关闭编辑工具栏，取消保存时可继续编辑。
- 可将剪贴板里的图片、图片文件、文字和颜色值贴到桌面。贴图可拖动、缩放、旋转、翻转、调透明度、取色、设鼠标穿透、隐藏、分组和再次编辑。从剪贴板贴入 GIF 文件可播放、调速与单步查看。
- 截图历史保留本次会话最近 20 条。用托盘「屏幕贴图 → 退出时保留贴图」可以启用贴图恢复。启用后，正常退出会将贴图备份到本应用数据目录，取消勾选会清除备份。

当前版本的功能清单、Snipaste 差异和平台验证范围见 [功能资产盘点](./.项目相关报告/功能资产盘点.md)。[Snipaste 官方功能说明](https://www.snipaste.com/)

<a id="🔚" href="#前言" style="font-size:17px; color:green; font-weight:bold;">我是有底线的➤点我回到首页</a>
