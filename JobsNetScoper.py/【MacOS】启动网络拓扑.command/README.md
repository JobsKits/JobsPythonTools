# macOS：启动 GUI

## 🔥 <span id="前言">前言</span>

> 当前总行数：13（有效行，不计空行、以 # 开头的行和代码围栏行，代码正文计入）

完整解压外层 `JobsNetScoper.py` 后运行本目录同名脚本。Qt 6.10.3 需要 macOS 13 或更新版本。 **不需要先手动更换 Python 3.15，也不要求先安装 Homebrew。**

## 最先执行的环境体检

1. 从入口文件自身位置定位源码和随包原生 helper，不依赖当前工作目录；完整目录可搬到包含中文、空格的路径。
2. 已有任意可运行的 Python 3.10+（包括 3.15）时，直接交给标准库环境管理器检查。原生脚本不因此下载 uv。
3. 管理器复用健康的兼容解释器和依赖。当前 Python 不受固定 Qt 支持时，查找 Python 3.10–3.14；没有合适解释器才准备应用独立的 Python 3.13，并补齐本次所需 Python 依赖。
4. **完全找不到可启动管理器的 Python** 时，原生 helper 显示来源、版本和目录，询问一次：**直接回车安装；输入任何非空内容（包括空格）后回车取消。EOF 或非交互输入也停止。** 确认范围明确包含 uv、兼容 Python 和本次所需 Python 依赖，后续管理器不重复询问同一安装。
5. 无 Python 的引导先复用满足安装参数的 uv，缺失时查询 Astral 官方稳定版，再下载同一发布的制品和同名 `.sha256`，验证 SHA-256 后才抽取已知 uv 可执行文件；再通过 uv 安装独立 Python 3.13，复检真实解释器后进入管理器。

缓存位于 `~/Library/Caches/JobsNetScoper`：`uv/<实际版本>/` 保存原生 uv，`Python/` 保存独立解释器，`Environments/` 保存应用环境。健康环境直接复用，不主动升级。不会替换系统 Python、调用 sudo、自动使用系统包管理器、修改 PATH / Shell 配置，或自动安装 Npcap 等抓包驱动。

原生引导日志：`~/Library/Caches/JobsNetScoper/Logs/native-bootstrap-*.log`。Python 启动与运行日志：`~/JobsNetScoper/logs/`。网络、TLS 证书、校验和、解包及安装复检失败会显示具体原因与日志位置；不会跳过 TLS / SHA-256 校验继续启动。

首次完全无 Python 时需要系统已有 `curl`、`tar` 和 `shasum` 或 `sha256sum`。缺少原生工具会明确停止，不擅自运行包管理器。

macOS 脚本在顶层固定入口文件路径，再在函数内计算工程目录，保留 zsh 的 FUNCTION_ARGZERO 路径修复；不会用函数内变化的 `$0` 定位源码。缺少资源时列出实际路径。失败时仅外层入口等待一次回车，成功不暂停，也不关闭你已有的 Terminal 会话。

## 启动与日志

默认打开真实 Qt 主窗口，底部运行终端可上下滚动；窗口报告就绪后启动器结束。`gui --demo` 打开合成示例，演示本身不扫描或读取当前网络；首次环境修复可能需要联网下载依赖。`--foreground gui` 用于在当前终端诊断。`interfaces`、`scan ...`、`observe ...` 等 CLI 参数仍可透传。

被动嗅探还依赖本机抓包驱动/权限：Windows 需要 Npcap，macOS / Linux 需要系统 libpcap 与接口权限。环境体检不会把“Python 依赖就绪”误称为“驱动已可用”，也不会自动提权。
