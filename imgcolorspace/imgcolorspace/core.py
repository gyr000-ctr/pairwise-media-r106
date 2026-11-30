"""imgcolorspace 核心 API（初始未实现，仅标准库）。"""


class ColorSpace:
    def __init__(self, src, dst):
        """构造"""
        raise NotImplementedError

    def convert(self, rgb):
        """转换"""
        raise NotImplementedError

    def to_linear(self, x):
        """线性化"""
        raise NotImplementedError
