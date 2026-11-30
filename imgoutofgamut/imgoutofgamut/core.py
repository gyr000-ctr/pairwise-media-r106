"""imgoutofgamut 核心 API（初始未实现，仅标准库）。"""


class OutOfGamut:
    def __init__(self, limit):
        """构造"""
        raise NotImplementedError

    def is_oog(self, rgb):
        """是否越界"""
        raise NotImplementedError

    def compress(self, rgb):
        """回压"""
        raise NotImplementedError
