"""Positive, normal binary64 geometric weights for the reference NumPy 2.3.5 vector path.

The coefficient blocks and evaluation order follow Intel's __svml_pow8_ha in
NumPy 2.3.5. See the accompanying license and source record. This scalar
specialization is for the bounded synthetic roundoff fixture only.
"""
from fractions import Fraction
from functools import lru_cache
import math
from pathlib import Path
import struct

_DATA = Path(__file__).with_name("svml-power-table.bin").read_bytes()
_WORDS = struct.unpack("<320d", _DATA)
_LOG_HI, _LOG_LO = _WORDS[:32], _WORDS[32:64]
_EXP_HI, _EXP_LO = _WORDS[64:80], _WORDS[80:96]
# Coefficients in order of their polynomial pairs in the upstream fast path.
_LOG_COEF = _WORDS[128:208:8]
_EXP_COEF = _WORDS[224:272:8]
_LOG_LINEAR = _WORDS[120]


def _fma(a, b, c):
    # A single round-to-nearest-even operation, independent of libm and ISA.
    return float(Fraction(a) * Fraction(b) + Fraction(c))


def _toward_zero(value):
    rounded = float(value)
    return math.nextafter(rounded, 0.) if abs(Fraction(rounded)) > abs(value) else rounded


@lru_cache(maxsize=128)
def _log_parts(decay):
    mantissa, exponent = math.frexp(decay)
    # The hardware reciprocal has relative error below 2^-14 before rounding to
    # five fractional bits. Use the exact reciprocal only when the entire error
    # interval selects the same bin. This covers all archived boundary fixtures.
    scaled = 32 / Fraction(mantissa)
    error = scaled / 16384
    index = round(scaled - error)
    if index != round(scaled + error):
        raise ValueError("The reciprocal rounding bin is ambiguous for this decay.")
    inv = index / 32.
    bits = struct.unpack("<Q", struct.pack("<d", inv))[0]
    table_index = (bits >> 47) & 31
    reduced = _fma(.5 * mantissa, inv, -.5)
    r2 = reduced * reduced
    head = ((exponent - 1) + int(inv < 1.5)) + _LOG_HI[table_index]
    pairs = [_fma(a, reduced, b) for a, b in zip(_LOG_COEF[::2], _LOG_COEF[1::2])]
    upper = _fma(pairs[0], r2, pairs[1])
    lower = _fma(pairs[2], r2, pairs[3])
    inner = _fma(upper, r2 * r2, lower)
    low_poly = _fma(_fma(inner, r2, pairs[4]), reduced, _LOG_LO[table_index])
    combined = _fma(_LOG_LINEAR, reduced, head)
    rh = combined - head
    core = _fma(-rh, reduced, combined)
    rl = _fma(_LOG_LINEAR, reduced, -rh)
    product_hi = combined - core
    residual = _fma(-rl, reduced, rl) - _fma(reduced, rh, -product_hi)
    small = low_poly + residual
    hi = core + small
    return hi, small - (hi - core)


@lru_cache(maxsize=128)
def geometric_weights(decay, count):
    """Return the first count rounded powers with the reference kernel's evaluation order."""
    if not .8 <= decay <= 1. or not isinstance(count, int) or not 0 <= count <= 150:
        raise ValueError("Unsupported geometric-weight input for the synthetic reference fixture.")
    if not count or decay == 1.:
        return (1.,) * count
    hi, lo = map(Fraction, _log_parts(decay))
    weights = [1.]
    for age in range(1, count):
        high_product = age * hi
        high = _toward_zero(high_product)
        residual = _toward_zero(high_product - Fraction(high))
        low = _toward_zero(age * lo + Fraction(residual))
        z = _toward_zero(Fraction(high) + Fraction(low))
        # In this normal range, floor(16*z) gives the upstream table index and scale.
        step = math.floor(z * 16)
        # VREDUCE uses downward rounding for the nonnegative fractional remainder.
        remainder = _toward_zero(Fraction(z) - Fraction(step, 16))
        reduced = remainder + (low - (z - high))
        square = reduced * reduced
        p56 = _fma(_EXP_COEF[0], reduced, _EXP_COEF[1])
        p34 = _fma(_EXP_COEF[2], reduced, _EXP_COEF[3])
        p12 = _fma(_EXP_COEF[4], reduced, _EXP_COEF[5])
        poly = _fma(_fma(p56, square, p34), square, p12)
        exponent, index = divmod(step, 16)
        tail = _fma(poly, reduced, _EXP_LO[index])
        weights.append(math.ldexp(_fma(tail, _EXP_HI[index], _EXP_HI[index]), exponent))
    return tuple(weights)
