# JobsNetScoper 2.1.0 Python 工程

## 🔥 <span id="前言">前言</span>

> 当前总行数：30（有效行，不计空行、以 # 开头的行和代码围栏行，代码正文计入）

原生 PySide6 GUI 网络拓扑程序。完整使用说明在上一层 `README.md`，统一入口是上一层 `JobsNetScoper.py`。

## 保留的语言与捕获行为

**界面预览**　网络拓扑演示，使用内置样例。

| macOS · JobsNetScoper | Windows · JobsNetScoper |
| :---: | :---: |
| [![macOS · JobsNetScoper](../../官网/Screenshots/macOS/JobsNetScoper.png)](../../官网/Screenshots/macOS/JobsNetScoper.png) | [![Windows · JobsNetScoper](../../官网/Screenshots/Windows/JobsNetScoper.png)](../../官网/Screenshots/Windows/JobsNetScoper.png) |

窗口右上角可选择简体中文、繁體中文、藏文、English、日本語、Français、Español、Deutsch、Русский、한국어，或“跟随系统”。默认跟随系统界面语言，未匹配时使用 English。选择立即生效并写入用户配置；切换时保留后台任务、当前报告、节点与视图布局、未保存的设备编辑和日志缓冲。

GUI 的网络发现与捕获由 `gui.service` 执行，经 QThread 信号更新窗口，后台不直接操作控件。`gui.preferences` 负责语言、主题、设备标注和原子配置；`gui.i18n` 从 `assets/locales/` 读取离线 UTF-8 目录；`gui.graph` 使用 QGraphicsView 与内置 SVG；`gui.log_panel` 是可滚动、可筛选的只读终端。原 `system / passive / topology / report` 模块仍可被 CLI 使用。

翻译仅作用于应用界面和程序生成的说明。真实主机名、用户名称、IP / MAC 与原始发现证据保持原样。PNG / SVG 拓扑导出采用当前界面语言；JSON 与保存的原始日志保留源数据和原始消息。CLI、启动器和环境修复输出沿用各自的原始文本。

实时捕获适配 Scapy 2.8：`AsyncSniffer` 构造器不再接收 `timeout`；时长由单调时钟和有界 `join()` 控制，结束时使用 `stop(join=False)` 唤醒空闲捕获并等待退出。到时结束与用户取消分别记录；参数 / API 异常保留原始原因，明确的权限错误才追加权限建议。离线 PCAP 仍逐包读取，不要求实时捕获权限。

2.0.1 的环境体检和自动补齐继续保留：用最终选定的解释器检查 Qt、Scapy 和真实 SVG 渲染，不用 Python 3.15 运行 PySide6 6.10.3；环境检查失败或取消构建时保留已有产物。升级应使用完整 2.0.4 包。

内置 `src/netscope/assets/fonts/NotoSerifTibetan-Regular.ttf` 为未修改的 **Noto Serif Tibetan Regular 2.001**，版权为 **2018 Google LLC**，采用 **SIL Open Font License 1.1**。字体许可位于 `src/netscope/assets/fonts/OFL-NotoSerifTibetan.txt`，完整交付包还包含顶层 `LICENSES/OFL-NotoSerifTibetan.txt`。源码与原创 SVG 的 MIT 许可不改变该字体许可。详细说明见上一层 [多语言与抓包修复](../docs/多语言与抓包修复.md) 和 [第三方声明](../THIRD_PARTY_NOTICES.md)。

## 验证命令

单元与回归测试入口：

```bash
PYTHONPATH=src QT_QPA_PLATFORM=offscreen python3 -m unittest discover -s tests -v
```

GUI 冒烟与真实截图（不访问网络）：

```bash
PYTHONPATH=src python3 -m netscope gui --demo --screenshot gui.png --self-test gui.json --quit-after 1
```

`--self-test` 使用临时配置与输出目录，JSON 的 `ok: true` 表示窗口、演示图、日志、任务完成与导出可用等检查通过。无显示环境可以设置 `QT_QPA_PLATFORM=offscreen`；这不是目标系统上的交互实机测试替代品。

上述命令是复验入口，不表示本文件声称全部测试已通过。实际执行结果与未验证范围见上一层 [验证与交付](../docs/验证与交付.md)；本包没有 Windows / macOS 实机验证记录。

## 2.0.3

2.0.3 加入真实网络即时预览、可返回的演示视图、有依据的设备类型识别、macOS BPF 权限预检与用户授权修复、双指捏合、标志动画和指向控件的提示气泡。详见交付根目录 `docs/2.0.3更新说明.md`。

## 2.0.4

右上角18px字号；图标悬停顺时针旋转；触控板双指滑动平移、捏合缩放；真实ARP应答发现；选中设备后通过系统客户端连接SMB/AFP/HTTP/HTTPS。完整说明见 `../docs/2.0.4更新说明.md`。

## 五、<span id="依赖安装与启动命令">依赖安装与启动命令</span> <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a>

依赖修复需要单独下载 [**uv**](https://github.com/astral-sh/uv/releases) 时，先从官方取得对应平台归档的 SHA-256。只有明确中国大陆出口才会验证山东大学镜像样本。镜像失效则回到官方，境外或地区未知始终只在官方发布页及同一归档的 GitHub API 间切换。连续 20 秒低于 64 KiB/s 会触发切换，临时网络故障可按 `Ctrl+C` 中止重试。只有归档摘要匹配才提取指定可执行文件。

GUI 运行于 64 位标准 CPython 3.10–3.14，固定 PySide6 6.10.3；Scapy 用于实时捕获与离线 PCAP 分析。完整依赖见 `requirements.txt`。默认源码 / pyz / 平台入口先执行环境体检，必要时在用户缓存补齐独立 Python 3.13 和依赖；显式 CLI 不要求 Qt。手动安装请使用兼容解释器：

```bash
python -m pip install -r requirements.txt
PYTHONPATH=src python3 -m netscope
PYTHONPATH=src python3 -m netscope gui --demo --theme dark
PYTHONPATH=src python3 -m netscope gui --demo --language en
PYTHONPATH=src python3 -m netscope interfaces
```

[自动引导](./src/netscope/bootstrap.py)仅在需要补齐依赖时选择公开索引，保留原有隔离参数。仅中国大陆出口会优先尝试清华镜像。境外或地区未知时使用 [**PyPI**](https://pypi.org/)，直连超时也不会探测大陆镜像。

Windows PowerShell 设置 `$env:PYTHONPATH = Join-Path $PWD 'src'` 后执行相同 Python 命令。

<a id="🔚" href="#前言" style="font-size:17px; color:green; font-weight:bold;">我是有底线的➤点我回到首页</a>
