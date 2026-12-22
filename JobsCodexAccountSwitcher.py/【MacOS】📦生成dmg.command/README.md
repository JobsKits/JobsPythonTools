# `【MacOS】📦生成dmg.command`

![Jobs出品，必属精品](https://picsum.photos/1500/400)

<!-- jobs-toc:start -->
<!-- jobs-toc:source {"v":2,"token":"[toc]"} -->
<details>
<summary>📚 目录（点击展开 / 收起）</summary>

- [🔥 前言](#%E5%89%8D%E8%A8%80)
- [一、运行与依赖](#jobs-toc-heading-2)
- [二、产物、日志与边界](#jobs-toc-heading-3)

</details>
<!-- jobs-toc:end -->

---

## 🔥 <span id="前言">前言</span>

> 当前总行数：20（有效行，不计空行、以 # 开头的行和代码围栏行，代码正文计入）

「ChatGPT（原CodeX）账户切换工具」的 MacOS 打包入口。生成的文件为 `JobsCodexAccountSwitcher.app` 和 `JobsCodexAccountSwitcher.dmg`。完整功能与系统限制见[工具说明](../README.md)。

## <span id="jobs-toc-heading-2" data-jobs-toc="v2">一、运行与依赖 <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a></span><!-- jobs-toc:heading-end -->

双击同目录脚本，或从本 README 所在目录执行：

```shell
'./【MacOS】📦生成dmg.command'
```

脚本使用系统 [**zsh**](https://www.zsh.org/) 和 [**Homebrew**](https://brew.sh/) 管理的 [**Python**](https://www.python.org/) 3.11 或更高版本。

- 阅读自述后按回车准备环境。输入任意非空内容（含空格）后回车可取消。
- 系统已有健康 Homebrew 时，脚本单独询问是否更新。直接回车跳过更新并检查本机 Python。输入任意字符（含空格）后回车执行 `brew update`，更新范围为 Homebrew 本体和公式索引。更新失败会记入日志并复检 Homebrew，复检通过后继续检查 Python。
- 缺少健康 Homebrew 时，按提示选择安装位置。输入精确大写 `YES` 选择系统标准目录，其它输入或直接回车选择用户目录。
- 缺少兼容 Python 时，按回车安装或修复当前所需公式，任意非空输入后回车取消流程。符合版本与标准库要求的 Python 可直接复用。
- 环境就绪后，按内层构建器提示确认清理和打包。任何阶段都可按 `Ctrl+C` 取消。

`--help` 仅显示用法。

## <span id="jobs-toc-heading-3" data-jobs-toc="v2">二、产物、日志与边界 <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a></span><!-- jobs-toc:heading-end -->

- 项目路径从脚本实际位置解析，完整工具目录复制或改名后仍按相对结构定位；不要只拷贝一个包装入口。
- 构建可能联网准备依赖，并清理本工具固定 `dist` 中的旧产物。真实产物、时间目录和最新快捷方式由实际构建器维护，保留原有保护；不会因为新增脚本包装目录而改变交付层位置。
- 日志沿用该工具在系统临时目录中的构建日志及内层命令诊断；路径由运行时自述显示。失败时保留原始错误，不把已有旧包当作本次成功产物。
- MacOS 成品在 MacOS 构建，Windows 成品在 Windows 构建；完成路径与语法检查不代表真实打包、安装或跨机运行已验收。

Homebrew 下载按当前公网出口选源。仅中国大陆出口优先测试清华和中科大镜像。境外和地区未知时只测官方线路，低速或失败重试也不访问大陆镜像。跳过更新且无需下载时不探测。保留用户显式源，不改全局配置。 交互终端的退出码零绿、非零红，日志为纯文本。

<a id="🔚" href="#前言" style="font-size:17px; color:green; font-weight:bold;">我是有底线的➤点我回到首页</a>
