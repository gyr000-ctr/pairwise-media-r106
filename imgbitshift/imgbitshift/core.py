"""imgbitshift 核心 API（初始未实现，仅标准库）。"""


class BitShift:
    def __init__(self, src_bits, dst_bits, dither):
        """构造"""
        raise NotImplementedError

    def step(self):
        """量化步长"""
        raise NotImplementedError

    def quantize(self, x):
        """量化"""
        raise NotImplementedError
