# artifact_shortcuts.py

![Jobs出品，必属精品](https://picsum.photos/1500/400)

<!-- jobs-toc:start -->
<!-- jobs-toc:source {"v":2,"token":"[toc]"} -->
<details>
<summary>📚 目录（点击展开 / 收起）</summary>

- [🔥 前言](#%E5%89%8D%E8%A8%80)
- [一、入口约束](#shortcuts)

</details>
<!-- jobs-toc:end -->

---

## 🔥 <span id="前言">前言</span>

> 当前总行数：9（有效行，不计空行、以 # 开头的行和代码围栏行，代码正文计入）

该模块由 [构建器](../build.py/README.md) 调用，将当次成品发布到交付目录第一层。

## 一、<span id="shortcuts">入口约束</span> <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a>

- MacOS 生成指向本工具 `dist` 的相对符号链接。
- WindowsOS 用系统 COM 创建 .lnk，记录 EXE／ZIP 的真实目标和工作目录。
- 构建前只移除属于本工具 `dist` 的旧入口。遇到同名真实文件、无关链接或异常交付目录时停止。

<a id="🔚" href="#前言" style="font-size:17px; color:green; font-weight:bold;">我是有底线的➤点我回到首页</a>
