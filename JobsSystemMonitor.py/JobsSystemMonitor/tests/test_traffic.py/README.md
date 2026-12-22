# 进程流量回归测试

## 🔥 <span id="前言">前言</span>

> 当前总行数：5（有效行，不计空行、以 # 开头的行和代码围栏行，代码正文计入）

覆盖 macOS 进程与连接计数差分、PID 复用和采集格式错误，以及 Windows ETW 收发方向、IPv6 端点配对和空闲窗口内的连接展示。测试使用受控输入，无需管理员权限或真实网络流量。

## 一、<span id="运行命令">运行命令</span> <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a>

在内层工程根目录执行。

```sh
PYTHONPATH=src python -m unittest discover -s tests -t . -p "test_traffic.py"
```

<a id="🔚" href="#前言" style="font-size:17px; color:green; font-weight:bold;">我是有底线的➤点我回到首页</a>
