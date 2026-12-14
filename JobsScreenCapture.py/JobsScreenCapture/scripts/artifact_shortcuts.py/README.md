# artifact_shortcuts.py

![Jobs出品，必属精品](https://picsum.photos/1500/400)

[toc]

---

## 🔥 <span id="前言">前言</span>

该模块由 [构建器](../build.py/README.md) 调用，将当次成品发布到交付目录第一层。

## 一、<span id="shortcuts">入口约束</span> <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a>

- MacOS 生成指向本工具 `dist` 的相对符号链接。
- WindowsOS 用系统 COM 创建 .lnk，记录 EXE／ZIP 的真实目标和工作目录。
- 构建前只移除属于本工具 `dist` 的旧入口。遇到同名真实文件、无关链接或异常交付目录时停止。

<a id="🔚" href="#前言" style="font-size:17px; color:green; font-weight:bold;">我是有底线的➤点我回到首页</a>
