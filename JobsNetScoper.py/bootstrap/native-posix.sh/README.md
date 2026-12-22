# native-posix.sh

## 🔥 <span id="前言">前言</span>

> 当前总行数：10（有效行，不计空行、以 # 开头的行和代码围栏行，代码正文计入）

macOS / Linux 入口共用的原生环境函数库。由入口以完整工程相对路径 source；它不是需要单独双击的安装器，也不依赖已安装 Python。

## 接口

- `jobsnetscope_find_python`：只读查找可运行管理器的 Python 3.10+，包括 3.15；成功写入 `PYTHON_BIN`，不联网、不创建环境。
- `jobsnetscope_install_python`：只在前者失败后调用；一次交互确认覆盖 uv、兼容 Python 和本次所需 Python 依赖。成功写入 `PYTHON_BIN`，并向当前进程导出 `JOBSNETSCOPE_UV` 与 `JOBSNETSCOPE_INSTALL_APPROVED=1`，交给 Python 管理器消费。
- `jobsnetscope_check_macos`：GUI / 构建入口检查 macOS 13+；不升级系统。

缓存：macOS `~/Library/Caches/JobsNetScoper`；Linux 为绝对 `XDG_CACHE_HOME` 下的 `JobsNetScoper`，否则 `~/.cache/JobsNetScoper`。独立解释器保存在 `Python/`，uv 保存在 `uv/<实际版本>/`。日志在缓存的 `Logs/`。

## 下载与检查

发布目录：[Astral 官方稳定版](https://github.com/astral-sh/uv/releases/latest) 。资产为 `uv-<平台>.tar.gz` 与同名 `.sha256`。支持 macOS Intel / Apple Silicon，Linux x86_64 / aarch64（GNU 或 MUSL）。curl 保持 HTTPS / TLS 证书验证；先验证发布资产 SHA-256，再用 tar 只读取已知的 `uv-<平台>/uv` 成员。不会执行在线 Shell 安装脚本，不会解压其他路径。SHA 文件只从官方取得，压缩包须匹配同一次解析的正式发布，属于内容完整性验证，不冒充独立签名认证。

macOS 和 Linux 入口仅在需要下载 uv 归档时识别公网出口。明确为中国大陆且没有自定义 curl 配置时，先验证山东大学镜像的同版本、同架构样本，失败则回到官方。境外、地区未知以及断网重试均只用官方发布源。持续 20 秒低于 64 KiB/s 时切换线路，官方直连失败后尝试 HTTP/1.1。暂时性网络错误会退避重试，可按 `Ctrl+C` 取消。

uv 调用使用 `python install 3.13 --no-bin --install-dir <应用缓存>/Python --no-config`，随后 `python find --managed-python --no-python-downloads` 并执行版本复检。没有修改 PATH、Shell rc、系统 Python 或全局命令，没有 sudo 或 Homebrew 安装。系统工具或桌面库缺失时给出实际缺项。

引导取消、EOF、网络/SSL、校验、解包或复检失败均返回非零；调用方负责统一退出和至多一次 pause。临时解包目录只在本应用缓存中创建并在退出时清理，持久解释器和日志保留用于复用与诊断。测试使用替身 curl/uv 与本地归档，不进行真实外部安装。
