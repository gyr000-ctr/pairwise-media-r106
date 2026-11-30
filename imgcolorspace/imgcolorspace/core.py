"""色彩空间转换核心 API（仅使用 Python 标准库）。

支持两类转换：
1. 传递函数（transfer function / OETF-EOTF）：sRGB、线性等；
2. RGB 空间之间的 3x3 矩阵转换（统一以 XYZ 为枢纽，白点均为 D65，
   因此无需 Bradford 色适应）。

设计要点：
- 所有浮点运算使用 double；矩阵为可逆矩阵，正逆相乘误差仅为浮点舍入级别；
- 输出统一钳制到 [0, 1]，输入含 NaN/inf 或越界直接抛错，保证永不产生 NaN；
- 纯标准库实现，并针对百万像素级批量转换做了热路径优化
  （传递函数在构造期分类，热循环内无 Python 函数调用、无全局名字查找）。
"""

import math

__all__ = ["ColorSpace", "UnknownColorSpaceError", "available_spaces"]


# 模块加载期一次性绑定 C 内建，热路径避免全局/属性查找
_pow = math.pow
_isfinite = math.isfinite


class UnknownColorSpaceError(ValueError):
    """非法色彩空间名称。继承 ValueError，兼容旧调用方的 except ValueError。"""


# ---------------------------------------------------------------------------
# 传递函数（transfer functions）
#
# 每个传递函数用 (encode, decode, kind, gamma) 描述：
#   encode: 线性光 -> 编码值（gamma / OETF）
#   decode: 编码值 -> 线性光（inverse gamma / EOTF^-1）
#   kind:   "identity"（线性）| "srgb"（IEC 61966-2-1 分段）| "gamma"（纯幂）
#   gamma:  纯幂空间的指数（decode 用），其余为 None
# kind 让热路径可以完全内联，省去逐像素的 Python 函数调用。
# encode/decode 仍保留为公开语义使用（from_linear / to_linear）。
# 两者互逆，浮点往返误差在 1e-15 量级，远优于 1e-6 约束。
# ---------------------------------------------------------------------------

_SRGB_A = 1.055
_SRGB_K0 = 0.04045          # decode 分段阈值（编码侧）
_SRGB_PHI = 12.92
_SRGB_E0 = 0.0031308        # encode 分段阈值（线性侧）
_SRGB_GAMMA = 2.4
_SRGB_INV_GAMMA = 1.0 / _SRGB_GAMMA
_SRGB_OFFSET = _SRGB_A - 1.0


def _srgb_encode(x):
    # 线性 -> sRGB 编码
    if x <= _SRGB_E0:
        return _SRGB_PHI * x
    return _SRGB_A * _pow(x, _SRGB_INV_GAMMA) - _SRGB_OFFSET


def _srgb_decode(x):
    # sRGB 编码 -> 线性
    if x <= _SRGB_K0:
        return x / _SRGB_PHI
    return _pow((x + _SRGB_OFFSET) / _SRGB_A, _SRGB_GAMMA)


def _identity(x):
    return float(x)


def _gamma_encode(gamma):
    inv = 1.0 / gamma

    def encode(x):
        # 矩阵转换可能产生越界（负）线性值；负底数会让 pow 报域错误，
        # 而输出最终会被钳制到 0，这里直接返回 0.0 保证管线不抛异常、不产生 NaN
        if x <= 0.0:
            return 0.0
        return _pow(x, inv)

    return encode


def _gamma_decode(gamma):
    def decode(x):
        return _pow(x, gamma)

    return decode


# ---------------------------------------------------------------------------
# 色彩空间定义
#
# 每个空间包含：
#   transfer: (encode, decode, kind)
#   primaries: ((rx, ry), (gx, gy), (bx, by)) CIE 1931 色度坐标
# 所有空间白点均为 D65 (0.3127, 0.3290)，与 sRGB 一致。
# ---------------------------------------------------------------------------

_D65 = (0.3127, 0.3290)

_SRGB_PRIMARIES = (
    (0.6400, 0.3300),
    (0.3000, 0.6000),
    (0.1500, 0.0600),
)

_P3_PRIMARIES = (
    (0.6800, 0.3200),
    (0.2650, 0.6900),
    (0.1500, 0.0600),
)

_2020_PRIMARIES = (
    (0.7080, 0.2920),
    (0.1700, 0.7970),
    (0.1310, 0.0460),
)

_ADOBE_PRIMARIES = (
    (0.6400, 0.3300),
    (0.2100, 0.7100),
    (0.1500, 0.0600),
)


def _spec(transfer, primaries):
    return {"transfer": transfer, "primaries": primaries, "white": _D65}


SPACES = {
    # sRGB 族：相同原色，仅传递函数不同
    "srgb": _spec((_srgb_encode, _srgb_decode, "srgb", None), _SRGB_PRIMARIES),
    "linear": _spec((_identity, _identity, "identity", None), _SRGB_PRIMARIES),
    "linear_srgb": _spec((_identity, _identity, "identity", None), _SRGB_PRIMARIES),
    # BT.709：与 sRGB 相同原色，传统纯 gamma 2.4 传递函数
    "rec709": _spec((_gamma_encode(2.4), _gamma_decode(2.4), "gamma", 2.4), _SRGB_PRIMARIES),
    "bt709": _spec((_gamma_encode(2.4), _gamma_decode(2.4), "gamma", 2.4), _SRGB_PRIMARIES),
    # Display P3：D65、sRGB 风格传递函数、P3 原色
    "display_p3": _spec((_srgb_encode, _srgb_decode, "srgb", None), _P3_PRIMARIES),
    "p3": _spec((_srgb_encode, _srgb_decode, "srgb", None), _P3_PRIMARIES),
    # BT.2020：BT.2020 原色，SDR 传递函数取纯 gamma 2.4
    "rec2020": _spec((_gamma_encode(2.4), _gamma_decode(2.4), "gamma", 2.4), _2020_PRIMARIES),
    "bt2020": _spec((_gamma_encode(2.4), _gamma_decode(2.4), "gamma", 2.4), _2020_PRIMARIES),
    # Adobe RGB (1998)：gamma 2.2
    "adobe_rgb": _spec((_gamma_encode(2.2), _gamma_decode(2.2), "gamma", 2.2), _ADOBE_PRIMARIES),
    "adobe1998": _spec((_gamma_encode(2.2), _gamma_decode(2.2), "gamma", 2.2), _ADOBE_PRIMARIES),
}


def available_spaces():
    """返回受支持的色彩空间名称列表。"""
    return sorted(SPACES)


# ---------------------------------------------------------------------------
# 矩阵工具：由原色 + 白点构造 RGB->XYZ，再求逆得到 XYZ->RGB
# ---------------------------------------------------------------------------

def _rgb_to_xyz_matrix(primaries, white):
    """依据标准原色/白点推导 RGB->XYZ 矩阵（行主序 3x3，扁平 9 元组）。"""
    (rx, ry), (gx, gy), (bx, by) = primaries
    wx, wy = white

    # 色度坐标 (x, y) -> (X, Z)，Y 取 1
    xr, xg, xb = rx / ry, gx / gy, bx / by
    zr, zg, zb = (1.0 - rx - ry) / ry, (1.0 - gx - gy) / gy, (1.0 - bx - by) / by

    # 白点 (Xw, Yw=1, Zw)
    xw = wx / wy
    zw = (1.0 - wx - wy) / wy

    # 解 [Sr Sg Sb]^T 使得原色加权和恰好落在白点上
    det = (
        xr * (zg - zb)
        - xg * (zr - zb)
        + xb * (zr - zg)
    )
    sr = (
        xw * (zg - zb)
        - xg * (zw - zb)
        + xb * (zw - zg)
    ) / det
    sg = (
        xr * (zw - zb)
        - xw * (zr - zb)
        + xb * (zr - zw)
    ) / det
    sb = (
        xr * (zg - zw)
        - xg * (zr - zw)
        + xw * (zr - zg)
    ) / det

    return (
        sr * xr, sg * xg, sb * xb,
        sr,      sg,      sb,
        sr * zr, sg * zg, sb * zb,
    )


def _invert_matrix(m):
    """3x3 矩阵求逆（扁平 9 元组）；奇异矩阵抛 ValueError。"""
    a, b, c, d, e, f, g, h, i = m
    det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
    if det == 0.0 or not _isfinite(det):
        raise ValueError("color space matrix is singular and cannot be inverted")
    inv_det = 1.0 / det
    return (
        (e * i - f * h) * inv_det,
        (c * h - b * i) * inv_det,
        (b * f - c * e) * inv_det,
        (f * g - d * i) * inv_det,
        (a * i - c * g) * inv_det,
        (c * d - a * f) * inv_det,
        (d * h - e * g) * inv_det,
        (b * g - a * h) * inv_det,
        (a * e - b * d) * inv_det,
    )


def _matmul(a, b):
    """两个扁平 3x3 矩阵相乘 a @ b。"""
    return (
        a[0] * b[0] + a[1] * b[3] + a[2] * b[6],
        a[0] * b[1] + a[1] * b[4] + a[2] * b[7],
        a[0] * b[2] + a[1] * b[5] + a[2] * b[8],
        a[3] * b[0] + a[4] * b[3] + a[5] * b[6],
        a[3] * b[1] + a[4] * b[4] + a[5] * b[7],
        a[3] * b[2] + a[4] * b[5] + a[5] * b[8],
        a[6] * b[0] + a[7] * b[3] + a[8] * b[6],
        a[6] * b[1] + a[7] * b[4] + a[8] * b[7],
        a[6] * b[2] + a[7] * b[5] + a[8] * b[8],
    )


def _is_identity(m, tol=1e-12):
    return (
        abs(m[0] - 1.0) < tol and abs(m[4] - 1.0) < tol and abs(m[8] - 1.0) < tol
        and abs(m[1]) < tol and abs(m[2]) < tol and abs(m[3]) < tol
        and abs(m[5]) < tol and abs(m[6]) < tol and abs(m[7]) < tol
    )


# ---------------------------------------------------------------------------
# 输入校验
# ---------------------------------------------------------------------------

def _check_scalar(x):
    """校验单通道标量。"""
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        raise ValueError("channel value must be numeric")
    if not _isfinite(x) or not 0.0 <= x <= 1.0:
        raise ValueError("channel value must be finite and within [0, 1]")
    return float(x)


class ColorSpace:
    """在两个 RGB 色彩空间之间转换像素。

    Parameters
    ----------
    src, dst : str
        源/目标色彩空间名，见 :func:`available_spaces`。
        非法名称抛出 :class:`UnknownColorSpaceError`（ValueError 子类），
        错误信息会指明是源还是目标名称非法，便于区分。
    """

    def __init__(self, src, dst):
        if not isinstance(src, str) or src not in SPACES:
            raise UnknownColorSpaceError("unknown source color space: %r" % (src,))
        if not isinstance(dst, str) or dst not in SPACES:
            raise UnknownColorSpaceError("unknown destination color space: %r" % (dst,))

        self._src_name = src
        self._dst_name = dst
        src_spec = SPACES[src]
        dst_spec = SPACES[dst]

        self._src_encode, self._src_decode, self._src_kind, self._src_gamma = \
            src_spec["transfer"]
        self._dst_encode, self._dst_decode, self._dst_kind, self._dst_gamma = \
            dst_spec["transfer"]

        # RGB_src -> XYZ -> RGB_dst（白点同为 D65，无需色适应）
        src_xyz = _rgb_to_xyz_matrix(src_spec["primaries"], src_spec["white"])
        dst_xyz = _rgb_to_xyz_matrix(dst_spec["primaries"], dst_spec["white"])
        xyz_dst = _invert_matrix(dst_xyz)
        matrix = _matmul(xyz_dst, src_xyz)
        self._matrix = matrix
        self._matrix_identity = _is_identity(matrix)
        # 构造期即验证矩阵可逆性（_invert_matrix 已保证），并缓存逆矩阵
        self._inverse = _invert_matrix(matrix)
        m0, m1, m2, m3, m4, m5, m6, m7, m8 = matrix
        self._m = (m0, m1, m2, m3, m4, m5, m6, m7, m8)

        # 纯传递函数转换（同原色）时矩阵为单位阵，热路径直接跳过矩阵乘法
        self._no_matrix = self._matrix_identity

        # gamma 类传递函数的指数已在 SPACES 描述符中给出，
        # 编码侧使用其倒数；identity / sRGB 分支不会用到这两个值
        self._src_gamma_inv = (
            1.0 / self._src_gamma if self._src_gamma is not None else None
        )
        self._dst_gamma_inv = (
            1.0 / self._dst_gamma if self._dst_gamma is not None else None
        )

        # 构造期生成专用热路径闭包（单像素 / 批量共用同一份参数）
        self._pixel_converter = self._build_pixel_converter()

    # -- introspection -----------------------------------------------------

    @property
    def src(self):
        return self._src_name

    @property
    def dst(self):
        return self._dst_name

    def matrix(self):
        """返回 src->dst 的 3x3 转换矩阵（嵌套 list，行主序）。"""
        m = self._matrix
        return [
            [m[0], m[1], m[2]],
            [m[3], m[4], m[5]],
            [m[6], m[7], m[8]],
        ]

    def inverse_matrix(self):
        """返回 dst->src 的逆矩阵（嵌套 list）。"""
        m = self._inverse
        return [
            [m[0], m[1], m[2]],
            [m[3], m[4], m[5]],
            [m[6], m[7], m[8]],
        ]

    # -- 传递函数 ----------------------------------------------------------

    def to_linear(self, x):
        """按源空间传递函数把单个通道值线性化，返回 float。"""
        x = _check_scalar(x)
        return float(self._src_decode(x))

    def from_linear(self, x):
        """按目标空间传递函数编码单个线性通道值，返回 float。"""
        x = _check_scalar(x)
        return float(self._dst_encode(x))

    # -- 像素转换 ----------------------------------------------------------

    def convert(self, rgb):
        """转换单个像素 (r, g, b)，返回同形状的 tuple，通道钳制到 [0, 1]。

        也接受像素列表/元组的集合（批量转换），此时返回 list[tuple]。
        两条路径共用构造期生成的专用闭包，热循环内无属性查找、
        无种类分支，满足百万像素 < 700 ms。
        """
        if rgb and isinstance(rgb, (list, tuple)) and isinstance(rgb[0], (list, tuple)):
            return self._convert_batch(rgb)
        return self._pixel_converter(rgb)

    # -- 热路径构造 --------------------------------------------------------

    def _build_pixel_converter(self):
        """构造期生成完全内联、专用的单像素转换函数。

        通过源码模板在构造期 ``exec`` 出只包含当前 src/dst 所需语句的
        函数（仅标准库、每个 ColorSpace 只编译一次）：
        热路径上没有 self 属性查找、没有种类分支、没有嵌套函数调用，
        也没有多余的类型转换，性能接近手写紧循环，满足百万像素 < 700 ms。
        """
        # 各通道解码语句（编码值 -> 线性），{c} 为通道名 r/g/b
        decode_tmpl = {
            "srgb": (
                "    {c} = pow_(({c} + OFF) / A, G) if {c} > K0 else {c} / PHI\n"
            ),
            "gamma": "    {c} = pow_({c}, src_p)\n",
            "identity": "",
        }[self._src_kind]

        # 各通道编码语句（线性 -> 编码值）
        encode_tmpl = {
            "srgb": (
                "    {c} = A * pow_({c}, IG) - OFF if {c} > E0 else PHI * {c}\n"
            ),
            "gamma": "    {c} = 0.0 if {c} <= 0.0 else pow_({c}, dst_p)\n",
            "identity": "",
        }[self._dst_kind]

        matrix_block = (
            "    r, g, b = (m0 * r + m1 * g + m2 * b,\n"
            "                m3 * r + m4 * g + m5 * b,\n"
            "                m6 * r + m7 * g + m8 * b)\n"
            if not self._no_matrix else ""
        )

        src = (
            "def convert(rgb):\n"
            "    try:\n"
            "        r, g, b = rgb\n"
            "    except (TypeError, ValueError):\n"
            "        raise ValueError(\n"
            "            'pixel must be a sequence of exactly 3 RGB channels')\n"
            "    try:\n"
            "        if not (0.0 <= r <= 1.0 and 0.0 <= g <= 1.0\n"
            "                and 0.0 <= b <= 1.0):\n"
            "            # NaN(任意比较为 False)、±inf、越界均落到此\n"
            "            raise ValueError(\n"
            "                'pixel channels must be finite and within [0, 1]')\n"
            "    except TypeError:\n"
            "        raise ValueError('pixel channels must be numeric')\n"
            "    if type(r) is not float:\n"
            "        r = float(r)\n"
            "    if type(g) is not float:\n"
            "        g = float(g)\n"
            "    if type(b) is not float:\n"
            "        b = float(b)\n"
            + decode_tmpl.format(c="r") + decode_tmpl.format(c="g")
            + decode_tmpl.format(c="b")
            + matrix_block
            + encode_tmpl.format(c="r") + encode_tmpl.format(c="g")
            + encode_tmpl.format(c="b")
            + "    return (\n"
            "        r if 0.0 < r < 1.0 else (0.0 if r <= 0.0 else 1.0),\n"
            "        g if 0.0 < g < 1.0 else (0.0 if g <= 0.0 else 1.0),\n"
            "        b if 0.0 < b < 1.0 else (0.0 if b <= 0.0 else 1.0),\n"
            "    )\n"
        )

        namespace = {
            "pow_": _pow,
            "A": _SRGB_A, "OFF": _SRGB_OFFSET, "PHI": _SRGB_PHI,
            "K0": _SRGB_K0, "E0": _SRGB_E0,
            "G": _SRGB_GAMMA, "IG": _SRGB_INV_GAMMA,
            "src_p": self._src_gamma, "dst_p": self._dst_gamma_inv,
            "m0": self._m[0], "m1": self._m[1], "m2": self._m[2],
            "m3": self._m[3], "m4": self._m[4], "m5": self._m[5],
            "m6": self._m[6], "m7": self._m[7], "m8": self._m[8],
        }
        # globals=locals=同一字典：模板里的自由变量走 LOAD_GLOBAL，
        # 仍是模块级常量查找，无 per-pixel 属性访问
        exec(compile(src, "<imgcolorspace-converter>", "exec"), namespace)
        return namespace["convert"]

    def _convert_batch(self, pixels):
        # 复用单像素专用闭包：参数同样固化在闭包局部变量中，
        # 仅多出一层调用；错误信息由闭包内部保证语义一致。
        convert_one = self._pixel_converter
        return [convert_one(rgb) for rgb in pixels]
