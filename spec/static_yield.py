"""Loaded I–V and endpoint scoring for target-spec.md §§2–3. Units are A and V."""

from copy import deepcopy
from dataclasses import asdict, dataclass, field

import numpy as np


N = 1023
CODES = np.arange(N + 1)
LOAD = 50.0
_ROUNDOFF = 64 * np.finfo(float).eps
DRAWS = 10_000
ACTIVE_SITES = np.delete(CODES, 528)
ZERO_GRADIENT = (0, 0)
GRADIENTS = (ZERO_GRADIENT,) + tuple(
    (angle, sign) for angle in (0, 45, 90, 135) for sign in (-1, 1)
)

_GROUP_SIZES = np.array([1, 2, 4, 8] + [16] * 63)
_GROUP_STARTS = np.r_[0, np.cumsum(_GROUP_SIZES[:-1])]


def _site_groups():
    groups = np.full(N + 1, -1)
    left = np.delete(np.arange(512), 495)
    groups[left] = groups[N - left] = np.repeat(np.arange(1, 67), _GROUP_SIZES[1:] // 2)
    groups[495] = 0
    return groups[ACTIVE_SITES]


SITE_GROUPS = _site_groups()
_GROUP_ORDER = np.argsort(SITE_GROUPS, kind="stable")


def _selection_sums(sites, *, select_m):
    """Sum sites on the last axis for each code, including only enabled groups."""
    grouped = np.add.reduceat(sites[..., _GROUP_ORDER], _GROUP_STARTS, axis=-1)
    binary = np.zeros((*grouped.shape[:-1], 1))
    for bit in range(4):
        binary = np.concatenate((binary, binary + grouped[..., bit, None]), axis=-1)
    unary = grouped[..., 4:]
    if select_m:
        unary = unary[..., ::-1]
    prefix = np.concatenate((np.zeros_like(unary[..., :1]), unary.cumsum(axis=-1)), axis=-1)
    sums = (prefix[..., None] + binary[..., None, :]).reshape(*grouped.shape[:-1], N + 1)
    return sums[..., ::-1] if select_m else sums


def gradient_offsets(coordinates, nominal, gradient):
    """Return (pin, code) offsets in A from centered pitches and nominal site A."""
    xy = np.asarray(coordinates, dtype=float)
    nominal = np.asarray(nominal, dtype=float)
    if xy.shape != (N, 2) or nominal.shape != (2, N):
        raise ValueError("expected (1023, 2) coordinates and (2, 1023) nominal currents")
    if not (np.isfinite(xy).all() and np.isfinite(nominal).all()):
        raise ValueError("coordinates and nominal currents must be finite")
    if gradient not in GRADIENTS:
        raise ValueError("unknown §3 gradient")
    angle, sign = gradient
    radians = np.deg2rad(angle)
    direction = np.array([np.cos(radians), np.sin(radians)])
    fraction = sign * 0.0025 * (xy @ direction) / (15.5 * np.abs(direction).sum())
    return np.stack((
        _selection_sums(nominal[0] * fraction, select_m=False),
        _selection_sums(nominal[1] * fraction, select_m=True),
    ))


def _axis(values):
    values = np.array(values, dtype=float, copy=True)
    if (values.ndim != 1 or len(values) < 2 or not np.isfinite(values).all()
            or not (np.diff(values) > 0).all()):
        raise ValueError("each pin needs at least two finite, strictly increasing drops")
    return values


def _triangle_root(base, along_p, along_m, width, height, target):
    """Intersect both affine load lines in one right triangle.

    base is the residual at the right angle. The other vertices lie a signed
    width and height away. u and v are fractions along those two edges.
    """
    a, c = (along_p - base) / width
    b, d = (along_m - base) / height
    rp, rm = target - base
    det = a * d - b * c
    # Cramer's rule for the two voltage increments, normalized to edge lengths.
    det_u = (d * rp - b * rm) / width
    det_v = (a * rm - c * rp) / height
    tolerance = _ROUNDOFF * np.maximum(1, abs(a) + abs(b)) * np.maximum(1, abs(c) + abs(d))
    regular = abs(det) > tolerance
    divisor = np.where(regular, det, np.nan)
    u, v = det_u / divisor, det_v / divisor
    inside = (u >= -_ROUNDOFF) & (v >= -_ROUNDOFF) & (u + v <= 1 + _ROUNDOFF)

    # Equal pin capacitors settle only if the residual Jacobian has positive
    # determinant and trace. Retain ambiguity if a singular triangle can
    # contain the target, even when a neighboring triangle has a regular root.
    unresolved = inside & ((det <= 0) | (a + d <= 0))
    if not regular.all():
        low = np.minimum(np.minimum(base, along_p), along_m)
        high = np.maximum(np.maximum(base, along_p), along_m)
        in_bounds = ((low <= target) & (target <= high)).all(axis=0)
        near_line = np.maximum(abs(det_u), abs(det_v)) <= abs(det) + tolerance
        unresolved |= ~regular & in_bounds & near_line
    return np.clip(u, 0, 1), np.clip(v, 0, 1), inside, unresolved


class LoadGrid:
    """One batch of site tables on common P and M drop axes (volts).

    Currents in amperes have axes (draw, P drop, M drop, selection, pin, site).
    Both selection and pin use P=0, M=1. Sites follow ACTIVE_SITES. NaN marks
    missing characterization. Each grid rectangle is split along its rising
    diagonal for continuous piecewise-affine interpolation of both currents.
    """

    def __init__(self, p_drops, m_drops, currents):
        self.p_drops, self.m_drops = _axis(p_drops), _axis(m_drops)
        currents = np.asarray(currents, dtype=float)
        expected = (len(self.p_drops), len(self.m_drops), 2, 2, N)
        if currents.ndim != 6 or currents.shape[1:] != expected or not len(currents):
            raise ValueError(f"expected a nonempty draw batch with trailing shape {expected}")
        pin_currents = _selection_sums(currents[:, :, :, 0], select_m=False)
        pin_currents += _selection_sums(currents[:, :, :, 1], select_m=True)
        # At a load point the residual d - R J equals the imposed R * offset.
        residual = -LOAD * pin_currents
        residual[:, :, :, 0] += self.p_drops[None, :, None, None]
        residual[:, :, :, 1] += self.m_drops[None, None, :, None]
        self._residual = residual.transpose(1, 2, 3, 0, 4)  # P drop, M drop, pin, draw, code

    def _triangles(self):
        """Yield the right-angle vertex and the far end of each leg, in grid indices."""
        for i in range(len(self.p_drops) - 1):
            for j in range(len(self.m_drops) - 1):
                yield i + 1, j, i, j + 1
                yield i, j + 1, i + 1, j

    def solve(self, offsets=None):
        """Return (I_P, I_M) in A, each (draw, code). Unresolved pairs are NaN."""
        target = np.zeros((2, N + 1)) if offsets is None else LOAD * np.asarray(offsets)
        if target.shape != (2, N + 1) or not np.isfinite(target).all():
            raise ValueError("expected finite pin offsets with shape (2, 1024)")
        residual = self._residual
        unresolved = ~np.isfinite(residual).all(axis=(0, 1, 2))
        p = np.full(unresolved.shape, np.nan)
        m = np.full_like(p, np.nan)
        # Adjacent triangles give the same solution on a shared edge or vertex.
        tol_p = _ROUNDOFF * np.ptp(self.p_drops)
        tol_m = _ROUNDOFF * np.ptp(self.m_drops)
        for pi, mi, pj, mj in self._triangles():
            width = self.p_drops[pj] - self.p_drops[pi]
            height = self.m_drops[mj] - self.m_drops[mi]
            u, v, inside, ambiguous = _triangle_root(
                residual[pi, mi], residual[pj, mi], residual[pi, mj],
                width, height, target[:, None, :],
            )
            dp = self.p_drops[pi] + u * width
            dm = self.m_drops[mi] + v * height
            distinct = (abs(p - dp) > tol_p) | (abs(m - dm) > tol_m)
            unresolved |= ambiguous | (inside & distinct)
            np.copyto(p, dp, where=inside)
            np.copyto(m, dm, where=inside)
        p[unresolved] = m[unresolved] = np.nan
        return p / LOAD, m / LOAD


def endpoint_errors(trace):
    """Return signed INL (codes 0..1023) and DNL (codes 1..1023) in trace LSBs."""
    trace = np.asarray(trace, dtype=float)
    if trace.shape != (N + 1,):
        raise ValueError("expected one 1024-code trace")
    slope = (trace[-1] - trace[0]) / N
    if not np.isfinite(slope) or slope <= 0:
        raise ValueError("nonpositive or nonfinite endpoint slope")
    return (trace - trace[0]) / slope - CODES, np.diff(trace) / slope - 1


@dataclass(frozen=True)
class Peak:
    lsb: float
    draw: int
    trace: str
    code: int


@dataclass
class CaseResult:
    point: dict
    provenance: dict
    gradient: tuple
    draws: int = 0
    failures: int = 0
    max_drop_v: float | None = None
    peak_inl: Peak | None = None
    peak_dnl: Peak | None = None
    worst_draw_peaks: dict[str, Peak] = field(default_factory=dict)
    unscored: list[tuple[int, int, str]] = field(default_factory=list)

    @property
    def passed(self):
        return self.draws == DRAWS and self.failures <= 20

    @property
    def worst_draw(self):
        if self.worst_draw_peaks:
            return self.worst_draw_peaks["inl"].draw
        return None

    def record(self):
        """Return a JSON-ready case record when point and provenance are JSON-ready."""
        return asdict(self) | {
            "passing_draws": self.draws - self.failures,
            "passed": self.passed,
            "worst_draw": self.worst_draw,
        }

    def add_draw(self, p, m):
        """Grade one pair of loaded pin traces in code order and retain its diagnostics."""
        p, m = np.asarray(p, dtype=float), np.asarray(m, dtype=float)
        if p.shape != (N + 1,) or m.shape != (N + 1,):
            raise ValueError("expected two 1024-code pin traces")
        draw = self.draws
        self.draws += 1
        invalid = ~np.isfinite(p) | ~np.isfinite(m)
        if not invalid.all():
            drop = float(LOAD * max(p[~invalid].max(), m[~invalid].max()))
            self.max_drop_v = drop if self.max_drop_v is None else max(self.max_drop_v, drop)
        if invalid.any():
            self.unscored.append((draw, int(invalid.argmax()), "unresolved load point"))
            self.failures += 1
            return
        inls, dnls = [], []
        for name, trace in (("I_P", p), ("-I_M", -m), ("I_P-I_M", p - m)):
            try:
                inl, dnl = endpoint_errors(trace)
            except ValueError as error:
                self.unscored.append((draw, N, f"{name}: {error}"))
                self.failures += 1
                return
            for errors, peaks, first in ((inl, inls, 0), (dnl, dnls, 1)):
                bad = ~np.isfinite(errors)
                if bad.any():
                    code = first + int(bad.argmax())
                    self.unscored.append((draw, code, f"unresolved {name} error"))
                    self.failures += 1
                    return
                index = int(np.abs(errors).argmax())
                peaks.append(Peak(float(abs(errors[index])), draw, name, first + index))
        inl = max(inls, key=lambda peak: peak.lsb)
        dnl = max(dnls, key=lambda peak: peak.lsb)
        magnitude = max(inl.lsb, dnl.lsb)
        if self.peak_inl is None or magnitude > max(self.peak_inl.lsb, self.peak_dnl.lsb):
            self.worst_draw_peaks = {"inl": inl, "dnl": dnl}
        if self.peak_inl is None or self.peak_inl.lsb < inl.lsb:
            self.peak_inl = inl
        if self.peak_dnl is None or self.peak_dnl.lsb < dnl.lsb:
            self.peak_dnl = dnl
        self.failures += int(magnitude > 0.5)


def score_point(batches, *, p_drops, m_drops, nominal, coordinates, point, provenance,
                gradients=GRADIENTS):
    """Score 10,000 streamed draws at one PVT/reference point, returning one result per gradient.

    Each batch is a LoadGrid input array. The nominal (P/M selection, site)
    currents are measured at zero drop with mismatch disabled. Supply centered
    (x,y) coordinates in pitches for each active site. The point and provenance
    mappings travel with each result (e.g. corner/reference, model, sampler
    version, seeds and device-to-draw mapping).
    """
    results = [CaseResult(deepcopy(point), deepcopy(provenance), g) for g in gradients]
    if not results or len({r.gradient for r in results}) != len(results):
        raise ValueError("supply at least one gradient and each only once")
    offsets = [gradient_offsets(coordinates, nominal, r.gradient) for r in results]
    for batch in batches:
        grid = LoadGrid(p_drops, m_drops, batch)
        if results[0].draws + len(batch) > DRAWS:
            raise ValueError("more than 10,000 draws supplied")
        for result, offset in zip(results, offsets):
            p, m = grid.solve(offset)
            for p_draw, m_draw in zip(p, m):
                result.add_draw(p_draw, m_draw)
    if results[0].draws != DRAWS:
        raise ValueError(f"expected 10,000 draws, got {results[0].draws}")
    return results
