import math

import pytest

import imgoutofgamut

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

C = (1.2, 0.4, 0.3)


def _o():
    return imgoutofgamut.OutOfGamut(1.0)

CASES = [
    ("oog", lambda: _o().is_oog(C) is True),
    ("inside", lambda: _o().is_oog((0.5, 0.4, 0.3)) is False),
    ("compress", lambda: all(0.0 <= v <= 1.0 for v in _o().compress(C))),
    ("unchanged", lambda: _o().compress((0.5, 0.4, 0.3)) == (0.5, 0.4, 0.3)),
    ("hue", lambda: _o().hue_delta(C) <= 0.5),
    ("bad_limit", lambda: _raises(lambda: imgoutofgamut.OutOfGamut(0.0))),
    ("bad_rgb", lambda: _raises(lambda: _o().is_oog((1.0, 0.0)))),
    ("bad_neg", lambda: _raises(lambda: _o().is_oog((-0.1, 0.0, 0.0)))),
    ("type", lambda: isinstance(_o().is_oog(C), bool)),
    ("det", lambda: _o().compress(C) == _o().compress(C)),
    ("nan", lambda: _raises(lambda: _o().is_oog((float('nan'), 0.0, 0.0)))),
    ("no_mut", lambda: _o().compress(C) is not None),
    ("comp_type", lambda: isinstance(_o().compress(C), tuple)),
    ("hue_type", lambda: isinstance(_o().hue_delta(C), float)),
    ("float", lambda: isinstance(_o().compress(C)[0], float)),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
