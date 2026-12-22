# build.py

![Jobs出品，必属精品](https://picsum.photos/1500/400)

<!-- jobs-toc:start -->
<!-- jobs-toc:source {"v":2,"token":"[toc]"} -->
<details>
<summary>📚 目录（点击展开 / 收起）</summary>

- [🔥 前言](#%E5%89%8D%E8%A8%80)
- [一、运行与产物](#run)

</details>
<!-- jobs-toc:end -->

---

## 🔥 <span id="前言">前言</span>

> 当前总行数：12（有效行，不计空行、以 # 开头的行和代码围栏行，代码正文计入）

MacOS 在当前机器生成 APP／DMG，WindowsOS 在当前机器生成 EXE 目录／ZIP。构建器先确认范围并完成依赖检查，再清理本工具交付层的旧 `dist`。

## 一、<span id="run">运行与产物</span> <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a>

仅在需要补齐依赖时选择下载源。已有源、代理或离线配置由 `pip` 处理。自动选源时，仅中国大陆出口优先测速清华镜像，慢速或失败时再测 [**PyPI**](https://pypi.org/)。境外和地区未知时只测官方源。

- 可用外层 [平台打包入口](../../../README.md#package)，或在支持的系统用 Python 3.11 至 3.14 直接执行同目录的 `build.py`。直接执行时同样需要回车确认。
- 构建器检查 Qt Widgets／Multimedia、PyAV、PyInstaller 和本机系统音频后端。兼容环境直接复用，缺失依赖得到确认后安装到内层 `.venv`。
- 只有 [PyInstaller 配置](../../JobsScreenCapture.spec) 生成的真实 APP／EXE 通过冻结进程图形与 MP4 编解码自检，才发布第一层快捷入口。MacOS 另外检查签名与 DMG 校验和，WindowsOS 检查 EXE 文件头与 ZIP 完整性。
- 输出到外层 `dist/YYYY.MM.DD HH-mm-ss/`。构建日志为系统临时目录下的 `JobsScreenCapture-build.log`。成功后先打开产物目录，再启动成品。
- MacOS 构建可通过 `JOBS_SCREEN_CAPTURE_MAC_SIGNING_IDENTITY` 显式指定有效代码签名身份的名称或证书指纹。签名身份在清理 `dist` 前检查。未指定时沿用临时签名。[Apple 代码签名要求](https://developer.apple.com/documentation/technotes/tn3127-inside-code-signing-requirements/)

<a id="🔚" href="#前言" style="font-size:17px; color:green; font-weight:bold;">我是有底线的➤点我回到首页</a>
