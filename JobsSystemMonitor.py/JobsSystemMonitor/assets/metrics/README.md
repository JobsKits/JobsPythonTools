# 监控条指标图标

![Jobs出品，必属精品](https://picsum.photos/1500/400)

四枚图标来自 [**Bootstrap Icons** 1.13.1](https://github.com/twbs/icons/tree/v1.13.1/icons)，按 [MIT 许可证](./LICENSE.txt) 分发。

| 本地资源 | 上游图标 |
| --- | --- |
| `cpu.png` | [CPU](https://icons.getbootstrap.com/icons/cpu/) |
| `gpu.png` | [GPU card](https://icons.getbootstrap.com/icons/gpu-card/) |
| `memory.png` | [Memory](https://icons.getbootstrap.com/icons/memory/) |
| `network.png` | [Arrow down-up](https://icons.getbootstrap.com/icons/arrow-down-up/) |

从对应版本的 SVG 用 `rsvg-convert -w 32 -h 32` 转成透明 PNG。监控条按当前前景色着色并缩放，打包后从本地读取。
