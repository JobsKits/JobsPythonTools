# 进程流量回归测试

覆盖 macOS 进程与连接计数差分、PID 复用和采集格式错误，以及 Windows ETW 收发方向、IPv6 端点配对和空闲窗口内的连接展示。测试使用受控输入，无需管理员权限或真实网络流量。

在内层工程根目录执行。

```sh
PYTHONPATH=src python -m unittest discover -s tests -t . -p "test_traffic.py"
```
