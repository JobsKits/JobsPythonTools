# Windows pip 依赖下载

![Jobs出品，必属精品](https://picsum.photos/1500/400)

<!-- jobs-toc:start -->
<!-- jobs-toc:source {"v":2,"token":"[toc]"} -->
<details>
<summary>📚 目录（点击展开 / 收起）</summary>

- [🔥 前言](#%E5%89%8D%E8%A8%80)
- [一、下载与验证](#jobs-toc-heading-2)

</details>
<!-- jobs-toc:end -->

---

## 🔥 <span id="前言">前言</span>

> 当前总行数：9（有效行，不计空行、以 # 开头的行和代码围栏行，代码正文计入）

[上级批处理](../README.md)确认缺少依赖并取得用户确认后，使用已选虚拟环境的 Python 执行 [jobs_pip.py](./jobs_pip.py)。直接运行不安装。状态沿用父脚本的终端或日志，支持颜色的终端显示绿色退出码 `0` 和红色非零值。

## <span id="jobs-toc-heading-2" data-jobs-toc="v2">一、下载与验证 <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a></span><!-- jobs-toc:heading-end -->

- 保留显式索引、代理、离线与私有 URL。默认通过 [Cloudflare](https://www.cloudflare.com/cdn-cgi/trace) 查询出口地区，只读取地区码。可用 `JOBS_DOWNLOAD_REGION=CN` 或 `OVERSEAS` 指定所在区域。
- 大陆优先[清华镜像](https://mirrors.tuna.tsinghua.edu.cn/help/pypi/)，境外和地区未知时只用 [PyPI](https://pypi.org/simple/)。用公开的 pip 包索引测速，仅中国大陆出口低于 32 KiB/s 时比较官方源。没有合格样本或没有 curl 时保留原源。
- 仅在下载阶段发生明确的网络故障时尝试另一条线路一次。保留项目依赖约束与 pip 原有校验，构建或安装阶段不自动重放。配置仅作用于本次调用，失败返回 pip 的退出码。安装后由上级脚本复检模块。

<a id="🔚" href="#前言" style="font-size:17px; color:green; font-weight:bold;">我是有底线的➤点我回到首页</a>
