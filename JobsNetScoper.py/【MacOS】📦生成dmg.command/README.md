# macOS：构建 APP / DMG

## 🔥 <span id="前言">前言</span>

> 当前总行数：15（有效行，不计空行、以 # 开头的行和代码围栏行，代码正文计入）

完整解压外层 `JobsNetScoper.py` 后运行本目录同名脚本。需要 macOS 13+，并在 Mac 本机提供 hdiutil / codesign / open。 **不需要先手动更换 Python 3.15，也不要求先安装 Homebrew。**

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

## 构建流程与产物

依赖与资源检查完成后，构建器另行说明将清理当前完整工程固定的外层 `dist` 并等待构建确认；环境修复确认不代替删除旧构建产物的确认。用户取消安装或依赖复检失败时，不清理旧产物。

PyInstaller 的真实 GUI 构建、图标与资源校验、演示 GUI 初始化及截图/JSON 自检通过后，输出到 `dist/YYYY.MM.DD HH-mm-ss/`。成功才建立顶层产物快捷入口、打开产物目录并启动本次新程序；成功不再暂停。构建日志保存在外层 `build-logs/`。构建失败不会启动旧包，也没有承诺恢复已清理的旧构建。

请分发完整运行目录或对应压缩包，不能仅复制 EXE 或拆散 APP。真正原生产物包含 Python 与 Qt；PYZ 本身不包含解释器，仍使用环境体检准备运行环境。源码与替身回归不能替代目标平台原生验收。

APP 使用本地 ad-hoc 签名并进行校验，DMG 提供 Applications 入口；尚不等于 Developer ID 签名或 Apple 公证。脚本不会关闭 Gatekeeper 或清除 quarantine。
