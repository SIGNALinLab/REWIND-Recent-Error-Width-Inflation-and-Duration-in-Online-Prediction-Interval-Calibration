"""Binary64 erfc evaluation on the two argument ranges used in the synthetic dependence check."""
# Adapted from the two middle approximations in fdlibm s_erf.c (1995-01-18).
# https://netlib.org/fdlibm/s_erf.c
#
# Copyright (C) 1993 by Sun Microsystems, Inc. All rights reserved.
#
# Developed at SunSoft, a Sun Microsystems, Inc. business.
# Permission to use, copy, modify, and distribute this
# software is freely granted, provided that this notice
# is preserved.
#
# The transcendental factors use Python's decimal arithmetic. Their binary64
# conversions and the polynomial evaluation order are part of this workflow.
from decimal import Context, Decimal, ROUND_HALF_EVEN
import struct


CENTRAL_NUM = (
    -2.36211856075265944077e-03, 4.14856118683748331666e-01,
    -3.72207876035701323847e-01, 3.18346619901161753674e-01,
    -1.10894694282396677476e-01, 3.54783043256182359371e-02,
    -2.16637559486879084300e-03,
)
CENTRAL_DEN = (
    1.0, 1.06420880400844228286e-01,
    5.40397917702171048937e-01, 7.18286544141962662868e-02,
    1.26171219808761642112e-01, 1.36370839120290507362e-02,
    1.19844998467991074170e-02,
)
TAIL_NUM = (
    -9.86494403484714822705e-03, -6.93858572707181764372e-01,
    -1.05586262253232909814e+01, -6.23753324503260060396e+01,
    -1.62396669462573470355e+02, -1.84605092906711035994e+02,
    -8.12874355063065934246e+01, -9.81432934416914548592e+00,
)
TAIL_DEN = (
    1.0, 1.96512716674392571292e+01,
    1.37657754143519042600e+02, 4.34565877475229228821e+02,
    6.45387271733267880336e+02, 4.29008140027567833386e+02,
    1.08635005541779435134e+02, 6.57024977031928170135e+00,
    -6.04244152148580987438e-02,
)
ERF_AT_ONE_LEADING = 8.45062911510467529297e-01
# The upper cutoff is the high-word branch boundary in s_erf.c.
TAIL_LIMIT = float.fromhex("0x1.6db6d00000000p+1")


def _polynomial(x, coefficients):
    value = coefficients[-1]
    for coefficient in reversed(coefficients[:-1]):
        value = coefficient + x * value
    return value


def fixture_erfc(argument):
    """Evaluate the complementary error function for the fixture's positive arguments."""
    x = float(argument)
    if 0.84375 <= x < 1.25:
        offset = x - 1.0
        correction = _polynomial(offset, CENTRAL_NUM) / _polynomial(offset, CENTRAL_DEN)
        return (1.0 - ERF_AT_ONE_LEADING) - correction
    if not 1.25 <= x < TAIL_LIMIT:
        raise ValueError(f"Argument outside the distributional fixture's erfc range: {x}")
    reciprocal_square = 1.0 / (x * x)
    correction = _polynomial(reciprocal_square, TAIL_NUM) / _polynomial(reciprocal_square, TAIL_DEN)
    # Clear the low 32 bits so the square of the leading part is exact.
    leading = struct.unpack(">d", struct.pack(">d", x)[:4] + bytes(4))[0]
    large = -leading * leading - 0.5625
    small = (leading - x) * (leading + x) + correction
    context = Context(prec=80, rounding=ROUND_HALF_EVEN)
    first = float(context.exp(Decimal.from_float(large)))
    second = float(context.exp(Decimal.from_float(small)))
    return (first * second) / x
