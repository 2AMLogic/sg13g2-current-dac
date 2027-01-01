"""Local stability for a continuous, planar piecewise-linear load residual."""

from math import atan2, atanh, fsum, pi, sqrt

import numpy as np


def _cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def _in_sector(ray, start, end, tol):
    # Sectors run counterclockwise and span strictly less than half a turn.
    return _cross(start, ray) >= -tol and _cross(ray, end) >= -tol


def _transit_time(matrix, start, end):
    """Time for v' = matrix @ v to carry the start ray onto the end ray."""
    half_trace = np.trace(matrix) / 2
    shifted = matrix - half_trace * np.eye(2)
    # exp(shifted*t) is a scalar combination of I and shifted. Requiring
    # its image of start to be collinear with end gives z = w*cot(w*t)
    # for a complex pair, w*coth(w*t) for a real pair, or 1/t at a repeat.
    z = _cross(end, shifted @ start) / _cross(start, end)
    delta = -np.linalg.det(shifted)
    if delta < 0:
        w = sqrt(-delta)
        return atan2(w, z) / w
    if z <= sqrt(delta):
        return np.inf  # cannot certify a finite crossing
    if delta == 0:
        return 1 / z
    w = sqrt(delta)
    return atanh(w / z) / w


def fan_settles(sectors, tol, bounded=False):
    """Test local attraction on the incident angular sectors of a root.

    With an invariant ray the angle cannot cross it. Every trajectory then
    stays on a ray or approaches one, so every ray eigenvalue must be negative.
    Otherwise the angle makes complete turns. Over one revolution the radius
    multiplier squared is exp(integral(divergence dt)), by area evolution
    (angular speed agrees at each shared ray).

    A bounded root lies on the edge of the characterized domain. The caller
    has checked that no trajectory leaves it, so the angle stays in the fan
    and approaches an invariant ray without completing a revolution.
    """
    turn = fsum(atan2(_cross(s, e), s @ e) for s, e, _ in sectors)
    if not bounded and abs(turn - 2 * pi) > tol * len(sectors):
        return False  # an incident face is absent

    invariant = False
    for start, end, matrix in sectors:
        values, vectors = np.linalg.eig(matrix)
        for value, ray in zip(values, vectors.T):
            if value.imag != 0:
                continue
            ray = ray.real
            if _in_sector(ray, start, end, tol) or _in_sector(-ray, start, end, tol):
                invariant = True
                if value.real >= -tol * abs(matrix).max():
                    return False
    if invariant or bounded:
        return invariant

    gains = []
    for start, end, matrix in sectors:
        if _cross(start, matrix @ start) < 0:  # clockwise flow
            start, end = end, start
        time = _transit_time(matrix, start, end)
        if not np.isfinite(time):
            return False
        gains.append(time * np.trace(matrix))
    return fsum(gains) < -tol * fsum(abs(g) for g in gains)
