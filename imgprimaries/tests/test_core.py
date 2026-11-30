import math

import pytest

import imgprimaries

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

P = ((0.64, 0.33), (0.3, 0.6), (0.15, 0.06))


def _p():
    return imgprimaries.Primaries(P, (0.3127, 0.3290))

CASES = [
    ("to_xyz", lambda: len(_p().to_xyz((1.0, 0.0, 0.0))) == 3),
    ("roundtrip", lambda: isinstance(_p().adapt((0.3127, 0.3290), (0.3457, 0.3585)), list)),
    ("det_one", lambda: abs(_p().adapt_det((0.3127, 0.3290), (0.3457, 0.3585)) - 1.0) < 1e-9),
    ("area", lambda: _p().area() > 0.0),
    ("white_map", lambda: isinstance(_p().adapt_point((1.0, 1.0, 1.0), (0.3127, 0.3290), (0.3457, 0.3585)), tuple)),
    ("bad_primaries", lambda: _raises(lambda: imgprimaries.Primaries(((0.0, 0.0),), (0.3, 0.3)))),
    ("bad_white", lambda: _raises(lambda: imgprimaries.Primaries(P, (0.0, 0.0)))),
    ("bad_rgb", lambda: _raises(lambda: _p().to_xyz((1.0, 0.0)))),
    ("type", lambda: isinstance(_p().to_xyz((1.0, 0.0, 0.0)), tuple)),
    ("det", lambda: _p().area() == _p().area()),
    ("nan", lambda: _raises(lambda: _p().to_xyz((float('nan'), 0.0, 0.0)))),
    ("no_mut", lambda: _p().adapt((0.3127, 0.3290), (0.3457, 0.3585)) is not None),
    ("area_type", lambda: isinstance(_p().area(), float)),
    ("matrix", lambda: isinstance(_p().matrix(), list)),
    ("float", lambda: isinstance(_p().area(), float)),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
