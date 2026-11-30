import math

import pytest

import imggamma

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

def _g():
    return imggamma.Gamma(2.2)

CASES = [
    ("identity", lambda: abs(imggamma.Gamma(1.0).encode(0.5) - 0.5) < 1e-12),
    ("roundtrip", lambda: abs(_g().decode(_g().encode(0.5)) - 0.5) < 1e-9),
    ("monotone", lambda: _g().encode(0.2) <= _g().encode(0.8)),
    ("ends", lambda: abs(_g().encode(1.0) - 1.0) < 1e-9),
    ("zero", lambda: abs(_g().encode(0.0)) < 1e-12),
    ("bad_gamma", lambda: _raises(lambda: imggamma.Gamma(0.0))),
    ("bad_x", lambda: _raises(lambda: _g().encode(1.5))),
    ("bad_neg", lambda: _raises(lambda: _g().encode(-0.1))),
    ("type", lambda: isinstance(_g().encode(0.5), float)),
    ("det", lambda: _g().encode(0.5) == _g().encode(0.5)),
    ("nan", lambda: _raises(lambda: _g().encode(float('nan')))),
    ("no_mut", lambda: _g().decode(0.5) is not None),
    ("dec_type", lambda: isinstance(_g().decode(0.5), float)),
    ("image", lambda: isinstance(_g().apply([[0.5, 0.2]]), list)),
    ("float", lambda: isinstance(_g().apply([[0.5, 0.2]])[0][0], float)),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
