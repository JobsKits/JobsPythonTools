# Jobs Screen Capture 打包启动器

![Jobs出品，必属精品](https://picsum.photos/1500/400)

<!-- jobs-toc:start -->
<!-- jobs-toc:source {"v":2,"token":"[toc]"} -->
<details>
<summary>📚 目录（点击展开 / 收起）</summary>

- [🔥 前言](#%E5%89%8D%E8%A8%80)
- [一、成品自检](#self-test)

</details>
<!-- jobs-toc:end -->

---

## 🔥 <span id="前言">前言</span>

> 当前总行数：8（有效行，不计空行、以 # 开头的行和代码围栏行，代码正文计入）

[launch.py](./launch.py) 是 [PyInstaller 配置](../../JobsScreenCapture.spec) 使用的双端入口。正常启动由应用本身接管，显示系统菜单栏或托盘入口。

## 一、<span id="self-test">成品自检</span> <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a>

构建器通过成品可执行文件传入 `--self-test`，检查 Qt 离屏平台、Qt 的 FFmpeg 多媒体后端以及两种 MP4 录制模式。静音样例只含视频轨，有声样例写入合成画面与测试音，再解码确认音量和音画时长。临时视频随测试结束清理。返回 `0` 表示通过，非零表示失败。

这个入口由打包配置调用。日常使用与双端打包入口见 [应用说明](../../../README.md)。

<a id="🔚" href="#前言" style="font-size:17px; color:green; font-weight:bold;">我是有底线的➤点我回到首页</a>
