"""imgprimaries 核心 API（初始未实现，仅标准库）。"""


class Primaries:
    def __init__(self, primaries, white):
        """构造"""
        raise NotImplementedError

    def to_xyz(self, rgb):
        """转 XYZ"""
        raise NotImplementedError

    def adapt(self, src_white, dst_white):
        """白点适配"""
        raise NotImplementedError
