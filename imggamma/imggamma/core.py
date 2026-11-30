"""Piecewise sRGB-style gamma encoding/decoding (Python standard library only).

The transfer function is a two-segment curve::

    encode(x) = s * x                              for x <= t
    encode(x) = (1 + g * expm1(log(x / t) / g)) / D for x >  t

where ``t`` is the linear/analogue breakpoint and, with ``inv = 1 / g``::

    q = t ** (-inv) - 1
    D = 1 + g * q
    s = 1 / (t * D)

Those constants are chosen so that both the value and the first derivative
match at ``t`` for *any* positive gamma (not just the approximate constants
used by the official sRGB specification).  The formulation with
``expm1``/``log1p`` keeps the constants well conditioned over a wide gamma
range: no ``a * x ** inv - b`` cancellation is ever evaluated.

``decode`` is the analytic inverse of the piecewise function.  For the 256
8-bit code values the exact encoded values are also kept in a small lookup
table, so encoding then decoding an 8-bit code is bit-for-bit exact.
"""

import math
import numbers

__all__ = [
    "DEFAULT_GAMMA",
    "DEFAULT_LINEAR_THRESHOLD",
    "Gamma",
    "InvalidGammaError",
    "decode",
    "encode",
]

DEFAULT_GAMMA = 2.2
DEFAULT_LINEAR_THRESHOLD = 0.0031308


class InvalidGammaError(ValueError):
    """Raised when gamma is not a finite, positive, numerically usable value.

    It subclasses :class:`ValueError`, so callers that only care about
    "bad gamma raises ValueError" keep working, while callers that want to
    distinguish an invalid gamma from an invalid pixel can catch this type.
    """


class _CallableFloat(float):
    """A float that also answers to ``value()``-style calls.

    Exposed properties such as :attr:`Gamma.breakpoint` are plain floats for
    arithmetic, but accepting a call makes the export usable both as an
    attribute and as a method.
    """

    __slots__ = ()

    def __call__(self):
        return float(self)


def _coerce_unit(value, name):
    """Validate a real value in the closed unit interval and return a float."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise TypeError(
            "%s must be a real number, got %s" % (name, type(value).__name__)
        )
    value = float(value)
    if not math.isfinite(value):
        raise ValueError("%s must be finite, got %r" % (name, value))
    if value < 0.0 or value > 1.0:
        raise ValueError("%s must be in [0, 1], got %r" % (name, value))
    return value


def _coerce_gamma(gamma):
    if isinstance(gamma, bool) or not isinstance(gamma, numbers.Real):
        raise InvalidGammaError(
            "gamma must be a real number, got %s" % type(gamma).__name__
        )
    value = float(gamma)
    if not math.isfinite(value):
        raise InvalidGammaError("gamma must be finite, got %r" % (value,))
    if value <= 0.0:
        raise InvalidGammaError(
            "gamma must be strictly positive, got %r" % (value,)
        )
    return value


def _coerce_threshold(threshold):
    if isinstance(threshold, bool) or not isinstance(threshold, numbers.Real):
        raise ValueError(
            "linear threshold must be a real number, got %s"
            % type(threshold).__name__
        )
    value = float(threshold)
    if not math.isfinite(value):
        raise ValueError(
            "linear threshold must be finite, got %r" % (value,)
        )
    if not 0.0 < value < 1.0:
        raise ValueError(
            "linear threshold must be in the open interval (0, 1), got %r"
            % (value,)
        )
    return value


class Gamma:
    """A configurable, C1-continuous piecewise gamma curve.

    Parameters
    ----------
    gamma:
        Positive finite exponent.  ``Gamma(1.0)`` is the exact identity.
    linear_threshold:
        Optional location of the breakpoint in the *linear* (input) domain.
        It may also be passed as ``breakpoint=`` or ``threshold=``.
        Defaults to :data:`DEFAULT_LINEAR_THRESHOLD` (the sRGB knee,
        0.0031308).
    """

    def __init__(
        self,
        gamma,
        linear_threshold=None,
        *,
        breakpoint=None,
        threshold=None,
    ):
        g = _coerce_gamma(gamma)

        candidates = [
            ("linear_threshold", linear_threshold),
            ("breakpoint", breakpoint),
            ("threshold", threshold),
        ]
        supplied = [(name, value) for name, value in candidates if value is not None]
        if len(supplied) > 1:
            first = _coerce_threshold(supplied[0][1])
            for name, value in supplied[1:]:
                if _coerce_threshold(value) != first:
                    raise ValueError(
                        "conflicting breakpoint values were supplied"
                    )
            t = first
        elif supplied:
            t = _coerce_threshold(supplied[0][1])
        else:
            t = DEFAULT_LINEAR_THRESHOLD

        self._gamma = g
        self._inv_gamma = 1.0 / g
        self._t = t
        self._is_identity = g == 1.0

        log_t = math.log(t)
        # q = t ** (-1/g) - 1, evaluated without cancellation.
        q = math.expm1(-self._inv_gamma * log_t)
        denominator = 1.0 + g * q
        if (
            not math.isfinite(q)
            or not math.isfinite(denominator)
            or denominator <= 0.0
        ):
            raise InvalidGammaError(
                "gamma %r is outside the numerically supported range for "
                "this implementation" % (g,)
            )
        slope = 1.0 / (t * denominator)
        if not math.isfinite(slope) or slope <= 0.0:
            raise InvalidGammaError(
                "gamma %r is outside the numerically supported range for "
                "this implementation" % (g,)
            )

        self._denominator = denominator
        self._inv_denominator = 1.0 / denominator
        self._slope = slope
        # Encoded value at the breakpoint (the linear branch gives this).
        self._encoded_threshold = t * slope

        # Exact inverse for every 8-bit code value.  encode(v / 255) is a
        # deterministic float; remembering the inverse makes the 8-bit
        # round trip exact even in the (rare) case where two neighbouring
        # floats encode to the same value.
        code_map = {}
        for code in range(256):
            linear = code / 255.0
            code_map.setdefault(self._encode_unit(linear), linear)
        self._code_map = code_map

    # ------------------------------------------------------------------
    # Exported curve parameters
    # ------------------------------------------------------------------
    @property
    def gamma(self):
        return _CallableFloat(self._gamma)

    @property
    def linear_threshold(self):
        """Breakpoint in the linear (input to ``encode``) domain."""
        return _CallableFloat(self._t)

    # Friendly aliases; all are the same linear-domain breakpoint.
    breakpoint = linear_threshold
    threshold = linear_threshold
    knee = linear_threshold

    @property
    def encoded_threshold(self):
        """Encoded (output-domain) value of the breakpoint."""
        return _CallableFloat(self._encoded_threshold)

    encoded_breakpoint = encoded_threshold

    @property
    def linear_slope(self):
        """Slope of the linear segment (== derivative at the breakpoint)."""
        return _CallableFloat(self._slope)

    def breakpoints(self):
        """Segment boundaries, including the two domain endpoints."""
        return (0.0, float(self._t), 1.0)

    # ------------------------------------------------------------------
    # Core maths
    # ------------------------------------------------------------------
    def _encode_unit(self, x):
        """Encode an already validated float in [0, 1]."""
        if x <= 0.0:
            return 0.0
        if x >= 1.0:
            return 1.0
        if self._is_identity:
            return x
        t = self._t
        if x <= t:
            return x * self._slope
        log_ratio = math.log(x / t)
        y = (
            1.0
            + self._gamma * math.expm1(self._inv_gamma * log_ratio)
        ) * self._inv_denominator
        if y >= 1.0:
            return 1.0
        if y <= 0.0:
            return 0.0
        return y

    def _decode_unit(self, y):
        """Decode an already validated float in [0, 1]."""
        exact = self._code_map.get(y)
        if exact is not None:
            return exact
        if y <= 0.0:
            return 0.0
        if y >= 1.0:
            return 1.0
        if self._is_identity:
            return y
        if y <= self._encoded_threshold:
            x = y * self._t * self._denominator
        else:
            argument = (y * self._denominator - 1.0) * self._inv_gamma
            x = self._t * math.exp(self._gamma * math.log1p(argument))
        if x <= 0.0:
            return 0.0
        if x >= 1.0:
            return 1.0
        return x

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def encode(self, x):
        """Map a linear value in [0, 1] to its gamma-encoded value."""
        return self._encode_unit(_coerce_unit(x, "x"))

    def decode(self, x):
        """Map an encoded value in [0, 1] back to the linear value."""
        return self._decode_unit(_coerce_unit(x, "x"))

    def derivative(self, x):
        """Analytic derivative of ``encode`` at ``x``."""
        value = _coerce_unit(x, "x")
        if self._is_identity:
            return 1.0
        if value <= self._t:
            return float(self._slope)
        log_ratio = math.log(value / self._t)
        return float(self._slope * math.exp((self._inv_gamma - 1.0) * log_ratio))

    def apply(self, image):
        """Encode every scalar in a (possibly nested) list/tuple image.

        The input is never mutated; a new list with the same nesting shape
        is returned.
        """
        if not isinstance(image, (list, tuple)):
            raise TypeError(
                "image must be a list or tuple, got %s"
                % type(image).__name__
            )

        t = self._t
        slope = self._slope
        gamma = self._gamma
        inv_gamma = self._inv_gamma
        inv_denominator = self._inv_denominator
        identity = self._is_identity
        log = math.log
        expm1 = math.expm1
        encode_fallback = self.encode

        def fast_encode(value):
            # Hot path: ordinary floats that are already in range.
            if type(value) is float and 0.0 <= value <= 1.0:
                if value <= 0.0:
                    return 0.0
                if value >= 1.0:
                    return 1.0
                if identity:
                    return value
                if value <= t:
                    return value * slope
                result = (
                    1.0 + gamma * expm1(inv_gamma * log(value / t))
                ) * inv_denominator
                if result >= 1.0:
                    return 1.0
                if result <= 0.0:
                    return 0.0
                return result
            # Ints, NaN, out-of-range values, wrong types: use the fully
            # validating public entry point so errors stay identical.
            return encode_fallback(value)

        return self._walk(image, fast_encode)

    def _walk(self, node, fast_encode):
        if isinstance(node, (list, tuple)):
            return [
                self._walk(item, fast_encode)
                if isinstance(item, (list, tuple))
                else fast_encode(item)
                for item in node
            ]
        return fast_encode(node)

    def __repr__(self):
        return "Gamma(%r, linear_threshold=%r)" % (self._gamma, self._t)


def encode(x, gamma=DEFAULT_GAMMA):
    """Module-level convenience wrapper around :class:`Gamma`."""
    return Gamma(gamma).encode(x)


def decode(x, gamma=DEFAULT_GAMMA):
    """Module-level convenience wrapper around :class:`Gamma`."""
    return Gamma(gamma).decode(x)
