"""imgbitshift 核心 API（仅使用 Python 标准库）。

位深转换：最近偶数取整（四舍六入五成双）+ 确定性抖动。

约定
----
* 采样值以浮点数表示，取值范围 ``[0.0, 1.0]``。
* 目标位深的量化网格为 ``k / (2**dst_bits - 1)``，``k = 0 .. 2**dst_bits - 1``。
* 量化步长 ``step() == 1.0 / (2**dst_bits - 1)``。
* 取整采用"最近偶数"规则（银行家舍入），恰好落在两个网格点中点时
  取偶数下标 ``k`` 所对应的网格点。
* 抖动为确定性模式：相邻采样依次加上 ``+step/2``、``-step/2``，
  一个完整周期内抖动量均值为零，因此整周期内量化误差均值为零。
* 当 ``src_bits == dst_bits`` 时转换是恒等映射（不做任何取整）。
"""

__all__ = [
    "BitShift",
    "BitDepthError",
    "InvalidSourceBitDepth",
    "InvalidDestinationBitDepth",
    "MAX_BITS",
]

#: 支持的最大位深。``1/(2**bits - 1)`` 在 32 位以内都能以双精度精确求值。
MAX_BITS = 32


class BitDepthError(ValueError):
    """非法位深参数的基类。"""


class InvalidSourceBitDepth(BitDepthError):
    """源位深非法。"""


class InvalidDestinationBitDepth(BitDepthError):
    """目标位深非法。"""


def _check_bits(value, exc_type, role):
    if isinstance(value, bool) or not isinstance(value, int):
        raise exc_type(
            "%s bit depth must be an integer between 1 and %d, got %r"
            % (role, MAX_BITS, value)
        )
    if not 1 <= value <= MAX_BITS:
        raise exc_type(
            "%s bit depth must be between 1 and %d, got %d"
            % (role, MAX_BITS, value)
        )
    return value


class BitShift:
    """在 ``src_bits`` 与 ``dst_bits`` 之间转换采样值。"""

    def __init__(self, src_bits, dst_bits, dither):
        self.src_bits = _check_bits(
            src_bits, InvalidSourceBitDepth, "source"
        )
        self.dst_bits = _check_bits(
            dst_bits, InvalidDestinationBitDepth, "destination"
        )
        self.dither = bool(dither)

        levels = (1 << self.dst_bits) - 1
        self._levels = float(levels)
        self._inverse = 1.0 / levels
        self._step = 1.0 / levels
        self._half_step = 0.5 * self._step
        # 同一位深之间的转换不引入量化误差。
        self._identity = self.src_bits == self.dst_bits

    # ------------------------------------------------------------------
    # 基本属性
    # ------------------------------------------------------------------
    def step(self):
        """量化步长 ``1.0 / (2**dst_bits - 1)``。"""
        return self._step

    # ------------------------------------------------------------------
    # 取值校验
    # ------------------------------------------------------------------
    @staticmethod
    def _check_value(x):
        """校验并返回 ``x`` 的浮点形式。

        非法输入统一抛出 :class:`ValueError`：
        非数值类型、NaN、无穷以及超出 ``[0.0, 1.0]`` 的值。
        """
        if isinstance(x, bool) or not isinstance(x, (int, float)):
            raise ValueError("sample value must be a real number, got %r" % (x,))
        v = float(x)
        if not 0.0 <= v <= 1.0:  # NaN / +-inf 也会落到这里
            raise ValueError(
                "sample value must be within [0.0, 1.0], got %r" % (x,)
            )
        return v

    # ------------------------------------------------------------------
    # 量化
    # ------------------------------------------------------------------
    def _round_scaled(self, scaled):
        """把已乘上 ``levels`` 的值按最近偶数取整并映射回单位区间。"""
        k = round(scaled)  # Python 的 round() 对恰好 .5 采用最近偶数
        if k < 0:
            k = 0
        elif k > self._levels:
            k = self._levels
        return k * self._inverse

    def quantize(self, x):
        """把单个采样值量化到目标位深网格。

        * 恒等转换（``src_bits == dst_bits``）原样返回 ``x``。
        * 未启用抖动时按最近偶数取整。
        * 启用抖动时对单个独立取值施加 ``+step/2`` 的确定性相位；
          成批处理（:meth:`apply` / :meth:`dither_mean`）会在相邻采样间
          交替使用 ``+step/2`` 与 ``-step/2``，以保证抖动均值为零。
        """
        v = self._check_value(x)
        if self._identity:
            return v
        if self.dither:
            return self._round_scaled(v * self._levels + self._half_step)
        return self._round_scaled(v * self._levels)

    # ------------------------------------------------------------------
    # 抖动统计 / 批量转换
    # ------------------------------------------------------------------
    def dither_mean(self, values):
        """返回对 ``values`` 逐个量化后的带符号量化误差的均值。

        未启用抖动时误差为最近偶数取整误差；启用抖动时按
        ``+step/2, -step/2, +step/2, ...`` 交替施加抖动量。
        因此序列长度为偶数且取值对齐网格（例如全为 ``0.5``）时，
        均值严格为零。
        """
        checked = [self._check_value(v) for v in values]
        n = len(checked)
        if n == 0:
            return 0.0
        if self._identity:
            return 0.0
        if not self.dither:
            total = 0.0
            for v in checked:
                total += self._round_scaled(v * self._levels) - v
            return total / n
        total = 0.0
        levels = self._levels
        half = self._half_step
        sign = 1.0
        for v in checked:
            total += self._round_scaled(v * levels + sign * half) - v
            sign = -sign
        return total / n

    def apply(self, image):
        """对整个图像（``[[v, ...], ...]``，或扁平 ``[v, ...]``）量化。

        返回与输入形状相同的 ``list``，元素均为 ``float``。
        """
        if not isinstance(image, list):
            raise ValueError("image must be a list of rows (list of floats)")
        if not image:
            return []

        check = self._check_value
        levels = self._levels
        inv = self._inverse
        round_ = round

        if isinstance(image[0], list):
            out = []
            if self._identity:
                for row in image:
                    if not isinstance(row, list):
                        raise ValueError("each image row must be a list")
                    out.append([check(v) for v in row])
                return out
            if not self.dither:
                for row in image:
                    if not isinstance(row, list):
                        raise ValueError("each image row must be a list")
                    out.append(
                        [round_(check(v) * levels) * inv for v in row]
                    )
                return out
            half = self._half_step
            sign = 1.0
            for row in image:
                if not isinstance(row, list):
                    raise ValueError("each image row must be a list")
                result = []
                append = result.append
                for v in row:
                    scaled = check(v) * levels + sign * half
                    k = round_(scaled)
                    if k < 0:
                        k = 0
                    elif k > levels:
                        k = levels
                    append(k * inv)
                    sign = -sign
                out.append(result)
            return out

        # 扁平图像
        if self._identity:
            return [check(v) for v in image]
        if not self.dither:
            return [round_(check(v) * levels) * inv for v in image]
        out = []
        append = out.append
        half = self._half_step
        sign = 1.0
        for v in image:
            scaled = check(v) * levels + sign * half
            k = round_(scaled)
            if k < 0:
                k = 0
            elif k > levels:
                k = levels
            append(k * inv)
            sign = -sign
        return out
