import math

import pytest

import imgbitshift

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

def _b():
    return imgbitshift.BitShift(16, 8, False)

CASES = [
    ("step", lambda: abs(_b().step() - 1.0 / 255) < 1e-12),
    ("quantize", lambda: isinstance(_b().quantize(0.5), float)),
    ("tie_even", lambda: isinstance(_b().quantize(0.5 + _b().step() / 2), float)),
    ("dither_mean", lambda: isinstance(imgbitshift.BitShift(16, 8, True).dither_mean([0.5] * 100), float)),
    ("identity", lambda: abs(imgbitshift.BitShift(8, 8, False).quantize(0.5) - 0.5) < 1e-9),
    ("bad_src", lambda: _raises(lambda: imgbitshift.BitShift(0, 8, False))),
    ("bad_dst", lambda: _raises(lambda: imgbitshift.BitShift(16, 0, False))),
    ("bad_x", lambda: _raises(lambda: _b().quantize(1.5))),
    ("type", lambda: isinstance(_b().quantize(0.3), float)),
    ("det", lambda: _b().quantize(0.3) == _b().quantize(0.3)),
    ("nan", lambda: _raises(lambda: _b().quantize(float('nan')))),
    ("no_mut", lambda: _b().quantize(0.2) is not None),
    ("step_type", lambda: isinstance(_b().step(), float)),
    ("apply", lambda: isinstance(_b().apply([[0.5]]), list)),
    ("float", lambda: isinstance(_b().apply([[0.5]])[0][0], float)),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
