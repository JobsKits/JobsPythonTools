# `【MacOS】📦生成dmg.command`

![Jobs出品，必属精品](https://picsum.photos/1500/400)

<!-- jobs-toc:start -->
<!-- jobs-toc:source {"v":2,"token":"[toc]"} -->
<details>
<summary>📚 目录（点击展开 / 收起）</summary>

- [🔥 前言](#%E5%89%8D%E8%A8%80)
- [一、执行与环境](#jobs-toc-heading-2)
- [二、清理、产物与限制](#jobs-toc-heading-3)

</details>
<!-- jobs-toc:end -->

---

## 🔥 <span id="前言">前言</span>

> 当前总行数：14（有效行，不计空行、以 # 开头的行和代码围栏行，代码正文计入）

本入口在 [**MacOS**](https://www.apple.com/macos/) 本机生成个人 SSH 密钥 GUI 的 APP / DMG，使用系统 zsh 和 [**Python**](https://www.python.org/) 构建器。双击前请先阅读清理范围。

## <span id="jobs-toc-heading-2" data-jobs-toc="v2">一、执行与环境 <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a></span><!-- jobs-toc:heading-end -->

双击同目录脚本，或在本 README 所在目录执行：

```shell
'./【MacOS】📦生成dmg.command' --help
'./【MacOS】📦生成dmg.command'
```

先展示内置自述。已存在的健康 Python 3.11+ 优先复用，不升级；缺失时才进入内嵌 [**Homebrew**](https://brew.sh/) / Python 准备，准备和必需依赖安装均保留确认，失败即停止。Homebrew 安装路径沿现有规则选择；不会为了打包升级其它公式。源码可移动到包含空格、中文的新目录。

## <span id="jobs-toc-heading-3" data-jobs-toc="v2">二、清理、产物与限制 <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a></span><!-- jobs-toc:heading-end -->

实际构建确认后只清理本工具外层固定 `dist`，输出 APP / DMG 到外层 `dist/YYYY.MM.DD HH-mm-ss/`。验证后更新第一层相对链接、打开当次磁盘位置并启动当次 APP，不在成功结尾等待。日志为系统临时目录中的 `JobsSSHKeyMgr-build.log`。取消、EOF、安装或清理失败会停止，不回退启动旧包。

[构建器详细说明](../JobsSSHKeyMgr/scripts/build.py/README.md)列出依赖、`--prepared` 参数与保护边界。已完成脚本语法、帮助页、隔离保护检查及本机 arm64 APP / DMG 构建；APP 已启动，签名、DMG 和 Python 运行库 ZIP 校验通过。未安装依赖，未公证或跨机分发。

**终端配色保护：** 独立运行时，在支持完整保存与恢复配色的交互终端中临时使用黑底白字及统一强调色；正常结束、失败或可捕获中断后恢复进入前的配色，不修改终端全局偏好或 Shell 启动配置。不支持完整保护、无交互终端、`NO_COLOR`、既有纯文本模式和 Sourcetree 场景不切换配色，并沿用纯文本输出约定。强制终止（如 `kill -9`）无法由脚本自身保证恢复，请使用运行时显示的独立恢复入口。

Homebrew 下载按当前公网出口选源。仅中国大陆出口优先测试清华和中科大镜像。境外和地区未知时只测官方线路，低速或失败重试也不访问大陆镜像。跳过更新且无需下载时不探测。保留用户显式源，不改全局配置。 交互终端的退出码零绿、非零红，日志为纯文本。

<a id="🔚" href="#前言" style="font-size:17px; color:green; font-weight:bold;">我是有底线的➤点我回到首页</a>
