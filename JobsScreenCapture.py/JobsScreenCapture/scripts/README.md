# Jobs Screen Capture 构建脚本

![Jobs出品，必属精品](https://picsum.photos/1500/400)

<!-- jobs-toc:start -->
<!-- jobs-toc:source {"v":2,"token":"[toc]"} -->
<details>
<summary>📚 目录（点击展开 / 收起）</summary>

- [🔥 前言](#%E5%89%8D%E8%A8%80)
- [一、脚本职责](#entries)

</details>
<!-- jobs-toc:end -->

---

## 🔥 <span id="前言">前言</span>

> 当前总行数：11（有效行，不计空行、以 # 开头的行和代码围栏行，代码正文计入）

[外层 MacOS／WindowsOS 入口](../../README.md#package)检查兼容 Python，两端都调用同一个内层构建实现。

## 一、<span id="entries">脚本职责</span> <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a>

| 脚本 | 职责 |
| --- | --- |
| [build.py](./build.py/README.md) | 回车确认、构建依赖检查、PyInstaller、成品自检和分发包生成 |
| [launch.py](./launch.py/README.md) | 冻结应用启动及成品自检 |
| [artifact_shortcuts.py](./artifact_shortcuts.py/README.md) | 校验并更新外层当前产物的快捷入口 |

<a id="🔚" href="#前言" style="font-size:17px; color:green; font-weight:bold;">我是有底线的➤点我回到首页</a>
