"""imgprimaries 核心 API（仅使用 Python 标准库）。

提供：

* :class:`Primaries` —— 由三原色 (x, y) 色品坐标与白点构造，
  生成 RGB↔XYZ 正逆矩阵；
* Bradford von Kries 白点适配，适配矩阵行列式归一化为 1
  （投影意义下的归一化不改变色品映射，源白点仍精确映射到目标白点）；
* 原色三角形面积（鞋带解析式）与可区分的参数校验异常。
"""

import math
from functools import lru_cache
from numbers import Real

__all__ = [
    "Primaries",
    "PrimariesError",
    "InvalidPrimariesError",
    "InvalidWhiteError",
    "InvalidRGBError",
]


# ---------------------------------------------------------------------------
# 异常类型（均为 ValueError 的子类，既“可区分”又兼容 ValueError 捕获）
# ---------------------------------------------------------------------------


class PrimariesError(ValueError):
    """原色模块所有参数错误的基类。"""


class InvalidPrimariesError(PrimariesError):
    """非法的三原色定义。"""


class InvalidWhiteError(PrimariesError):
    """非法的白点定义。"""


class InvalidRGBError(PrimariesError):
    """非法的 RGB/XYZ 三通道向量。"""


# ---------------------------------------------------------------------------
# 常量与小型线性代数工具（3x3，纯标准库）
# ---------------------------------------------------------------------------

# Bradford 锥体细胞响应矩阵（色度适应的标准 CAT）
_BRADFORD = (
    (0.8951, 0.2664, -0.1614),
    (-0.7502, 1.7135, 0.0367),
    (0.0389, -0.0685, 1.0296),
)

_EPS = 1e-12


def _is_real(v):
    return isinstance(v, Real) and math.isfinite(v)


def _xy_pair(seq, exc, name):
    """取出并校验一个 (x, y) 色品点，返回 (float, float)。"""
    if isinstance(seq, (str, bytes)) or not hasattr(seq, "__len__"):
        raise exc("%s 必须是含两个实数的 (x, y) 序列" % name)
    if len(seq) != 2:
        raise exc("%s 必须恰好包含 2 个分量，实际 %d 个" % (name, len(seq)))
    x, y = seq
    if not (_is_real(x) and _is_real(y)):
        raise exc("%s 坐标必须是有限实数" % name)
    return float(x), float(y)


def _valid_chromaticity(x, y, exc, name):
    """真实色品点要求 y > 0、x >= 0 且 x + y <= 1。"""
    if y <= 0.0:
        raise exc("%s 的 y 必须为正数，实际 %r" % (name, y))
    if x < 0.0:
        raise exc("%s 的 x 不能为负，实际 %r" % (name, x))
    if x + y > 1.0 + _EPS:
        raise exc("%s 满足 x + y <= 1，实际 %r" % (name, x + y))


def _matvec(m, v):
    """3x3 矩阵乘 3 维列向量。"""
    (m00, m01, m02), (m10, m11, m12), (m20, m21, m22) = m
    x, y, z = v
    return (
        m00 * x + m01 * y + m02 * z,
        m10 * x + m11 * y + m12 * z,
        m20 * x + m21 * y + m22 * z,
    )


def _invert3(m):
    """高斯-若尔当求 3x3 逆矩阵；奇异时抛出 ZeroDivisionError 包装信息。"""
    a = [list(m[i]) + [1.0 if i == j else 0.0 for j in range(3)] for i in range(3)]
    for col in range(3):
        pivot = max(range(col, 3), key=lambda r: abs(a[r][col]))
        if abs(a[pivot][col]) < _EPS:
            raise ZeroDivisionError("矩阵奇异，无法求逆")
        if pivot != col:
            a[col], a[pivot] = a[pivot], a[col]
        piv = a[col][col]
        a[col] = [v / piv for v in a[col]]
        for r in range(3):
            if r == col:
                continue
            factor = a[r][col]
            if factor:
                a[r] = [rv - factor * cv for rv, cv in zip(a[r], a[col])]
    return tuple(tuple(a[i][3:]) for i in range(3))


def _det3(m):
    """3x3 行列式。"""
    (m00, m01, m02), (m10, m11, m12), (m20, m21, m22) = m
    return (
        m00 * (m11 * m22 - m12 * m21)
        - m01 * (m10 * m22 - m12 * m20)
        + m02 * (m10 * m21 - m11 * m20)
    )


def _solve3(a, b):
    """高斯消元（列主元）求解 A x = b，A 为 3x3。"""
    rows = [list(a[i]) + [b[i]] for i in range(3)]
    for col in range(3):
        pivot = max(range(col, 3), key=lambda r: abs(rows[r][col]))
        if abs(rows[pivot][col]) < _EPS:
            raise ZeroDivisionError("系数矩阵奇异")
        if pivot != col:
            rows[col], rows[pivot] = rows[pivot], rows[col]
        piv = rows[col][col]
        rows[col] = [v / piv for v in rows[col]]
        for r in range(3):
            if r == col:
                continue
            factor = rows[r][col]
            if factor:
                rows[r] = [rv - factor * cv for rv, cv in zip(rows[r], rows[col])]
    return [rows[i][3] for i in range(3)]


def _white_xyz(white):
    """(x, y) 色品 -> Y=1 归一化的 XYZ 向量。"""
    x, y = white
    return (x / y, 1.0, (1.0 - x - y) / y)


_BRADFORD_INV = _invert3(_BRADFORD)


@lru_cache(maxsize=256)
def _bradford_adapt_unit(sx, sy, dx, dy):
    """构造 Bradford von Kries 适配矩阵（行列式归一化为 1），带缓存。

    归一化只给矩阵乘一个标量：在投影（色品）意义下变换完全不变，
    因此源白点色品仍精确映射到目标白点色品。
    解析展开为显式系数公式，避免通用 3x3 乘法的开销，便于高频求值。
    """
    # Y=1 归一化的白点 XYZ：(x/y, 1, (1-x-y)/y)
    ws = (sx / sy, 1.0, (1.0 - sx - sy) / sy)
    wd = (dx / dy, 1.0, (1.0 - dx - dy) / dy)

    # 锥响应：cone = M_B · white
    cs0 = _BRADFORD[0][0] * ws[0] + _BRADFORD[0][1] * ws[1] + _BRADFORD[0][2] * ws[2]
    cs1 = _BRADFORD[1][0] * ws[0] + _BRADFORD[1][1] * ws[1] + _BRADFORD[1][2] * ws[2]
    cs2 = _BRADFORD[2][0] * ws[0] + _BRADFORD[2][1] * ws[1] + _BRADFORD[2][2] * ws[2]
    cd0 = _BRADFORD[0][0] * wd[0] + _BRADFORD[0][1] * wd[1] + _BRADFORD[0][2] * wd[2]
    cd1 = _BRADFORD[1][0] * wd[0] + _BRADFORD[1][1] * wd[1] + _BRADFORD[1][2] * wd[2]
    cd2 = _BRADFORD[2][0] * wd[0] + _BRADFORD[2][1] * wd[1] + _BRADFORD[2][2] * wd[2]

    r0, r1, r2 = cd0 / cs0, cd1 / cs1, cd2 / cs2
    prod = r0 * r1 * r2
    if not (prod > 0.0 and math.isfinite(prod)):
        raise InvalidWhiteError("白点适配锥响应比值异常，无法构造适配矩阵")
    g = math.cbrt(prod)  # 几何均值，归一化后对角元乘积为 1
    d0, d1, d2 = r0 / g, r1 / g, r2 / g

    # A = M_B^-1 · diag(d0,d1,d2) · M_B，det(A) = d0·d1·d2 = 1
    # 显式展开：A[i][j] = Σ_k invB[i][k] · d_k · B[k][j]
    inv = _BRADFORD_INV
    b = _BRADFORD
    return tuple(
        tuple(
            inv[i][0] * d0 * b[0][j]
            + inv[i][1] * d1 * b[1][j]
            + inv[i][2] * d2 * b[2][j]
            for j in range(3)
        )
        for i in range(3)
    )


# ---------------------------------------------------------------------------
# 主类
# ---------------------------------------------------------------------------


class Primaries:
    """三原色 + 白点定义，提供 RGB↔XYZ 矩阵与白点适配。

    参数 :
        primaries: 三个原色的 (x, y) 色品坐标，形如 ``((xr, yr), ...)``。
        white: 白点 (xw, yw) 色品坐标。
    """

    def __init__(self, primaries, white):
        # ---- 校验原色结构 ----
        if isinstance(primaries, (str, bytes)) or not hasattr(primaries, "__len__"):
            raise InvalidPrimariesError("primaries 必须是含 3 个 (x, y) 点的序列")
        if len(primaries) != 3:
            raise InvalidPrimariesError(
                "必须提供恰好 3 个原色，实际 %d 个" % len(primaries)
            )

        points = []
        for idx, pt in enumerate(primaries):
            x, y = _xy_pair(pt, InvalidPrimariesError, "第 %d 个原色" % idx)
            _valid_chromaticity(x, y, InvalidPrimariesError, "第 %d 个原色" % idx)
            points.append((x, y))

        # ---- 校验白点 ----
        wx, wy = _xy_pair(white, InvalidWhiteError, "白点 white")
        _valid_chromaticity(wx, wy, InvalidWhiteError, "白点 white")

        # ---- 三角形不得退化（面积解析式，鞋带公式）----
        (xr, yr), (xg, yg), (xb, yb) = points
        area = 0.5 * abs(
            xr * (yg - yb) + xg * (yb - yr) + xb * (yr - yg)
        )
        if area <= _EPS:
            raise InvalidPrimariesError("三原色共线，原色三角形退化")

        self._primaries = tuple(points)
        self._white = (wx, wy)
        self._area = float(area)

        # ---- 构造 RGB -> XYZ 矩阵 ----
        # 每个原色按 Y=1 转 XYZ 作为列向量 P_i，求缩放系数 S 使 P·S = W。
        columns = [_white_xyz(p) for p in points]
        base = tuple(
            tuple(columns[c][r] for c in range(3)) for r in range(3)
        )
        try:
            scales = _solve3(base, _white_xyz(self._white))
        except ZeroDivisionError as exc:
            raise InvalidPrimariesError("原色矩阵奇异，无法求解缩放系数") from exc

        fwd = tuple(
            tuple(base[r][c] * scales[c] for c in range(3)) for r in range(3)
        )
        try:
            inv = _invert3(fwd)
        except ZeroDivisionError as exc:
            raise InvalidPrimariesError("原色矩阵奇异，无法求逆") from exc

        self._fwd = fwd
        self._inv = inv

    # -- 基本属性 ----------------------------------------------------------

    @property
    def primaries(self):
        return self._primaries

    @property
    def white(self):
        return self._white

    def area(self):
        """原色三角形在 xy 色品图上的面积（鞋带解析式），返回 float。"""
        return self._area

    # -- 矩阵 --------------------------------------------------------------

    def matrix(self, inverse=False):
        """RGB→XYZ 矩阵（``inverse=True`` 时返回 XYZ→RGB 逆矩阵）。

        返回新的 ``list[list[float]]``，调用方修改不会影响内部状态。
        """
        src = self._inv if inverse else self._fwd
        return [list(row) for row in src]

    def inverse_matrix(self):
        """XYZ→RGB 逆矩阵，返回新的 ``list[list[float]]``。"""
        return self.matrix(inverse=True)

    # -- 向量转换 ----------------------------------------------------------

    @staticmethod
    def _check_vector(v, name):
        if isinstance(v, (str, bytes)) or not hasattr(v, "__len__"):
            raise InvalidRGBError("%s 必须是含 3 个实数的序列" % name)
        if len(v) != 3:
            raise InvalidRGBError(
                "%s 必须恰好包含 3 个分量，实际 %d 个" % (name, len(v))
            )
        if not all(_is_real(c) for c in v):
            raise InvalidRGBError("%s 的分量必须是有限实数（不允许 NaN/Inf）" % name)
        return float(v[0]), float(v[1]), float(v[2])

    def to_xyz(self, rgb):
        """线性 RGB 三通道 -> XYZ 三刺激值，返回 tuple。"""
        r, g, b = self._check_vector(rgb, "rgb")
        (m00, m01, m02), (m10, m11, m12), (m20, m21, m22) = self._fwd
        return (
            m00 * r + m01 * g + m02 * b,
            m10 * r + m11 * g + m12 * b,
            m20 * r + m21 * g + m22 * b,
        )

    def from_xyz(self, xyz):
        """XYZ 三刺激值 -> 线性 RGB 三通道，返回 tuple。"""
        x, y, z = self._check_vector(xyz, "xyz")
        (m00, m01, m02), (m10, m11, m12), (m20, m21, m22) = self._inv
        return (
            m00 * x + m01 * y + m02 * z,
            m10 * x + m11 * y + m12 * z,
            m20 * x + m21 * y + m22 * z,
        )

    # -- 白点适配 ----------------------------------------------------------

    def _adapt_matrix(self, src_white, dst_white):
        """Bradford von Kries 适配矩阵，行列式几何均值归一化为 1（结果缓存）。"""
        sx, sy = _xy_pair(src_white, InvalidWhiteError, "源白点 src_white")
        dx, dy = _xy_pair(dst_white, InvalidWhiteError, "目标白点 dst_white")
        _valid_chromaticity(sx, sy, InvalidWhiteError, "源白点 src_white")
        _valid_chromaticity(dx, dy, InvalidWhiteError, "目标白点 dst_white")
        return _bradford_adapt_unit(sx, sy, dx, dy)

    def adapt(self, src_white, dst_white):
        """构造白点适配矩阵（3x3），返回 ``list[list[float]]``。"""
        matrix = self._adapt_matrix(src_white, dst_white)
        return [list(row) for row in matrix]

    def adapt_det(self, src_white, dst_white):
        """适配矩阵的行列式（构造上等于 1）。"""
        return _det3(self._adapt_matrix(src_white, dst_white))

    def adapt_point(self, point, src_white, dst_white):
        """对单个 XYZ 三向量施加白点适配，返回 tuple。"""
        x, y, z = self._check_vector(point, "point")
        matrix = self._adapt_matrix(src_white, dst_white)
        return _matvec(matrix, (x, y, z))
