"""Loaded I–V and endpoint scoring for target-spec.md §§2–3. Units are A and V."""

from copy import deepcopy
from dataclasses import asdict, dataclass, field
from fractions import Fraction
from functools import cache, partial

import numpy as np

from ._load_stability import fan_settles


N = 1023
CODES = np.arange(N + 1)
LOAD = 50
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


def _measurements(values):
    """Use the same missing-value representation for dense and masked tables."""
    if np.ma.isMaskedArray(values):
        return np.ma.asarray(values, dtype=float).filled(np.nan)
    return np.asarray(values, dtype=float)


# Preserve every bit of a binary64 input when refining an ambiguous verdict
# or deciding which triangles meet at a candidate equilibrium.
_fractions = np.frompyfunc(Fraction, 1, 1)


def _selection_sums(sites, *, select_m):
    """Sum sites on the last axis for each code, including only enabled groups."""
    grouped = np.add.reduceat(sites[..., _GROUP_ORDER], _GROUP_STARTS, axis=-1)
    binary = np.zeros_like(grouped[..., :1])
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
    xy = _measurements(coordinates)
    nominal = _measurements(nominal)
    if xy.shape != (N, 2) or nominal.shape != (2, N):
        raise ValueError("expected (1023, 2) coordinates and (2, 1023) nominal currents")
    if not (np.isfinite(xy).all() and np.isfinite(nominal).all()):
        raise ValueError("coordinates and nominal currents must be finite")
    if gradient not in GRADIENTS:
        raise ValueError("unknown §3 gradient")
    return _gradient_offsets(xy, nominal, gradient)


def _gradient_offsets(xy, nominal, gradient):
    angle, sign = gradient
    direction = {0: (1, 0), 45: (1, 1), 90: (0, 1), 135: (-1, 1)}[angle]
    # Normalization cancels the direction's length, and 15.5 / 0.0025 = 6200.
    fraction = sign * (xy @ direction) / (6200 * sum(map(abs, direction)))
    return np.stack((
        _selection_sums(nominal[0] * fraction, select_m=False),
        _selection_sums(nominal[1] * fraction, select_m=True),
    ))


def _axis(values):
    values = _measurements(values).copy()
    if (values.ndim != 1 or len(values) < 2 or not np.isfinite(values).all()
            or not (np.diff(values) > 0).all()):
        raise ValueError("each pin needs at least two finite, strictly increasing drops")
    return values


def _triangle_root(base, along_p, along_m, width, height, target, tol, noise=0):
    """Intersect both affine load lines in one right triangle.

    base is the residual at the right angle. The other vertices lie a signed
    width and height away. u and v are fractions along those two edges.
    noise bounds the roundoff in each binary64 residual, and is zero for the
    exact solve. near_miss and undecided mark roots that a rejected binary64
    solve cannot rule out.
    """
    a, c = along_p - base
    b, d = along_m - base
    rp, rm = target - base
    det = a * d - b * c
    # Solve directly for barycentric coordinates. This also works over exact
    # rationals, with tol = 0, including on the diagonal of a rectangle.
    det_u = d * rp - b * rm
    det_v = a * rm - c * rp
    # Bounds on the roundoff in the determinant and both numerators.
    det_error = 4 * noise * (abs(a) + abs(b) + abs(c) + abs(d))
    u_error = 4 * noise * (abs(d) + abs(b) + abs(rp) + abs(rm))
    v_error = 4 * noise * (abs(c) + abs(a) + abs(rp) + abs(rm))
    # The determinant is nonzero beyond doubt, however small it is.
    regular = abs(det) > det_error
    divisor = np.where(regular, det, 1)
    u, v = det_u / divisor, det_v / divisor
    inside = regular & (u >= -tol) & (v >= -tol) & (u + v <= 1 + tol)
    near_miss = np.zeros_like(inside)
    if tol:
        sign = np.sign(det)
        near_miss = (regular & ~inside & (sign * det_u >= -u_error) & (sign * det_v >= -v_error)
                     & (sign * (det - det_u - det_v) >= -(det_error + u_error + v_error)))
    # A single Jacobian governs interior roots. At a shared root trajectories
    # can leave this face, so a non-attracting linear extension needs a fan test.
    # width and height have opposite signs on both triangles.
    trace = a / width + d / height
    unstable = inside & ((det >= 0) | (trace <= 0))
    # The trace sign also decides stability, so it must stand clear of roundoff.
    undecided = np.zeros_like(inside)
    if tol:
        undecided = inside & (abs(trace) <= 4 * noise * (1 / abs(width) + 1 / abs(height)))
    on_edge = (u <= tol) | (v <= tol) | (1 - u - v <= tol)
    unresolved = unstable & ~on_edge
    check_boundary = unstable & on_edge
    if not regular.all():
        low = np.minimum(np.minimum(base, along_p), along_m)
        high = np.maximum(np.maximum(base, along_p), along_m)
        in_bounds = ((low - noise <= target) & (target <= high + noise)).all(axis=0)
        near_line = ((abs(det_u) <= abs(det) + det_error + u_error)
                     & (abs(det_v) <= abs(det) + det_error + v_error))
        singular_hit = ~regular & in_bounds & near_line
        if tol:
            # Only exact arithmetic can tell these faces from singular ones.
            undecided |= singular_hit
        elif singular_hit.any():
            # A rank-one face has an isolated solution only at a vertex where
            # the other two residuals point to the same side of the target.
            # Every other singular hit is ambiguous (including a whole edge).
            for vertex, first, second, uv in (
                (base, along_p, along_m, (0, 0)), (along_p, along_m, base, (1, 0)),
                (along_m, base, along_p, (0, 1)),
            ):
                sole = (singular_hit & (vertex == target).all(axis=0)
                        & (((first - vertex) * (second - vertex)).sum(axis=0) > 0))
                u[sole], v[sole] = uv
                inside |= sole
                check_boundary |= sole
                singular_hit &= ~sole
            unresolved |= singular_hit
    gain = 0
    if tol:
        # Inverse in barycentric coordinates, followed by interpolation of
        # either pin current. R times each current increment is the voltage
        # increment minus the corresponding residual increment.
        inv_u, inv_v = abs(d) + abs(b), abs(c) + abs(a)
        gain = np.maximum(abs(width - a) * inv_u + abs(b) * inv_v,
                          abs(c) * inv_u + abs(height - d) * inv_v)
        gain = np.where(regular, gain / abs(divisor), np.inf)
        gain = np.max(np.where(inside, gain, 0), axis=-1)
    return u, v, inside, unresolved, check_boundary, near_miss, undecided, gain


class _LoadSurface:
    """Summed two-pin residual on the grid, in binary64 or exact rationals."""

    def __init__(self, p_drops, m_drops, currents):
        self.p_drops, self.m_drops = p_drops, m_drops
        pin_currents = _selection_sums(currents[:, :, :, 0], select_m=False)
        pin_currents += _selection_sums(currents[:, :, :, 1], select_m=True)
        self._currents = pin_currents.transpose(1, 2, 3, 0, 4)
        # At a load point the residual d - R J equals the imposed R * offset.
        residual = -LOAD * pin_currents
        residual[:, :, :, 0] += self.p_drops[None, :, None, None]
        residual[:, :, :, 1] += self.m_drops[None, None, :, None]
        self._residual = residual.transpose(1, 2, 3, 0, 4)  # P drop, M drop, pin, draw, code
        # Missing sites are filled before constructing a rational surface and
        # their affected codes are restored from the original surface.
        self.missing = (np.zeros(self._residual.shape[-2:], dtype=bool) if currents.dtype == object
                        else ~np.isfinite(self._residual).all(axis=(0, 1, 2)))

    def _triangles(self):
        """Yield the right-angle vertex and the far end of each leg, in grid indices."""
        for i in range(len(self.p_drops) - 1):
            for j in range(len(self.m_drops) - 1):
                yield i + 1, j, i, j + 1
                yield i, j + 1, i + 1, j

    def _settles(self, p, m, draw, code, unstable):
        """Decide an exact root that lies on a face edge or an outer grid limit."""
        sectors = []
        for pi, mi, pj, mj in self._triangles():
            dp, dm = self.p_drops[pj] - self.p_drops[pi], self.m_drops[mj] - self.m_drops[mi]
            u, v = (p - self.p_drops[pi]) / dp, (m - self.m_drops[mi]) / dm
            weights = (1 - u - v, v, u)
            if min(weights) < 0:
                continue
            base = self._residual[pi, mi, :, draw, code]
            # Equal-capacitor dynamics are minus the residual Jacobian, up to
            # a positive time scale. Vertices below run counterclockwise.
            dynamics = np.column_stack(((base - self._residual[pj, mi, :, draw, code]) / dp,
                                        (base - self._residual[pi, mj, :, draw, code]) / dm)).astype(float)
            rays = np.array([[-u * dp, -v * dm], [-u * dp, (1 - v) * dm],
                             [(1 - u) * dp, -v * dm]])
            for i in range(3):
                # The opposite barycentric weight is proportional to sector
                # area. This skips zero rays at a vertex and collinear edges.
                if weights[i - 1] > 0:
                    sectors.append((rays[i], rays[(i + 1) % 3], dynamics))
        # Trajectories must not leave the characterized domain along an outer
        # limit, whatever the eigenvalues of the incident faces.
        bounded = False
        for pin, (root, drops) in enumerate(((p, self.p_drops), (m, self.m_drops))):
            for limit, inward in ((drops[0], 1), (drops[-1], -1)):
                if root != limit:
                    continue
                bounded = True
                for first, last, dynamics in sectors:
                    for ray in (first, last):
                        if ray[pin] == 0 and inward * (dynamics @ ray)[pin] < 0:
                            return False
        if not unstable:
            return True
        fan = []
        for first, last, dynamics in sectors:
            first, last = first.astype(float), last.astype(float)
            fan.append((first / np.linalg.norm(first), last / np.linalg.norm(last),
                        dynamics.astype(float)))
        return fan_settles(fan, _ROUNDOFF, bounded)

    def intersections(self, offsets, tol, noise=0):
        target = LOAD * offsets[:, None, :]
        if tol and not np.isfinite(target).all():
            raise ValueError("expected finite pin offsets")
        residual = self._residual
        unresolved = self.missing.copy()
        boundary = np.zeros_like(unresolved)
        found = np.zeros_like(unresolved)
        # Binary64 decisions that only the exact surface can settle.
        doubtful = np.zeros_like(unresolved)
        p = np.zeros(unresolved.shape, dtype=residual.dtype)
        m = np.zeros_like(p)
        sensitivity = np.ones(len(p))
        currents = np.zeros((2, *p.shape), dtype=p.dtype)
        # Adjacent triangles give the same solution on a shared edge or vertex.
        tol_p = tol * np.ptp(self.p_drops)
        tol_m = tol * np.ptp(self.m_drops)
        # A rejected solve is only as accurate as its conditioning allows, so
        # compare it with other roots more loosely.
        loose_p = np.sqrt(tol) * np.ptp(self.p_drops)
        loose_m = np.sqrt(tol) * np.ptp(self.m_drops)
        missed = np.zeros_like(unresolved)
        missed_p, missed_m = np.zeros_like(p), np.zeros_like(m)
        for pi, mi, pj, mj in self._triangles():
            width = self.p_drops[pj] - self.p_drops[pi]
            height = self.m_drops[mj] - self.m_drops[mi]
            u, v, inside, ambiguous, check_boundary, near_miss, undecided, gain = _triangle_root(
                residual[pi, mi], residual[pj, mi], residual[pi, mj],
                width, height, target, tol, noise,
            )
            doubtful |= undecided
            if tol:
                if near_miss.any():
                    dp = self.p_drops[pi] + u * width
                    dm = self.m_drops[mi] + v * height
                    doubtful |= near_miss & missed & (
                        (abs(missed_p - dp) > loose_p) | (abs(missed_m - dm) > loose_m))
                    missed |= near_miss
                    np.copyto(missed_p, dp, where=near_miss)
                    np.copyto(missed_m, dm, where=near_miss)
                # The barycentric tolerance also admits points just past an
                # outer grid limit.
                for root, drops in ((self.p_drops[pi] + u * width, self.p_drops),
                                    (self.m_drops[mi] + v * height, self.m_drops)):
                    doubtful |= inside & ((root < drops[0]) | (root > drops[-1]))
            u, v = np.clip(u, 0, 1), np.clip(v, 0, 1)
            sensitivity = np.maximum(sensitivity, gain)
            dp = self.p_drops[pi] + u * width
            dm = self.m_drops[mi] + v * height
            distinct = (abs(p - dp) > tol_p) | (abs(m - dm) > tol_m)
            unresolved |= ambiguous | (found & inside & distinct)
            if tol:
                doubtful |= found & inside & distinct
            found |= inside
            boundary |= check_boundary
            np.copyto(p, dp, where=inside)
            np.copyto(m, dm, where=inside)
            # Evaluate the measured I–V surface at the root. Reconstructing a
            # small current by subtracting two large drops loses precision
            # even for a voltage-independent table.
            base = self._currents[pi, mi]
            amps = (base + offsets[:, None, :] + u * (self._currents[pj, mi] - base)
                    + v * (self._currents[pi, mj] - base))
            np.copyto(currents, amps, where=inside)
        if tol:
            # A rejected candidate may be the only root, or a second one.
            doubtful |= missed & (~found | (abs(missed_p - p) > loose_p)
                                  | (abs(missed_m - m) > loose_m))
            # A root within rounding distance of an edge may actually be
            # strictly inside a repelling face. Resolve its membership first.
            sensitivity[(boundary | doubtful).any(axis=1)] = np.inf
        else:
            outer = found & ((p == self.p_drops[0]) | (p == self.p_drops[-1])
                             | (m == self.m_drops[0]) | (m == self.m_drops[-1]))
            for draw, code in zip(*np.nonzero((boundary | outer) & ~unresolved)):
                unresolved[draw, code] = not self._settles(
                    p[draw, code], m[draw, code], draw, code, boundary[draw, code])
        currents[:, ~found | unresolved] = np.nan
        return currents[0], currents[1], sensitivity


class LoadGrid:
    """One batch of site tables on common P and M drop axes (volts).

    Currents in amperes have axes (draw, P drop, M drop, selection, pin, site).
    Both selection and pin use P=0, M=1. Sites follow ACTIVE_SITES. Masked
    and NaN currents mark missing characterization. Split each grid rectangle
    along its rising diagonal for piecewise-affine interpolation.
    """

    def __init__(self, p_drops, m_drops, currents):
        self.p_drops, self.m_drops = _axis(p_drops), _axis(m_drops)
        currents = _measurements(currents)
        expected = (len(self.p_drops), len(self.m_drops), 2, 2, N)
        if currents.ndim != 6 or currents.shape[1:] != expected or not len(currents):
            raise ValueError(f"expected a nonempty draw batch with trailing shape {expected}")
        # A later solve can refine any one draw from its original measurements.
        self._sites = currents.copy()
        self._surface = _LoadSurface(self.p_drops, self.m_drops, self._sites)
        # Largest magnitude of each site over the grid, ignoring missing values.
        sites = np.fmax(abs(np.fmin.reduce(self._sites, axis=(1, 2))),
                        abs(np.fmax.reduce(self._sites, axis=(1, 2))))
        self._site_scale = np.fmax.reduce(sites, axis=(1, 2, 3))
        # (draw, pin, code) sum of the magnitudes that enter each pin current.
        self._terms = (_selection_sums(sites[:, 0], select_m=False)
                       + _selection_sums(sites[:, 1], select_m=True))

    def solve(self, offsets=None):
        """Return (I_P, I_M) in A, each (draw, code). Unresolved pairs are NaN."""
        offsets = np.zeros((2, N + 1)) if offsets is None else _measurements(offsets)
        if offsets.shape != (2, N + 1) or not np.isfinite(offsets).all():
            raise ValueError("expected finite pin offsets with shape (2, 1024)")
        p, m, _ = self._bounded_solve(offsets, 0, lambda: _fractions(offsets))
        return p, m

    def _bounded_solve(self, offsets, gradient_scale, exact_offsets):
        axis_drop = max(abs(self.p_drops).max(), abs(self.m_drops).max())
        eps = np.finfo(float).eps
        noise = (N + 32) * eps * (axis_drop + LOAD * N * self._site_scale)
        p, m, sensitivity = self._surface.intersections(offsets, _ROUNDOFF, noise[:, None])
        # Membership at an outer grid limit needs exact sums when roundoff
        # reaches it. The bound follows each code's own terms, so a code with
        # no current sits on a zero-volt limit without any ambiguity.
        for pin, (trace, drops) in enumerate(((p, self.p_drops), (m, self.m_drops))):
            margin = 4 * (N + 32) * eps * LOAD * (self._terms[:, pin] + abs(offsets[pin]))
            margin *= np.where(np.isfinite(sensitivity), sensitivity, 1)[:, None]
            near = (LOAD * trace - drops[0] < margin) | (drops[-1] - LOAD * trace < margin)
            sensitivity[near.any(axis=1)] = np.inf
        for draw in np.flatnonzero(np.isinf(sensitivity)):
            p[draw], m[draw] = self._exact_draw(draw, exact_offsets)
            sensitivity[draw] = 1  # only the final rounding back to float remains
        # At most N additions on a site-to-code path. Bound the sum of
        # absolute terms even for signed site currents or cancelling gradients.
        # The extra margin covers forming the three vertex residuals, the
        # 2x2 intersection and converting its barycentric coordinates to amps.
        scale = axis_drop / LOAD + N * (self._site_scale + gradient_scale)
        pin_error = 4 * (N + 32) * eps * scale * sensitivity
        return p, m, pin_error

    def _exact_draw(self, draw, exact_offsets):
        sites = self._sites[draw]
        finite = np.isfinite(sites)
        # Preserve the missing codes even when another code on this draw needs
        # an exact boundary-stability decision. Fractions require finite input.
        missing = self._surface.missing[draw]
        surface = _LoadSurface(_fractions(self.p_drops), _fractions(self.m_drops),
                               _fractions(np.where(finite, sites, 0)[None]))
        p, m, _ = surface.intersections(exact_offsets(), 0)
        p[0, missing] = m[0, missing] = np.nan
        return p[0], m[0]


def endpoint_errors(trace):
    """Return signed INL (codes 0..1023) and DNL (codes 1..1023) in trace LSBs."""
    return _endpoint_errors(_measurements(trace))


def _endpoint_errors(trace):
    if trace.shape != (N + 1,):
        raise ValueError("expected one 1024-code trace")
    slope = (trace[-1] - trace[0]) / N
    if slope <= 0 or (trace.dtype != object and not np.isfinite(slope)):
        raise ValueError("nonpositive or nonfinite endpoint slope")
    return (trace - trace[0]) / slope - CODES, np.diff(trace) / slope - 1


@dataclass(frozen=True)
class Peak:
    lsb: float
    draw: int
    trace: str
    code: int

    def __post_init__(self):
        # Rank and grade before rounding. The public dataclass fields, also
        # used for JSON records, retain their binary64 representation.
        object.__setattr__(self, "_magnitude", self.lsb)
        object.__setattr__(self, "lsb", float(self.lsb))


class _Unscored(ValueError):
    """Carries the code and reason used in a case record."""


def _draw_peaks(p, m, draw):
    inls, dnls = [], []
    for name, trace in (("I_P", p), ("-I_M", -m), ("I_P-I_M", p - m)):
        try:
            inl, dnl = _endpoint_errors(trace)
        except ValueError as error:
            raise _Unscored(N, f"{name}: {error}") from error
        for errors, peaks, first in ((inl, inls, 0), (dnl, dnls, 1)):
            if errors.dtype != object:
                bad = ~np.isfinite(errors)
                if bad.any():
                    raise _Unscored(first + int(bad.argmax()), f"unresolved {name} error")
            index = int(np.abs(errors).argmax())
            peaks.append(Peak(abs(errors[index]), draw, name, first + index))
    return max(inls, key=lambda peak: peak._magnitude), max(dnls, key=lambda peak: peak._magnitude)


def _needs_refinement(magnitude, span, pin_error):
    # Multiply a half-LSB comparison through by the positive endpoint span:
    # |N*(F[k]-F[j]) - steps*span| <= span/2. With sample error e the two
    # differences have error <= 2e, and steps <= N. The differential uses
    # two pins. Include rounding of the endpoint arithmetic itself.
    return abs(magnitude - 0.5) <= (4 * N + 1) * 2 * pin_error / span + N * _ROUNDOFF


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
        p, m = _measurements(p), _measurements(m)
        self._add_draw(p, m, 0, lambda: (_fractions(p), _fractions(m)))

    def _add_draw(self, p, m, pin_error, refine):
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
        # Even supplied, already-loaded traces can lose bits forming P - M.
        pin_scale = max(abs(p).max(), abs(m).max())
        pin_error += _ROUNDOFF * pin_scale
        span = min(p[-1] - p[0], m[0] - m[-1])
        try:
            if abs(span) > 4 * pin_error:
                inl, dnl = _draw_peaks(p, m, draw)
                uncertain = _needs_refinement(max(inl._magnitude, dnl._magnitude), span, pin_error)
            else:
                uncertain = True
            if uncertain:
                ep, em = refine()
                missing = (ep != ep) | (em != em)  # NaN sentinel in rational arrays
                if missing.any():
                    raise _Unscored(int(missing.argmax()), "unresolved load point")
                inl, dnl = _draw_peaks(ep, em, draw)
        except _Unscored as error:
            code, reason = error.args
            self.unscored.append((draw, code, reason))
            self.failures += 1
            return
        magnitude = max(inl._magnitude, dnl._magnitude)
        if self.peak_inl is None or magnitude > max(self.peak_inl._magnitude, self.peak_dnl._magnitude):
            self.worst_draw_peaks = {"inl": inl, "dnl": dnl}
        if self.peak_inl is None or self.peak_inl._magnitude < inl._magnitude:
            self.peak_inl = inl
        if self.peak_dnl is None or self.peak_dnl._magnitude < dnl._magnitude:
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
    # Both precisions must see the same nominal data while draws are streamed.
    xy, nominal = _measurements(coordinates).copy(), _measurements(nominal).copy()
    offsets = [gradient_offsets(xy, nominal, r.gradient) for r in results]
    gradient_scale = abs(xy).max() * abs(nominal).max() / 6200

    @cache
    def exact_offsets(gradient):
        return _gradient_offsets(_fractions(xy), _fractions(nominal), gradient)

    for batch in batches:
        grid = LoadGrid(p_drops, m_drops, batch)
        if results[0].draws + len(batch) > DRAWS:
            raise ValueError("more than 10,000 draws supplied")
        for result, offset in zip(results, offsets):
            exact_gradient = partial(exact_offsets, result.gradient)
            p, m, error = grid._bounded_solve(
                offset, gradient_scale if result.gradient[1] else 0, exact_gradient)
            for i in range(len(p)):
                result._add_draw(p[i], m[i], error[i], partial(grid._exact_draw, i, exact_gradient))
    if results[0].draws != DRAWS:
        raise ValueError(f"expected 10,000 draws, got {results[0].draws}")
    return results
