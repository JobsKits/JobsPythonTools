# JobsPythonTools · 官网

![Jobs出品，必属精品](https://picsum.photos/1500/400)

<!-- jobs-toc:start -->
<!-- jobs-toc:source {"v":2,"token":"[toc]"} -->
<details>
<summary>📚 目录（点击展开 / 收起）</summary>

- [🔥 前言](#%E5%89%8D%E8%A8%80)
- [一、从源码到网站](#publish)
- [二、在本机预览](#preview)
- [三、双端界面对照](#%E5%8F%8C%E7%AB%AF%E7%95%8C%E9%9D%A2%E5%AF%B9%E7%85%A7)

</details>
<!-- jobs-toc:end -->

---

## 🔥 <span id="前言">前言</span>

> 当前总行数：60（有效行，不计空行、以 # 开头的行和代码围栏行，代码正文计入）

[访问官网](https://jobskits.github.io/JobsPythonTools/) · [产品说明](../README.md) · [查看发布进度](https://github.com/JobsKits/JobsPythonTools/actions/workflows/website-pages.yml)

要在局域网传文件、模拟接口，还是查看哪款应用在占用网络？每个工具都有独立入口和使用说明。

## 一、<span id="publish">从源码到网站</span> <a href="#前言">🔼</a> <a href="#🔚">🔽</a>

1. 在仓库 Settings → Pages 选择 GitHub Actions。只有推送到该仓库的 `main` 分支才自动发布。
2. 在 `官网/` 更新正文和目录链接。页面使用相对资源路径。添加静态文件时同时登记[属性](../.gitattributes)中的 `jobs-pages` 和[导出清单](../.github/Pages/Build.mjs)。Markdown 自述沿用仓库的 `jobs-markdown-toc` 过滤器，整文件暂存时处理目录，正文与清单不进入站点。
3. 推送 `main` 后，[工作流](../.github/workflows/website-pages.yml)从该次提交读取已登记的普通文件。先验收再发布，文件缺失、为空、仍是 LFS 指针或变为链接时构建失败。仅部署步骤有 Pages 写入权限。也可以在 Actions 选 `main` 手动运行。
4. 打开部署记录的站点地址，核对首页、搜索、版本或工具入口。桌面和窄屏分别切换语言，核对顶栏和正文分组同名同序，逐个点击并刷新确认标题可见。项目有子仓时，更新导航内容后再推送本仓。站点不读取本机工具配置。

## 二、<span id="preview">在本机预览</span> <a href="#前言">🔼</a> <a href="#🔚">🔽</a>

顶栏依次直达[功能目录](./index.html#tools)、[界面对照](./index.html#screenshots)、[运行一个独立工具](./index.html#guide)。[页面脚本](./app.js)在加载和切换语言后按正文标题同步导航，窄屏下链接另起一行。若筛选结果不含截图，从顶栏进入界面对照会恢复全部工具。在[首页](./index.html)选择分类、输入关键词或按 `/` 搜索。卡片直达 GitHub 仓库或对应项目目录，下载入口保留 Releases。顶栏主题默认跟随系统，也可固定为白天或黑夜。浏览器保存主题和语言偏好，无法识别的旧主题按跟随系统处理。

切换分类，工具箱会抬起对应的工具，提示当前选中的用途。本地和在线访问都可拖动模型，或用左右键旋转、Home 复位。设备无法使用 WebGL 2 时显示静态预览。

顶栏始终可见。向下阅读时，当前组名停在顶栏下方，读完该组后随内容移出。右下角的箭头可立即跳到页首或页尾。到达一端时只显示另一个方向，整页可见时隐藏两键。[样式](./style.css)和[页面脚本](./app.js)按顶栏实际高度定位，滚动状态不写入浏览器存储。

在本地 Chrome 用 320 至 1440 像素宽度、键盘和模拟触控核对分组与首尾跳转。按 `frontend-design` 和 `impeccable` 复查截图，窄屏仅固定组名，给正文留出阅读空间。真机与线上版本需分别验证。

双击 [index.html](./index.html) 即可离线操作。也可在 Git 仓库根执行以下命令，再打开 [本机预览](http://127.0.0.1:8765/)。按 `Ctrl+C` 停止。

```shell
python3 -m http.server 8765 --bind 127.0.0.1 --directory "官网"
```

使用 [**Three.js**](https://threejs.org/) 0.180.0，模块和圆角几何体随站点本地提供，保留 [MIT 许可](./Vendor/LICENSE)。[页面交互](./app.js)与[三维场景](./Scene.js)分离。预览图取自本场景。修改场景后，在本目录执行以下命令并将 [离线脚本](./Scene.runtime.js) 一起提交。浏览器直接加载同一份普通脚本。

```shell
npm exec --yes --package=esbuild@0.28.2 -- esbuild Scene.js --bundle --alias:three=./Vendor/three.module.min.js --format=iife --target=es2020 --minify --legal-comments=inline --outfile=Scene.runtime.js
```

## 三、<span id="双端界面对照">双端界面对照</span> <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a>

[双端界面对照](./index.html#screenshots)与功能目录共用分类和搜索条件。展开工具名查看两个平台的窗口，点击截图打开原图。官网与各项目说明共用 [Screenshots](./Screenshots/) 里的图片。

<details>
<summary>查看 12 款工具的 macOS 与 Windows 界面</summary>

左侧为 macOS，右侧为 Windows 11 虚拟机。两端使用同一组演示数据，在隔离环境中运行源码并截取窗口。点击图片可查看原图。成品打包、系统权限和完整操作流程的验证范围见各工具说明。

| macOS · LANFileServer | Windows · LANFileServer |
| :---: | :---: |
| [![macOS · LANFileServer](./Screenshots/macOS/LANFileServer.png)](./Screenshots/macOS/LANFileServer.png) | [![Windows · LANFileServer](./Screenshots/Windows/LANFileServer.png)](./Screenshots/Windows/LANFileServer.png) |

| macOS · JobsMockTool | Windows · JobsMockTool |
| :---: | :---: |
| [![macOS · JobsMockTool](./Screenshots/macOS/JobsMockTool.png)](./Screenshots/macOS/JobsMockTool.png) | [![Windows · JobsMockTool](./Screenshots/Windows/JobsMockTool.png)](./Screenshots/Windows/JobsMockTool.png) |

| macOS · JobsRemoteHost | Windows · JobsRemoteHost |
| :---: | :---: |
| [![macOS · JobsRemoteHost](./Screenshots/macOS/JobsRemoteHost.png)](./Screenshots/macOS/JobsRemoteHost.png) | [![Windows · JobsRemoteHost](./Screenshots/Windows/JobsRemoteHost.png)](./Screenshots/Windows/JobsRemoteHost.png) |

| macOS · JobsHotspot | Windows · JobsHotspot |
| :---: | :---: |
| [![macOS · JobsHotspot](./Screenshots/macOS/JobsHotspot.png)](./Screenshots/macOS/JobsHotspot.png) | [![Windows · JobsHotspot](./Screenshots/Windows/JobsHotspot.png)](./Screenshots/Windows/JobsHotspot.png) |

| macOS · JobsSystemMonitor | Windows · JobsSystemMonitor |
| :---: | :---: |
| [![macOS · JobsSystemMonitor](./Screenshots/macOS/JobsSystemMonitor.png)](./Screenshots/macOS/JobsSystemMonitor.png) | [![Windows · JobsSystemMonitor](./Screenshots/Windows/JobsSystemMonitor.png)](./Screenshots/Windows/JobsSystemMonitor.png) |

| macOS · JobsAppTrafficMonitor | Windows · JobsAppTrafficMonitor |
| :---: | :---: |
| [![macOS · JobsAppTrafficMonitor](./Screenshots/macOS/JobsAppTrafficMonitor.png)](./Screenshots/macOS/JobsAppTrafficMonitor.png) | [![Windows · JobsAppTrafficMonitor](./Screenshots/Windows/JobsAppTrafficMonitor.png)](./Screenshots/Windows/JobsAppTrafficMonitor.png) |

| macOS · JobsNetScoper | Windows · JobsNetScoper |
| :---: | :---: |
| [![macOS · JobsNetScoper](./Screenshots/macOS/JobsNetScoper.png)](./Screenshots/macOS/JobsNetScoper.png) | [![Windows · JobsNetScoper](./Screenshots/Windows/JobsNetScoper.png)](./Screenshots/Windows/JobsNetScoper.png) |

| macOS · JobsScreenCapture | Windows · JobsScreenCapture |
| :---: | :---: |
| [![macOS · JobsScreenCapture](./Screenshots/macOS/JobsScreenCapture.png)](./Screenshots/macOS/JobsScreenCapture.png) | [![Windows · JobsScreenCapture](./Screenshots/Windows/JobsScreenCapture.png)](./Screenshots/Windows/JobsScreenCapture.png) |

| macOS · JobsSSHKeyMgr | Windows · JobsSSHKeyMgr |
| :---: | :---: |
| [![macOS · JobsSSHKeyMgr](./Screenshots/macOS/JobsSSHKeyMgr.png)](./Screenshots/macOS/JobsSSHKeyMgr.png) | [![Windows · JobsSSHKeyMgr](./Screenshots/Windows/JobsSSHKeyMgr.png)](./Screenshots/Windows/JobsSSHKeyMgr.png) |

| macOS · JobsReverseIPA | Windows · JobsReverseIPA |
| :---: | :---: |
| [![macOS · JobsReverseIPA](./Screenshots/macOS/JobsReverseIPA.png)](./Screenshots/macOS/JobsReverseIPA.png) | [![Windows · JobsReverseIPA](./Screenshots/Windows/JobsReverseIPA.png)](./Screenshots/Windows/JobsReverseIPA.png) |

| macOS · JobsCodexTokenMonitor | Windows · JobsCodexTokenMonitor |
| :---: | :---: |
| [![macOS · JobsCodexTokenMonitor](./Screenshots/macOS/JobsCodexTokenMonitor.png)](./Screenshots/macOS/JobsCodexTokenMonitor.png) | [![Windows · JobsCodexTokenMonitor](./Screenshots/Windows/JobsCodexTokenMonitor.png)](./Screenshots/Windows/JobsCodexTokenMonitor.png) |

| macOS · JobsCodexAccountSwitcher | Windows · JobsCodexAccountSwitcher |
| :---: | :---: |
| [![macOS · JobsCodexAccountSwitcher](./Screenshots/macOS/JobsCodexAccountSwitcher.png)](./Screenshots/macOS/JobsCodexAccountSwitcher.png) | [![Windows · JobsCodexAccountSwitcher](./Screenshots/Windows/JobsCodexAccountSwitcher.png)](./Screenshots/Windows/JobsCodexAccountSwitcher.png) |

</details>

<a id="🔚" href="#前言" style="font-size:17px; color:green; font-weight:bold;">我是有底线的➤点我回到首页</a>
