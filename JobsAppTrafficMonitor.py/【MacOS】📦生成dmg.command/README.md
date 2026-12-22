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

> 当前总行数：16（有效行，不计空行、以 # 开头的行和代码围栏行，代码正文计入）

JobsAppTrafficMonitor 的 MacOS 本机打包入口，用于生成本工具的 APP / DMG。完整功能与系统限制见[工具说明](../README.md)。

## <span id="jobs-toc-heading-2" data-jobs-toc="v2">一、运行与依赖 <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a></span><!-- jobs-toc:heading-end -->

双击同目录脚本，或从本 README 所在目录执行：

```shell
'./【MacOS】📦生成dmg.command'
```

系统 zsh，及脚本检查的 Python / 打包工具；缺失工具按入口现有确认与复检流程准备。

先显示源码内置自述，再按入口与内层构建器的现有确认流程继续；Ctrl+C 或提示中的取消操作停止。环境检查、清理、构建及结果处理各自保留真实失败状态。


## <span id="jobs-toc-heading-3" data-jobs-toc="v2">二、产物、日志与边界 <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a></span><!-- jobs-toc:heading-end -->

- 项目路径从脚本实际位置解析，完整工具目录复制或改名后仍按相对结构定位；不要只拷贝一个包装入口。
- 构建可能联网准备依赖，并清理本工具固定 `dist` 中的旧产物。真实产物、时间目录和最新快捷方式由实际构建器维护，保留原有保护；不会因为新增脚本包装目录而改变交付层位置。
- 日志沿用该工具在系统临时目录中的构建日志及内层命令诊断；路径由运行时自述显示。失败时保留原始错误，不把已有旧包当作本次成功产物。
- MacOS 成品在 MacOS 构建，Windows 成品在 Windows 构建；完成路径与语法检查不代表真实打包、安装或跨机运行已验收。

必需 Homebrew 的获取沿用本入口已有授权和安装路径选择：系统安装器按出口选择候选，镜像脚本需与官方内容逐字节一致。用户目录安装从官方元数据解析目标版本，镜像获取仅使用已核对的提交，保留官方远端。用户目录只获取固定官方 release tag，在本轮私有暂存仓复用已收 Git 对象。临时网络错误持续退避（上限 30 秒），按 Ctrl+C 取消；本地、权限、认证、证书、版本及日志写入确定错误停止。获取成功后安装或业务只执行一次，不重放整个入口；终端显示真实进度，日志保持纯文本。

Homebrew 下载按当前公网出口选源。仅中国大陆出口优先测试清华和中科大镜像。境外和地区未知时只测官方线路，低速或失败重试也不访问大陆镜像。跳过更新且无需下载时不探测。保留用户显式源，不改全局配置。 交互终端的退出码零绿、非零红，日志为纯文本。

<a id="🔚" href="#前言" style="font-size:17px; color:green; font-weight:bold;">我是有底线的➤点我回到首页</a>
