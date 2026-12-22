# macOS 抓包权限：检查、授权与复检

## 🔥 <span id="前言">前言</span>

> 当前总行数：32（有效行，不计空行、以 # 开头的行和代码围栏行，代码正文计入）

JobsNetScoper 的 GUI 和普通网络扫描以当前用户身份运行。

## 应用内处理

嗅探需要访问 macOS 的 BPF 抓包设备。下面这条错误表示系统拒绝访问抓包设备，不是 Python、Qt 或 Scapy 没安装：

```text
Scapy_Exception: Permission denied: could not open /dev/bpf0.
```

“环境诊断”显示抓包权限的实际检查结果。开始实时嗅探之前，程序会再次检查；读取离线抓包文件不需要这一权限。

macOS 检查按 Scapy 原生后端相同的顺序检查 `/dev/bpf0` 至 `/dev/bpf255`，只打开真正的字符设备。成功打开后立即关闭，不绑定网卡、不读取或保存任何报文。该检查只证明当前账户能访问一个 BPF 句柄，不能证明后续网卡、驱动或路由一定正常。

点击「嗅探」并遇到 BPF 权限不足时，应用弹窗说明原因和授权范围。左边「取消」会回到当前结果，右边「修复抓包权限」会开启 macOS 管理员授权。应用不接收、记录或保存管理员密码。修复后复检权限，由用户决定何时再次嗅探。

修复行为有明确边界：

- 只处理已存在的 `/dev/bpf0` 至 `/dev/bpf255` 字符设备；拒绝符号链接和普通文件。
- 只处理原本属于 root 或当前登录账户的设备；不接管其他用户拥有的设备。
- 将这些设备的所有者设为当前账户，并给予所有者读写权限。原有组权限、其他用户权限保持原状。
- 当前账户下的其他程序也会因此获得这些 BPF 设备的访问权限；这不是只对 JobsNetScoper 有效的单进程授权。
- 不安装常驻服务，不设置启动项；权限可能在重启、设备重建或其他抓包权限管理程序重设时失效。届时重新检查即可。
- 不使用全体用户可读写的 `chmod 666` 或 `chmod 777`，不更改 SIP，不以 root 身份启动 GUI，不以管理员身份运行项目中的 Python 文件。

授权结束后程序重新打开并关闭 BPF 测试句柄，以实际结果决定是否修复成功。即便系统授权命令返回成功，只要复检不通过，也不会显示“权限就绪”。授权超时存在系统命令已获准的可能，因此会重新检查并保留实际权限结果，不声称已回滚。

修复的管理员命令来自程序内固定的脚本文本。唯一动态参数是从当前进程读取并严格验证的数字 UID；不把网卡名称、主机名、网络数据、文件路径或日志文本插入管理员命令。所有被调用的系统工具使用绝对路径，执行环境经过清理。

## 设备发现与邻居缓存

macOS 的「系统设置 → 隐私与安全性 → 本地网络」管理应用能否访问局域网。BPF 权限管理抓包设备的访问。macOS APP 在请求本地网络访问时提供用途说明。参见 [Apple 本地网络隐私说明](https://developer.apple.com/documentation/technotes/tn3179-understanding-local-network-privacy)。

macOS 27 还可能按应用身份限制读取 IPv4 ARP 邻居记录或遮蔽本机 MAC。诊断会提示空缓存，拓扑不会把 `02:00:00:00:00:00` 当成本机真实 MAC。增强的拓扑观测权限须由 Apple 开发者签名和描述文件授权，本地 ad-hoc 包只能展示当前进程可见的证据。参见 [Apple 技术支持对 ARP 缓存限制的说明](https://developer.apple.com/forums/thread/822025?page=2)及 [对本机 MAC 遮蔽的说明](https://developer.apple.com/forums/thread/841958)。

设备可能因休眠、防火墙、网络隔离或观察期间未产生本机可见的流量而未出现在结果中。缓存记录只代表已有记录，嗅探只显示所选接口实际接收到的帧。

## 需要重启后持续可用时

Wireshark 官方提供 **ChmodBPF**，用于在启动时设置抓包设备的访问权限。如果希望用官方维护的持久方案，可从 [Wireshark 官方 macOS 安装说明](https://www.wireshark.org/docs/wsug_html_chunked/ChBuildInstallOSXInstall.html)进入下载流程，打开官方磁盘映像中的 **Install ChmodBPF.pkg**，按系统安装器提示操作。安装后重新启动 JobsNetScoper，再运行“环境诊断”。是否还需重新登录或重启，以安装器提示和实际复检结果为准。

ChmodBPF 会安装系统启动任务并管理抓包访问组，与应用内的临时账户授权方案不同。应用不会擅自下载或安装该系统组件。

## Windows 与 Linux

macOS 的 BPF 授权按钮不用于 Windows 或 Linux。这两个平台的检查结果会明确为“抓包权限未实测”，不因为已安装 Scapy 或当前账户是管理员就声称可以捕获报文。

Windows 实时捕获仍需可用的 Npcap 驱动及其访问权限；Linux 还受捕获进程的网络能力、容器配置和系统策略影响。实际捕获若失败，会保留原始错误，并区分权限错误、驱动/接口错误与 API 错误。不会把所有失败统一提示成“安装依赖”或“使用 sudo”。

## 开发接口与验证范围

`netscope.capture_permissions.check_capture_access()` 返回 `CaptureAccess`，状态为 `ready`、`permission_required`、`unavailable` 或 `unknown`；`as_dict()` 可用于诊断与 GUI 消息。

`repair_macos_bpf_access()` 只应在用户主动点击并确认后，由后台工作线程调用。结果状态为 `repaired`、`cancelled`、`failed` 或 `unsupported`。结果附带权限复检信息。

`passive.CapturePermissionRequired` 继承既有 `CaptureUnavailable`，提供 `code="capture_permission_required"` 和 `access` 属性。Scapy 将权限异常包在 `Scapy_Exception` 中的情形，也会被识别；原始异常仍保留在异常链中。

回归测试用假的设备信息和子进程结果覆盖权限被拒、设备忙、符号链接、设备变化、Windows/Linux 分支、精确用户错误、取消授权、拒绝授权、超时及授权后的复检。另通过已安装 Scapy 的真实 `AsyncSniffer` 生命周期转发其真实 `Scapy_Exception`；测试不打开真实捕获套接字，不修改系统设备权限。

权限拒绝、用户取消和修复结果均用替身验证。目标设备的真实发现结果及本轮 macOS 验证见[功能资产盘点](../.项目相关报告/JobsNetScoper功能资产盘点.md)。

## 依据

- [Wireshark：Capture Privileges — BSD including macOS](https://wiki.wireshark.org/CaptureSetup/CapturePrivileges)：BPF 设备访问权限、按用户或用户组分配权限，以及 macOS 设备权限在启动时重建的行为。
- [Wireshark：Installing Wireshark under macOS](https://www.wireshark.org/docs/wsug_html_chunked/ChBuildInstallOSXInstall.html)：官方 ChmodBPF 安装入口。
- [Apple：AppleScript `do shell script` 命令](https://developer.apple.com/library/archive/documentation/AppleScript/Conceptual/AppleScriptLangGuide/reference/ASLR_cmds.html)：通过 `with administrator privileges` 请求系统授权。系统可能短时间复用已完成的授权，因此未必每次都重复要求输入凭据。
- 本地安装的 Scapy 2.8.0：`scapy/arch/bpf/core.py` 中的 `get_dev_bpf()` 以读写模式顺序打开 BPF 设备，在 EACCES 时立即抛出 `Scapy_Exception`。因此本应用检查读写访问，并在遇到第一个被拒设备时报告需要修复。
