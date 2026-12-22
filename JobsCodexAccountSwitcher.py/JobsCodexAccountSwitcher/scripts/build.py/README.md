# `build.py`

![Jobs出品，必属精品](https://picsum.photos/1500/400)

<!-- jobs-toc:start -->
<!-- jobs-toc:source {"v":2,"token":"[toc]"} -->
<details>
<summary>📚 目录（点击展开 / 收起）</summary>

- [🔥 前言](#%E5%89%8D%E8%A8%80)
- [一、运行与调用](#jobs-toc-heading-2)
- [二、路径与验证](#jobs-toc-heading-3)

</details>
<!-- jobs-toc:end -->

---

## 🔥 <span id="前言">前言</span>

> 当前总行数：13（有效行，不计空行、以 # 开头的行和代码围栏行，代码正文计入）

「ChatGPT（原CodeX）账户切换工具」的构建入口，负责依赖检查、固定输出清理、本机打包、验证与产物入口。MacOS 打包时将显示名写入 `CFBundleName` 和 `CFBundleDisplayName`，生成后校验两项名称及原有 Bundle ID。双端产物文件名沿用 `JobsCodexAccountSwitcher`。

两个平台均将[语言菜单国旗与许可](../../src/jobs_codex_account_switcher/flags/)打入程序包，运行时从包内读取。

## <span id="jobs-toc-heading-2" data-jobs-toc="v2">一、运行与调用 <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a></span><!-- jobs-toc:heading-end -->

仅在需要补齐依赖时选择下载源。已有源、代理或离线配置由 `pip` 处理。自动选源时，仅中国大陆出口优先测速清华镜像，慢速或失败时再测 [**PyPI**](https://pypi.org/)。境外和地区未知时只测官方源。

从本 README 所在目录执行：

```shell
python "./build.py" --help
```

实际构建和清理前沿用内置自述与确认；缺失依赖才按现有授权准备。不要为检查路径运行真实构建。

## <span id="jobs-toc-heading-3" data-jobs-toc="v2">二、路径与验证 <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a></span><!-- jobs-toc:heading-end -->

脚本采用同名目录包装，项目位置从源码实际位置定位；完整项目复制、改名后仍需保留相对结构。配套源码、测试或构建资源不能只复制本脚本后假定齐全。Python 版本、依赖与平台限制见上级工具说明；本文件不添加新的分发运行时。

语法与发现检查只证明对应调用范围；真实构建、外部依赖安装、权限、设备和图形界面由各工具的实际验证另行记录。失败应保留原错误及日志，不从旧产物或零用例推断成功。

<a id="🔚" href="#前言" style="font-size:17px; color:green; font-weight:bold;">我是有底线的➤点我回到首页</a>
