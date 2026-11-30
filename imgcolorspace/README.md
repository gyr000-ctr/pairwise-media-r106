# imgcolorspace

## 题面（可直接粘贴）

色彩空间转换（矩阵 + 传递函数）。约束：线性↔sRGB 往返 ≤1e-6；矩阵转换为可逆且往返 ≤1e-6；转换后通道值钳制到 [0,1] 且不产生 NaN；白点保持（1,1,1 映射到 1,1,1，≤1e-6）；100 万像素不超过 700 ms；非法空间名可区分报错。 工作目录为仓库内的 imgcolorspace/。 验收：cd imgcolorspace && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd imgcolorspace && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：图像处理
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
