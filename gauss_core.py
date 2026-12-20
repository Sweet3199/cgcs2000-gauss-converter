"""Pure-Python CGCS2000 Gauss-Kruger projection core (no third-party imports).

Ellipsoid: CGCS2000 / a = 6378137.0, f = 1/298.257222101.
All trig functions use radians internally; public B/L inputs are decimal degrees.
Y is returned with the 500000 m false easting applied; a zone prefix is optional.
"""

import math

# ---------------------------------------------------------------------------
# CGCS2000 ellipsoid constants
# ---------------------------------------------------------------------------
A = 6378137.0                      # semi-major axis, metres
F = 1.0 / 298.257222101            # flattening
B_AXIS = A * (1.0 - F)             # semi-minor axis
E2 = F * (2.0 - F)                 # first eccentricity squared
EP2 = E2 / (1.0 - E2)              # second eccentricity squared

_K = A * (1.0 - E2)
_A0 = (1.0 + 3.0 * E2 / 4.0 + 45.0 * E2 ** 2 / 64.0
       + 175.0 * E2 ** 3 / 256.0 + 11025.0 * E2 ** 4 / 16384.0)
_A2C = (3.0 * E2 / 8.0 + 15.0 * E2 ** 2 / 32.0
        + 525.0 * E2 ** 3 / 1024.0 + 2205.0 * E2 ** 4 / 4096.0)
_A4C = (15.0 * E2 ** 2 / 256.0 + 105.0 * E2 ** 3 / 1024.0
        + 2205.0 * E2 ** 4 / 16384.0)
_A6C = (35.0 * E2 ** 3 / 3072.0 + 315.0 * E2 ** 4 / 12288.0)
_A8C = 315.0 * E2 ** 4 / 131072.0

# Meridian arc coefficients used as in the textbook series:
#   X0 = A1*B - A2*sin(2B)/2 + A3*sin(4B)/4 - A4*sin(6B)/6 + A5*sin(8B)/8
A1 = _K * _A0
A2 = 2.0 * _K * _A2C
A3 = 4.0 * _K * _A4C
A4 = 6.0 * _K * _A6C
A5 = 8.0 * _K * _A8C

FALSE_EASTING = 500000.0
ZONE_PREFIX_OFFSET = 1000000.0


class GaussError(Exception):
    """Raised for invalid zone / coordinate input."""


# ---------------------------------------------------------------------------
# Zone helpers
# ---------------------------------------------------------------------------
def _round_half_up(value):
    """Round half away from zero (surveying convention, unlike banker's round)."""
    return math.floor(value + 0.5) if value >= 0 else math.ceil(value - 0.5)


def zone_3(longitude_deg):
    """Return (zone_number, central_meridian) for a 3-degree Gauss zone."""
    zone = int(_round_half_up(longitude_deg / 3.0))
    return zone, zone * 3.0


def zone_6(longitude_deg):
    """Return (zone_number, central_meridian) for a 6-degree Gauss zone."""
    zone = int(_round_half_up(longitude_deg / 6.0))
    return zone, zone * 6.0 - 3.0


def resolve_zone(longitude_deg=None, zone_type="3", manual_zone=None,
                 manual_central_meridian=None):
    """Resolve (zone, central meridian) from auto or manual settings."""
    if manual_central_meridian is not None:
        cm = float(manual_central_meridian)
        if not -180.0 <= cm <= 180.0:
            raise GaussError("Central meridian must be within [-180, 180] degrees")
        zone = (zone_3(cm)[0] if str(zone_type).startswith("3")
                else zone_6(cm + 3.0)[0])
        return zone, cm
    if manual_zone is not None:
        zone = int(manual_zone)
        cm = zone * 3.0 if str(zone_type).startswith("3") else zone * 6.0 - 3.0
        return zone, float(cm)
    if longitude_deg is None:
        raise GaussError("Longitude is required for automatic zone detection")
    return (zone_3(longitude_deg) if str(zone_type).startswith("3")
            else zone_6(longitude_deg))


# ---------------------------------------------------------------------------
# Meridian arc and foot-point latitude
# ---------------------------------------------------------------------------
def meridian_arc(b_rad):
    """Meridian arc length from the equator to geodetic latitude b_rad."""
    return (A1 * b_rad
            - A2 * math.sin(2.0 * b_rad) / 2.0
            + A3 * math.sin(4.0 * b_rad) / 4.0
            - A4 * math.sin(6.0 * b_rad) / 6.0
            + A5 * math.sin(8.0 * b_rad) / 8.0)


def foot_point_latitude(x):
    """Inverse of meridian_arc(): iterative foot-point latitude Bf (radians)."""
    bf = x / A1
    for _ in range(30):
        refined = (x + A2 * math.sin(2.0 * bf) / 2.0
                   - A3 * math.sin(4.0 * bf) / 4.0
                   + A4 * math.sin(6.0 * bf) / 6.0
                   - A5 * math.sin(8.0 * bf) / 8.0) / A1
        if abs(refined - bf) < 1e-12:
            return refined
        bf = refined
    return bf


# ---------------------------------------------------------------------------
# Forward / inverse
# ---------------------------------------------------------------------------
def forward(b_deg, l_deg, zone_type="3", manual_zone=None,
            manual_central_meridian=None, add_zone_prefix=False):
    """Geodetic (B, L) in degrees -> Gauss-Kruger (X, Y) in metres."""
    b = math.radians(float(b_deg))
    l0_deg = resolve_zone(l_deg, zone_type, manual_zone,
                          manual_central_meridian)[1]
    l = math.radians(float(l_deg) - l0_deg)

    sin_b = math.sin(b)
    cos_b = math.cos(b)
    tan_b = math.tan(b)
    n = A / math.sqrt(1.0 - E2 * sin_b ** 2)
    eta2 = EP2 * cos_b ** 2
    x0 = meridian_arc(b)
    l2, l4, l6 = l * l, l ** 4, l ** 6
    c2, c4, c6 = cos_b ** 2, cos_b ** 4, cos_b ** 6

    x = (x0
         + n * tan_b * c2 * l2 / 2.0
         + n * tan_b * (5.0 - tan_b ** 2 + 9.0 * eta2 + 4.0 * eta2 ** 2)
         * c4 * l4 / 24.0
         + n * tan_b * (61.0 - 58.0 * tan_b ** 2 + tan_b ** 4
                        + 270.0 * eta2 - 330.0 * eta2 * tan_b ** 2
                        + 13.0 * eta2 ** 2 + 4.0 * eta2 ** 2 * tan_b ** 2
                        - 60.0 * eta2 ** 3) * c6 * l6 / 720.0)

    y = (n * cos_b * l
         + n * (1.0 - tan_b ** 2 + eta2) * cos_b ** 3 * l ** 3 / 6.0
         + n * (5.0 - 18.0 * tan_b ** 2 + tan_b ** 4 + 72.0 * eta2
                - 58.0 * eta2 * tan_b ** 2) * cos_b ** 5 * l ** 5 / 120.0)

    y += FALSE_EASTING
    zone, _ = resolve_zone(l_deg, zone_type, manual_zone,
                           manual_central_meridian)
    if add_zone_prefix:
        y += zone * ZONE_PREFIX_OFFSET
    return {"X": x, "Y": y, "zone": zone, "central_meridian": l0_deg,
            "B": float(b_deg), "L": float(l_deg)}


def _refine_inverse(b_rad, l_deg, x_target, y_target, central_meridian):
    """Newton refine the series inverse against the forward formula.

    The closed series is used as the starting value (as required by the
    textbook formulation). A few Newton steps with a numerical Jacobian remove
    residual truncation error at large offsets from the central meridian.
    """
    for _ in range(8):
        current = forward(math.degrees(b_rad), l_deg,
                          manual_central_meridian=central_meridian)
        rx = x_target - current["X"]
        ry = y_target - current["Y"]
        if abs(rx) < 1e-9 and abs(ry) < 1e-9:
            break
        step_b, step_l = 1e-7, 1e-6   # radians / degrees
        db_point = forward(math.degrees(b_rad + step_b), l_deg,
                           manual_central_meridian=central_meridian)
        dl_point = forward(math.degrees(b_rad), l_deg + step_l,
                           manual_central_meridian=central_meridian)
        j11 = (db_point["X"] - current["X"]) / step_b
        j12 = (dl_point["X"] - current["X"]) / step_l
        j21 = (db_point["Y"] - current["Y"]) / step_b
        j22 = (dl_point["Y"] - current["Y"]) / step_l
        det = j11 * j22 - j12 * j21
        if det == 0.0:
            break
        delta_b = (rx * j22 - j12 * ry) / det
        delta_l = (j11 * ry - rx * j21) / det
        b_rad += delta_b
        l_deg += delta_l
        if abs(delta_b) < 1e-14 and abs(delta_l) < 1e-14:
            break
    return b_rad, l_deg


def inverse(x, y, zone_type="3", manual_zone=None,
            manual_central_meridian=None, has_zone_prefix=False):
    """Gauss-Kruger (X, Y) in metres -> geodetic (B, L) in decimal degrees."""
    y = float(y)
    zone = None
    if has_zone_prefix:
        zone = int(math.floor(y / ZONE_PREFIX_OFFSET))
        y -= zone * ZONE_PREFIX_OFFSET
    if zone is None and manual_zone is not None:
        zone = int(manual_zone)

    if manual_central_meridian is not None:
        _, l0_deg = resolve_zone(None, zone_type, None,
                                 manual_central_meridian)
    elif zone is not None:
        _, l0_deg = resolve_zone(None, zone_type, zone, None)
    else:
        raise GaussError("Zone number or central meridian is required for inverse conversion")

    yf = y - FALSE_EASTING
    bf = foot_point_latitude(float(x))
    sin_bf = math.sin(bf)
    cos_bf = math.cos(bf)
    tf = math.tan(bf)
    nf = A / math.sqrt(1.0 - E2 * sin_bf ** 2)
    mf = A * (1.0 - E2) / (1.0 - E2 * sin_bf ** 2) ** 1.5
    eta2f = EP2 * cos_bf ** 2
    y2, y4, y6 = yf * yf, yf ** 4, yf ** 6

    b = (bf
         - tf * y2 / (2.0 * mf * nf)
         + tf * (5.0 + 3.0 * tf ** 2 + eta2f - 9.0 * eta2f * tf ** 2)
         * y4 / (24.0 * mf * nf ** 3)
         - tf * (61.0 + 90.0 * tf ** 2 + 45.0 * tf ** 4 + 107.0 * eta2f
                 - 162.0 * eta2f * tf ** 2 - 45.0 * eta2f * tf ** 4)
         * y6 / (720.0 * mf * nf ** 5))

    l = (yf / (nf * cos_bf)
         - (1.0 + 2.0 * tf ** 2 + eta2f) * yf ** 3
         / (6.0 * nf ** 3 * cos_bf)
         + (5.0 + 28.0 * tf ** 2 + 24.0 * tf ** 4 + 8.0 * eta2f
            + 6.0 * eta2f * tf ** 2 - 8.0 * eta2f * tf ** 4)
         * yf ** 5 / (120.0 * nf ** 5 * cos_bf))

    b_refined, l_refined = _refine_inverse(
        b, l0_deg + math.degrees(l), float(x), y, l0_deg)
    return {"B": math.degrees(b_refined), "L": l_refined,
            "X": float(x), "Y": y, "zone": zone,
            "central_meridian": l0_deg}


# ---------------------------------------------------------------------------
# Round-trip residuals and statistics
# ---------------------------------------------------------------------------
RESIDUAL_KEYS = ("delta_B_arcsec", "delta_L_arcsec", "delta_X_mm", "delta_Y_mm")


def roundtrip_residual(b_deg, l_deg, zone_type="3", manual_zone=None,
                       manual_central_meridian=None, add_zone_prefix=False):
    """Forward -> inverse -> forward; return decoded values and 4 residuals."""
    kwargs = dict(zone_type=zone_type, manual_zone=manual_zone,
                  manual_central_meridian=manual_central_meridian,
                  add_zone_prefix=add_zone_prefix)
    first = forward(b_deg, l_deg, **kwargs)
    back = inverse(first["X"], first["Y"], zone_type=zone_type,
                   manual_zone=first["zone"],
                   manual_central_meridian=manual_central_meridian,
                   has_zone_prefix=add_zone_prefix)
    second = forward(back["B"], back["L"], zone_type=zone_type,
                     manual_zone=first["zone"],
                     manual_central_meridian=manual_central_meridian,
                     add_zone_prefix=add_zone_prefix)
    result = dict(first)
    result.update({"B_roundtrip": back["B"], "L_roundtrip": back["L"],
                   "X_roundtrip": second["X"], "Y_roundtrip": second["Y"],
                   "delta_B_arcsec": abs(float(b_deg) - back["B"]) * 3600.0,
                   "delta_L_arcsec": abs(float(l_deg) - back["L"]) * 3600.0,
                   "delta_X_mm": abs(first["X"] - second["X"]) * 1000.0,
                   "delta_Y_mm": abs(first["Y"] - second["Y"]) * 1000.0})
    return result


def residual_summary(rows):
    """Max / mean / RMS for each residual key over an iterable of dicts."""
    rows = list(rows)
    summary = {}
    for key in RESIDUAL_KEYS:
        values = [float(row[key]) for row in rows if key in row]
        if not values:
            summary[key] = {"max": 0.0, "mean": 0.0, "rms": 0.0}
            continue
        summary[key] = {
            "max": max(values),
            "mean": sum(values) / len(values),
            "rms": math.sqrt(sum(v * v for v in values) / len(values)),
        }
    return summary
