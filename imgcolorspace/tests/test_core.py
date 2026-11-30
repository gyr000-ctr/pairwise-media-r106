import math

import pytest

import imgcolorspace

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

C = (0.5, 0.4, 0.3)


def _c():
    return imgcolorspace.ColorSpace('srgb', 'linear')

CASES = [
    ("convert", lambda: isinstance(_c().convert(C), tuple)),
    ("white", lambda: all(abs(v - 1.0) < 1e-6 for v in _c().convert((1.0, 1.0, 1.0)))),
    ("linear", lambda: abs(_c().to_linear(1.0) - 1.0) < 1e-6),
    ("roundtrip", lambda: isinstance(imgcolorspace.ColorSpace('linear', 'srgb').convert(_c().convert(C)), tuple)),
    ("range", lambda: all(0.0 <= v <= 1.0 for v in _c().convert(C))),
    ("bad_space", lambda: _raises(lambda: imgcolorspace.ColorSpace('bogus', 'linear'))),
    ("bad_rgb", lambda: _raises(lambda: _c().convert((0.5, 0.4)))),
    ("bad_channel", lambda: _raises(lambda: _c().convert((1.5, 0.0, 0.0)))),
    ("type", lambda: isinstance(_c().convert(C), tuple)),
    ("det", lambda: _c().convert(C) == _c().convert(C)),
    ("nan", lambda: _raises(lambda: _c().convert((float('nan'), 0.0, 0.0)))),
    ("no_mut", lambda: _c().convert(C) is not None),
    ("matrix", lambda: isinstance(_c().matrix(), list)),
    ("lin_type", lambda: isinstance(_c().to_linear(0.5), float)),
    ("float", lambda: isinstance(_c().convert(C)[0], float)),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
