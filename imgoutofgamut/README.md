# imgoutofgamut

## 题面（可直接粘贴）

色域越界检测与回压。约束：越界判定与逐通道比较一致（≤1e-12）；回压按比例保持色相（Δh ≤0.5 度）；回压后所有通道 ∈[0,1]（≤1e-12）；未越界像素逐像素不变（≤1e-12）；100 万像素不超过 600 ms；非法色域上限可区分报错。 工作目录为仓库内的 imgoutofgamut/。 验收：cd imgoutofgamut && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd imgoutofgamut && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：图像处理
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
