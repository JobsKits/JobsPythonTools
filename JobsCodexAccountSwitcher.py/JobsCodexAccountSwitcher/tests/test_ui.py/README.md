# `test_ui.py`

![Jobs出品，必属精品](https://picsum.photos/1500/400)

<!-- jobs-toc:start -->
<!-- jobs-toc:source {"v":2,"token":"[toc]"} -->
<details>
<summary>📚 目录（点击展开 / 收起）</summary>

- [🔥 前言](#%E5%89%8D%E8%A8%80)
- [一、运行与调用](#jobs-toc-heading-2)
- [二、路径与验证](#jobs-toc-heading-3)

</details>
<!-- jobs-toc:end -->

---

## 🔥 <span id="前言">前言</span>

> 当前总行数：15（有效行，不计空行、以 # 开头的行和代码围栏行，代码正文计入）

用临时账户库验证账户操作、四种主题、十语标题与问号悬停、确认按钮实际底色和默认取消。减少透明度与系统配色变化使用测试替身，原生材质另在目标系统核验。

在 650 × 520 的液态玻璃窗口中，点击主题和语言检查下拉列表从按钮下沿展开，读取选中行像素核对蓝底白字。切换两个菜单后，验证每项语言的图标可渲染，点击或方向键加回车可提交，按 Esc 或点击外部可取消并保留原偏好。

## <span id="jobs-toc-heading-2" data-jobs-toc="v2">一、运行与调用 <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a></span><!-- jobs-toc:heading-end -->

从本 README 所在目录执行：

```shell
cd ../..
python -m unittest discover -s tests -t . -p "test_ui.py"
```

在 [**macOS**](https://www.apple.com/macos/) 桌面会话中，可从本说明所在目录单独验证原生窗框。测试以液态玻璃启动，缩小窗口切到白天，再放大并切回玻璃。每次检查关闭、最小化、缩放三个按钮中心实际命中的视图。离屏模式或系统辅助功能禁用材质时跳过这项检查。

```shell
(cd ../.. && env -u QT_PLUGIN_PATH -u QT_QPA_PLATFORM_PLUGIN_PATH QT_QPA_PLATFORM=cocoa .venv/bin/python -m unittest discover -s tests -t . -p "test_ui.py" -k test_macos_glass -v)
```

测试依赖未安装时明确失败；不会自动安装依赖。测试发现由父级 `tests/__init__.py` 加载实际脚本，空集合失败，不以零用例当作通过。

## <span id="jobs-toc-heading-3" data-jobs-toc="v2">二、路径与验证 <a href="#前言" style="font-size:17px; color:green;"><b>🔼</b></a> <a href="#🔚" style="font-size:17px; color:green;"><b>🔽</b></a></span><!-- jobs-toc:heading-end -->

脚本采用同名目录包装，项目位置从源码实际位置定位；完整项目复制、改名后仍需保留相对结构。配套源码、测试或构建资源不能只复制本脚本后假定齐全。Python 版本、依赖与平台限制见上级工具说明；本文件不添加新的分发运行时。

语法与发现检查只证明对应调用范围；真实构建、外部依赖安装、权限、设备和图形界面由各工具的实际验证另行记录。失败应保留原错误及日志，不从旧产物或零用例推断成功。

<a id="🔚" href="#前言" style="font-size:17px; color:green; font-weight:bold;">我是有底线的➤点我回到首页</a>
