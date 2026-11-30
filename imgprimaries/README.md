# imgprimaries

## 题面（可直接粘贴）

原色矩阵（RGB↔XYZ + 白点适配）。约束：正逆矩阵往返 ≤1e-6；白点适配矩阵行列式为 1（≤1e-9）；原色三角形面积与解析式 ≤1e-9；适配后白点映射到目标白点（≤1e-6）；10 万次求值不超过 400 ms；非法原色可区分报错。 工作目录为仓库内的 imgprimaries/。 验收：cd imgprimaries && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd imgprimaries && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：图像处理
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
