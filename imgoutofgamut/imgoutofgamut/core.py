"""imgoutofgamut 核心 API（仅标准库）。

约定：

* RGB 三元组使用归一化浮点通道，每个通道均为有限、非负的数；
* 越界判定为逐通道与色域上限比较 ``max(rgb) > limit``；
* 回压采用按比例缩放（沿原点方向），因此色相保持不变，
  且缩放后最大值恰为 ``limit``，所有通道落在 ``[0, limit] ⊆ [0, 1]``；
* 未越界像素原样返回（数值逐一不变）；
* 非法色域上限（非数值 / 非有限 / ≤0 / >1）抛出不同信息的 ``ValueError``。
"""

import math

__all__ = ["OutOfGamut"]

# 归一化 RGB 的色域上限不会超过 1；上限 > 1 时无法保证回压结果 ∈[0, 1]。
_MAX_LIMIT = 1.0
_INF = float("inf")


def _coerce_limit(limit):
    """校验并转换色域上限，非法值给出可区分的错误信息。"""
    if isinstance(limit, bool) or not isinstance(limit, (int, float)):
        raise ValueError(
            "invalid gamut limit: expected a real number, got %r" % (limit,)
        )
    value = float(limit)
    if not math.isfinite(value):
        raise ValueError(
            "invalid gamut limit: must be finite, got %r" % (limit,)
        )
    if value <= 0.0:
        raise ValueError(
            "invalid gamut limit: must be greater than 0, got %r" % (limit,)
        )
    if value > _MAX_LIMIT:
        raise ValueError(
            "invalid gamut limit: must not exceed 1, got %r" % (limit,)
        )
    return value


def _coerce_rgb(rgb):
    """校验 RGB 三元组并转换为三个 float。"""
    if isinstance(rgb, (str, bytes, bytearray)):
        raise ValueError("rgb must be a sequence of 3 numbers, got %r" % (rgb,))
    try:
        values = tuple(rgb)
    except TypeError:
        raise ValueError(
            "rgb must be a sequence of 3 numbers, got %r" % (rgb,)
        ) from None
    if len(values) != 3:
        raise ValueError(
            "rgb must have exactly 3 channels, got %d" % (len(values),)
        )
    out = []
    for channel in values:
        if isinstance(channel, bool) or not isinstance(channel, (int, float)):
            raise ValueError(
                "rgb channels must be real numbers, got %r" % (channel,)
            )
        value = float(channel)
        if not math.isfinite(value):
            raise ValueError(
                "rgb channels must be finite, got %r" % (channel,)
            )
        if value < 0.0:
            raise ValueError(
                "rgb channels must be non-negative, got %r" % (channel,)
            )
        out.append(value)
    return out[0], out[1], out[2]


def _hue(r, g, b):
    """返回色相（度，[0, 360)）；无彩色返回 None。"""
    maximum = r if r >= g else g
    if b > maximum:
        maximum = b
    minimum = r if r <= g else g
    if b < minimum:
        minimum = b
    delta = maximum - minimum
    if delta == 0.0:
        return None
    if maximum == r:
        hue = ((g - b) / delta) % 6.0
    elif maximum == g:
        hue = (b - r) / delta + 2.0
    else:
        hue = (r - g) / delta + 4.0
    return hue * 60.0


class OutOfGamut:
    """基于色域上限的越界检测与按比例回压。"""

    __slots__ = ("_limit",)

    def __init__(self, limit):
        """构造；``limit`` 必须是 (0, 1] 内的有限实数。"""
        self._limit = _coerce_limit(limit)

    @property
    def limit(self):
        """色域上限（只读）。"""
        return self._limit

    def is_oog(self, rgb):
        """判断像素是否越界（任一通道大于上限）。"""
        r, g, b = _coerce_rgb(rgb)
        limit = self._limit
        return bool(r > limit or g > limit or b > limit)

    def compress(self, rgb):
        """回压像素：越界时按比例缩放至上限，保持色相。"""
        r, g, b = _coerce_rgb(rgb)
        limit = self._limit
        if r <= limit and g <= limit and b <= limit:
            # 未越界：逐通道原样返回。
            return (r, g, b)

        maximum = r if r >= g else g
        if b > maximum:
            maximum = b
        scale = limit / maximum
        # 非负输入 + 正比例因子 ⇒ 结果非负；仅需防止浮点舍入略超上限。
        out_r = r * scale
        out_g = g * scale
        out_b = b * scale
        if out_r > limit:
            out_r = limit
        if out_g > limit:
            out_g = limit
        if out_b > limit:
            out_b = limit
        return (out_r, out_g, out_b)

    def hue_delta(self, rgb):
        """回压前后色相变化（度）。"""
        r, g, b = _coerce_rgb(rgb)
        out_r, out_g, out_b = self.compress((r, g, b))
        before = _hue(r, g, b)
        after = _hue(out_r, out_g, out_b)
        if before is None or after is None:
            # 无彩色像素色相未定义；按比例缩放不改变其无彩色性质。
            return 0.0
        delta = abs(before - after) % 360.0
        if delta > 180.0:
            delta = 360.0 - delta
        return float(delta)

    # ---- 批量（图像）接口：避免逐像素调用开销 ----

    def compress_image(self, image):
        """批量回压。

        接受两种结构：

        * 扁平像素序列 ``[(r, g, b), ...]`` → 返回等长元组列表；
        * 行序列 ``[[(r, g, b), ...], ...]`` → 返回同构的二维列表。

        批量路径同样校验数据（负数 / 非有限 / 非法通道数均报错），
        但把校验内联在循环中以满足大图吞吐要求。
        """
        pixels = list(image)
        if not pixels:
            return []
        if _is_pixel(pixels[0]):
            # 扁平像素序列。
            return [self._compress_pixel_fast(px) for px in pixels]
        # 行序列。
        result = []
        for row in pixels:
            if _is_pixel(row):
                # 单行本身就是一个像素序列时仍按一行处理。
                result.append([self._compress_pixel_fast(row)])
                continue
            result.append([self._compress_pixel_fast(px) for px in row])
        return result

    # 兼容常见命名。
    apply = compress_image

    def is_oog_image(self, image):
        """批量越界检测，返回与 ``compress_image`` 同构的布尔结构。"""
        pixels = list(image)
        if not pixels:
            return []
        if _is_pixel(pixels[0]):
            return [self.is_oog(px) for px in pixels]
        return [[self.is_oog(px) for px in row] for row in pixels]

    def _compress_pixel_fast(self, px):
        limit = self._limit
        if isinstance(px, tuple) and len(px) == 3:
            r, g, b = px
        elif isinstance(px, (str, bytes, bytearray)):
            raise ValueError("rgb must be a sequence of 3 numbers, got %r" % (px,))
        else:
            try:
                r, g, b = px
            except (TypeError, ValueError):
                raise ValueError(
                    "rgb must be a sequence of 3 numbers, got %r" % (px,)
                ) from None
        r_type = type(r)
        g_type = type(g)
        b_type = type(b)
        if (
            (r_type is not float and r_type is not int)
            or (g_type is not float and g_type is not int)
            or (b_type is not float and b_type is not int)
        ):
            raise ValueError("rgb channels must be real numbers, got %r" % (px,))
        if r < 0.0 or g < 0.0 or b < 0.0:
            raise ValueError("rgb channels must be non-negative, got %r" % (px,))
        maximum = r if r >= g else g
        if b > maximum:
            maximum = b
        if maximum != maximum:  # NaN 自身比较不等
            raise ValueError("rgb channels must be finite, got %r" % (px,))
        if maximum > limit:
            if maximum == _INF:
                raise ValueError("rgb channels must be finite, got %r" % (px,))
            r = float(r)
            g = float(g)
            b = float(b)
            scale = limit / maximum
            out_r = r * scale
            out_g = g * scale
            out_b = b * scale
            # 非负输入 + 正比例因子 ⇒ 结果非负；仅防止舍入略超上限。
            if out_r > limit:
                out_r = limit
            if out_g > limit:
                out_g = limit
            if out_b > limit:
                out_b = limit
            return (out_r, out_g, out_b)
        # 未越界：保持数值不变，仅把 int 通道规范为 float。
        if r_type is float and g_type is float and b_type is float:
            return (r, g, b)
        return (float(r), float(g), float(b))


def _is_pixel(value):
    """判断 ``value`` 是否形如 ``(r, g, b)`` 三元组。"""
    if isinstance(value, (str, bytes, bytearray)):
        return False
    try:
        return len(value) == 3 and all(_is_channel(c) for c in value)
    except TypeError:
        return False


def _is_channel(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)
