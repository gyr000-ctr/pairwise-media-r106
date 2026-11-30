# imgbitshift

## 题面（可直接粘贴）

位深转换（抖动 + 取整规则）。约束：量化步长 = 1/(2^bits-1) 且与解析式 ≤1e-12；取整为最近偶数（四舍六入五成双，逐值可测）；抖动后量化误差均值为 0（≤1e-9）；位深减少时误差单调上升；100 万像素不超过 600 ms；非法位深可区分报错。 工作目录为仓库内的 imgbitshift/。 验收：cd imgbitshift && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd imgbitshift && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：图像处理
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
