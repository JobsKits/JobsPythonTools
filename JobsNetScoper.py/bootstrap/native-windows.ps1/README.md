# native-windows.ps1

Windows BAT 入口共用的 PowerShell 5.1+ 原生环境引导。脚本与本 README 同包交付，不依赖 Python 才能运行。

## 接口与参数

`-OutputFile <未存在的绝对路径>`：成功时写入经过验证的真实 Python 可执行文件路径（UTF-8，无 BOM）；确实经过缺失环境安装确认时另写 `.uv` 和 `.approved` 回执。BAT 读取回执、设置当前进程的 `JOBSNETSCOPE_UV` / `JOBSNETSCOPE_INSTALL_APPROVED`、删除本轮临时回执，然后原样透传其原始参数给 Python 模块。失败不返回可用回执，不包含任何独立 pause。

源码从 `$PSScriptRoot` 相对定位，不依赖 cwd。已有 Python 3.10+（包括 3.15）只用于启动环境管理器；helper 不为已有 Python 下载 uv。WindowsApps 商店别名被跳过；`py -0p` 只列出已安装解释器，避免新版 Python install manager 在探测时自动安装。PATH、注册信息和本应用已管理的 Python 均只读检查。

## 缺少 Python 时

明确显示安装对象、来源和 `%LOCALAPPDATA%/JobsNetScoper` 目录，只有交互终端直接回车才安装；任意非空字符、空格、EOF、重定向输入均取消。确认覆盖 uv、兼容 Python 和本次所需 Python 依赖。

发布目录：[Astral 官方稳定版](https://github.com/astral-sh/uv/releases/latest) 。支持 Windows x64 / ARM64；使用原生 `Invoke-WebRequest` 下载对应 ZIP 与 `.sha256`，`Get-FileHash` 校验后只复制已知 `uv.exe` 成员。没有 `Invoke-Expression`、在线脚本执行或任意路径解包。TLS 证书检查保留；失败显示原始 HTTP/SSL 原因及日志。

uv 保存于 `uv/<实际版本>/uv.exe`；独立 Python 3.13 保存于 `Python/`。安装显式使用 `--no-bin --no-registry --no-config`，不会创建全局 Python 命令、注册 Python、修改 PATH/Profile、自动提权或安装 Npcap。日志保存在应用缓存 `Logs/native-bootstrap-*.log`。SHA 校验用于同一次解析出的正式 HTTPS 发布资产完整性检查，不声称已验证独立签名。

Windows 构建与运行仍须真机验收；非 Windows 环境执行的静态审查不能替代 PowerShell / BAT 原生执行。
