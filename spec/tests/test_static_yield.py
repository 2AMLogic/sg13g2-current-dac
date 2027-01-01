"""Independent load-line, gradient and failure fixtures for the static-yield scorer."""

import json
import unittest
from unittest.mock import patch

import numpy as np

from spec.static_yield import (
    CODES, DRAWS, GRADIENTS, LOAD, N, CaseResult, LoadGrid,
    gradient_offsets, score_point,
)


class LoadedResponse(unittest.TestCase):
    p_axis = [0, 0.110, 0.150]
    m_axis = [0, 0.070, 0.150]
    # Per-site zero-drop currents in A, indexed by (selection, pin).
    zero = 1e-6 * np.array([[3.00, 0.20], [0.30, 2.50]])

    def setUp(self):
        currents = np.empty((1, 3, 3, 2, 2, N))
        for i, dp in enumerate(self.p_axis):
            for j, dm in enumerate(self.m_axis):
                p_loss = 0.001 * dp + 0.003 * max(0, dp - 0.110) + 0.0004 * dm
                m_loss = 0.0002 * dp + 0.0015 * dm
                currents[:, i, j] = (self.zero - np.array([p_loss, m_loss]) / N)[:, :, None]
        self.grid = LoadGrid(self.p_axis, self.m_axis, currents)

    def test_coupled_load_above_breakpoint_with_deselected_leakage(self):
        p, m = self.grid.solve()
        for k in (0, 15, 16, 511, N):
            source = k * self.zero[0] + (N - k) * self.zero[1]
            # With the two 50-ohm loads, (1/R + G) d = J(0). Only the
            # full-scale sample in this set is on the second P segment.
            matrix = np.array([[0.021, 0.0004], [0.0002, 0.0215]])
            if k == N:
                matrix[0, 0] += 0.003
                source[0] += 0.003 * 0.110  # continuity at the knee
            expected = np.linalg.solve(matrix, source)
            np.testing.assert_allclose([LOAD * p[0, k], LOAD * m[0, k]], expected,
                                       rtol=0, atol=1e-14)
        self.assertGreater(LOAD * p[0, N], 0.110)

    def test_shared_vertex_checks_the_dynamics_in_each_incident_sector(self):
        unit = 2.0**-20
        center = N * unit
        axis = LOAD * np.array([0, center, 2 * center])
        currents = np.ma.array(np.zeros((4, 3, 3, 2, 2, N)))
        currents[..., 0, 0, :] = currents[..., 1, 1, :] = unit
        for i, x in enumerate((-center, 0, center)):
            for j, y in enumerate((-center, 0, center)):
                coupling = 2 * min(max(x, 0), max(y, 0))
                currents[:, i, j, :, 0, 495] += center + coupling
                currents[1, i, j, :, 1, 495] += coupling
                currents[2, i, j, :, 0, 495] -= coupling / 2
        currents[3, 0, 0, 0, 0, 495] = np.ma.masked
        # At code 0 the first residual is (x - coupling, y). y decays and
        # drives x to zero even though one sector's linearization is a saddle.
        # The second draw has an outward invariant ray along x = y > 0.
        p, m = LoadGrid(axis, axis, currents).solve()
        # Half the coupling makes one sector singular, with its only zero at
        # the vertex. Its zero eigenvector lies outside that sector.
        for stable in (0, 2):
            np.testing.assert_allclose(p[stable], center + CODES * unit, rtol=0, atol=1e-16)
            np.testing.assert_allclose(m[stable], (N - CODES) * unit, rtol=0, atol=1e-16)
        self.assertTrue(np.isnan(p[1, 0]) and np.isnan(m[1, 0]))
        self.assertEqual(p[3, 0], center)
        self.assertTrue(np.isnan(p[3, 1]) and np.isnan(m[3, 1]))

    def test_shared_edge_combines_the_two_half_turns(self):
        # Dynamics about an interior point on the vertical grid line are
        # x' = t*x - y, y' = x. Each half turn takes pi / sqrt(1 - t*t/4)
        # and multiplies the radius by exp(t*time/2).
        unit = 2.0**-10
        p_axis, m_axis = LOAD * unit * np.array([0, 1, 2]), LOAD * unit * np.array([0, 2])
        currents = np.zeros((3, 3, 2, 2, 2, N))
        for draw, damping in enumerate((-1.5, -0.5, -1.0)):
            for i, x in enumerate((-unit, 0, unit)):
                t = damping if x < 0 else 1.0
                for j, y in enumerate((-unit, unit)):
                    currents[draw, i, j, :, 0, 495] = unit + (1 + t) * x - y
                    currents[draw, i, j, :, 1, 495] = unit + y + x
        # A small code-dependent M injection moves other roots off the edge.
        currents[..., 0, 1, :] += unit / 2048
        grid = LoadGrid(p_axis, m_axis, currents)
        p, m = grid.solve()
        np.testing.assert_allclose([p[0, 0], m[0, 0]], unit)
        self.assertTrue(np.isnan(p[1:, 0]).all() and np.isnan(m[1:, 0]).all())
        # Sub-ulp displacements from the line belong to just one focus.
        offset = np.zeros((2, N + 1))
        offset[1, 0] = np.spacing(unit) / 4
        p, m = grid.solve(offset)
        np.testing.assert_allclose(p[:, 0], unit)
        p, m = grid.solve(-offset)
        self.assertTrue(np.isnan(p[:, 0]).all())

    def test_neutral_trace_is_certified_against_roundoff(self):
        # x = d_P/50, y = d_M/50. About every code's root, x' = -y and y' = x,
        # so nothing decays although binary64 gives some traces a negative sign.
        span, step = 2.0**-9, 2.0**-22
        currents = np.zeros((1, 2, 2, 2, 2, N))
        for i, x in enumerate((0, span)):
            for j, y in enumerate((0, span)):
                currents[0, i, j, :, :, 0] = np.array([x - y, x + y])
        currents[..., 1] = [0.0009, -0.0011]
        currents[:, :, :, 0] -= step
        p, m = LoadGrid([0, LOAD * span], [0, LOAD * span], currents).solve()
        self.assertTrue(np.isnan(p).all() and np.isnan(m).all())

    def test_membership_at_an_outer_grid_limit_is_exact(self):
        unit = 2.0**-19
        full = LOAD * N * unit
        currents = np.zeros((1, 2, 2, 2, 2, N))
        currents[..., 0, 0, :] = currents[..., 1, 1, :] = unit
        for limit, inside in ((np.nextafter(full, 0), False), (full, True),
                              (np.nextafter(full, np.inf), True)):
            for pin in (0, 1):
                with self.subTest(limit=limit, pin=pin):
                    axes = [[0, 0.125], [0, 0.125]]
                    axes[pin] = [0, limit]
                    p, m = LoadGrid(*axes, currents).solve()
                    code = (N, 0)[pin]
                    self.assertEqual(np.isfinite(p[0, code]), inside)
                    self.assertEqual(np.isfinite(m[0, code]), inside)
                    self.assertTrue(np.isfinite(p[0, 1:N]).all())

    def test_rail_root_settles_inside_the_characterized_domain(self):
        # x = d_P/50 >= 0, y = d_M/50 - full. At code 0 the root is on the
        # x = 0 limit, y decays and drives x to zero.
        unit = 2.0**-20
        full = N * unit
        axis = LOAD * np.array([0, full, 2 * full])
        currents = np.zeros((3, 3, 3, 2, 2, N))
        currents[..., 0, 0, :] = currents[..., 1, 1, :] = unit
        for i, x in enumerate((0, full, 2 * full)):
            for j, y in enumerate((-full, 0, full)):
                currents[:, i, j, :, 0, 495] += 2 * min(x, max(y, 0))
                # Push the flow out across the limit on the second draw, and
                # repel along it on the third.
                currents[1, i, j, :, 0, 495] -= abs(y) / 2
                currents[2, i, j, :, 1, 495] += 2 * y
        p, m = LoadGrid(axis, axis, currents).solve()
        np.testing.assert_allclose(p[0], CODES * unit, rtol=0, atol=1e-16)
        np.testing.assert_allclose(m[0], (N - CODES) * unit, rtol=0, atol=1e-16)
        self.assertTrue(np.isnan(p[1:, 0]).all() and np.isnan(m[1:, 0]).all())

    def test_rounded_away_endpoint_survives_grid_refinement(self):
        # The full-scale P drop is about 1e-17 V inside the upper limit. A
        # narrow last cell rounds the candidate outside its membership.
        unit = 0.002 / N
        currents = np.zeros((1, 3, 2, 2, 2, N))
        currents[..., 0, 0, :] = currents[..., 1, 1, :] = unit
        for p_axis in ([0, 0.1], [0, 0.099, 0.1]):
            with self.subTest(p_axis=p_axis):
                p, m = LoadGrid(p_axis, [0, 0.15], currents[:, :len(p_axis)]).solve()
                self.assertTrue(np.isfinite(p).all() and np.isfinite(m).all())

    def test_stable_root_on_an_outer_limit_needs_inward_flow(self):
        # x = d_P/50, y = d_M/50. J_P = k*unit + y/4, so both eigenvalues are
        # -1, but at code 1023 the flow leaves across the upper P limit.
        unit = 2.0**-19
        full = N * unit
        currents = np.zeros((1, 2, 2, 2, 2, N))
        currents[..., 0, 0, :] = currents[..., 1, 1, :] = unit
        currents[:, :, 1, :, 0, :] += 2 * full / 4096
        currents[:, :, 1, :, 0, 0] += 2 * full / 4096
        p, m = LoadGrid([0, LOAD * full], [0, LOAD * 2 * full], currents).solve()
        self.assertTrue(np.isnan(p[0, N]) and np.isnan(m[0, N]))

    def test_small_determinant_of_an_attracting_face_is_certified(self):
        # Both perturbations decay as exp(-g*t) about x = (k+1)*unit and
        # y = (1024-k)*unit, although the determinant g*g is tiny.
        span, g, unit = 2.0**-8, 2.0**-24, 2.0**-19
        currents = np.zeros((1, 2, 2, 2, 2, N))
        currents[..., 0, 0, :] = currents[..., 1, 1, :] = g * unit
        for i, x in enumerate((0, span)):
            for j, y in enumerate((0, span)):
                site = currents[0, i, j, :, :, 0]
                site += np.array([(1 - g) * x + g * unit, (1 - g) * y + g * unit])
        p, m = LoadGrid([0, LOAD * span], [0, LOAD * span], currents).solve()
        np.testing.assert_allclose(p[0], (CODES + 1) * unit, rtol=0, atol=1e-16)
        np.testing.assert_allclose(m[0], (N + 1 - CODES) * unit, rtol=0, atol=1e-16)

    def test_gradient_at_selected_sites_precedes_both_load_equations(self):
        # Use two asymmetric placed coordinates and unequal nominal P/M currents.
        # At code 1 only site 495 selects P. At code 2 its selection and that
        # of site 0 both swap (site 0 and its mirror make up the 2-LSB group).
        xy = np.zeros((N, 2))
        xy[495], xy[0] = (13, -4), (-2, 8)
        nominal = np.ones((2, N)) * 2e-6
        nominal[:, 495] = [3.5e-6, 2.4e-6]
        nominal[:, 0] = [1.9e-6, 4.1e-6]
        directions = {0: (1, 0), 45: (1, 1), 90: (0, 1), 135: (-1, 1)}
        for angle, sign in GRADIENTS:
            dx, dy = directions[angle]
            scale = sign * 0.0025 / (15.5 * (abs(dx) + abs(dy)))
            g_lsb = scale * (13 * dx - 4 * dy)
            g_pair = scale * (-2 * dx + 8 * dy)
            offset = gradient_offsets(xy, nominal, (angle, sign))
            p, m = self.grid.solve(offset)
            for k, expected_offset in (
                (1, [g_lsb * 3.5e-6, g_pair * 4.1e-6]),
                (2, [g_pair * 1.9e-6, g_lsb * 2.4e-6]),
            ):
                with self.subTest(angle=angle, sign=sign, code=k):
                    source = k * self.zero[0] + (N - k) * self.zero[1]
                    expected = np.linalg.solve([[0.021, 0.0004], [0.0002, 0.0215]],
                                               source + expected_offset)
                    np.testing.assert_allclose([p[0, k], m[0, k]], expected / LOAD,
                                               rtol=0, atol=1e-17)


class DrawAccounting(unittest.TestCase):
    def test_each_trace_fits_its_own_endpoints_and_half_lsb_passes(self):
        result = CaseResult({}, {}, (0, 0))
        p, m = 3.0 + 2 * CODES, 1.0 + 6 * (N - CODES)
        m[42] += 3  # exactly 0.5 M-leg LSB
        result.add_draw(p, m)
        self.assertEqual(result.failures, 0)
        self.assertEqual(result.peak_inl.trace, "-I_M")
        self.assertEqual(result.peak_inl.code, 42)
        self.assertEqual(result.peak_inl.lsb, 0.5)
        m[43] -= 1.5  # 0.75 LSB step error, still only 0.5 LSB peak INL
        result.add_draw(p, m)
        self.assertEqual(result.failures, 1)
        self.assertEqual(result.peak_dnl.trace, "-I_M")
        self.assertEqual(result.peak_dnl.code, 43)
        self.assertEqual(result.peak_dnl.lsb, 0.75)
        self.assertEqual(result.worst_draw, 1)
        record = json.loads(json.dumps(result.record(), allow_nan=False))
        self.assertEqual(record["peak_inl"]["draw"], 0)
        self.assertEqual(record["worst_draw_peaks"]["inl"],
                         {"lsb": 0.5, "draw": 1, "trace": "-I_M", "code": 42})
        self.assertEqual(record["worst_draw_peaks"]["dnl"],
                         {"lsb": 0.75, "draw": 1, "trace": "-I_M", "code": 43})

    def test_missing_unstable_out_of_range_and_unresolved_samples(self):
        drops = np.array([0, 0.15])
        currents = np.zeros((4, 2, 2, 2, 2, N))
        currents[:, :, :, 0, 0] = 2e-6
        currents[:, :, :, 1, 1] = 2e-6
        # No intersection: J_P = d_P/R + 1 mA for every code.
        currents[0, :, :, :, 0] = ((drops / LOAD + 1e-3) / N)[:, None, None, None]
        # The intersection at 50 mV repels perturbations on P.
        currents[1, :, :, :, 0] = ((2 * drops - 0.05) / (LOAD * N))[:, None, None, None]
        # Each additional P-selected unit pushes the root towards/out of range.
        currents[2, :, :, 0, 0] = 4e-6
        # A missing P-selected measurement on site 495 first affects code 1.
        currents[3, 0, 0, 0, 0, 495] = np.nan
        p, m = LoadGrid(drops, drops, currents).solve()
        result = CaseResult({}, {}, (0, 0))
        for pd, md in zip(p, m):
            result.add_draw(pd, md)
        self.assertEqual(result.draws, 4)
        self.assertEqual(result.failures, 4)
        self.assertIsNone(result.worst_draw)
        self.assertEqual([(draw, code) for draw, code, _ in result.unscored],
                         [(0, 0), (1, 0), (2, 751), (3, 1)])

    def test_multiple_roots_and_a_continuum_fail_closed(self):
        # The P residual changes sign twice inside the characterization window.
        p_drops = np.array([0, 0.075, 0.15])
        residual = np.array([-0.01, 0.01, -0.01])
        currents = np.zeros((2, 3, 2, 2, 2, N))
        currents[0, :, :, :, 0] = ((p_drops - residual) / (LOAD * N))[:, None, None, None]
        currents[1, :, :, :, 0] = (p_drops / (LOAD * N))[:, None, None, None]
        currents[:, :, :, :, 1] = 1e-6
        p, m = LoadGrid(p_drops, [0, 0.15], currents).solve()
        self.assertTrue(np.isnan(p).all())
        self.assertTrue(np.isnan(m).all())

    def test_nonpositive_slope_identifies_trace_and_draw(self):
        p, m = CODES.astype(float), (N - CODES).astype(float)
        result = CaseResult({}, {}, (0, 0))
        result.add_draw(p, m)
        result.add_draw(p, m[::-1])
        result.add_draw(np.ones_like(p), m)
        self.assertEqual(result.draws, 3)
        self.assertEqual(result.failures, 2)
        self.assertEqual([(i, k) for i, k, _ in result.unscored], [(1, N), (2, N)])
        self.assertIn("-I_M", result.unscored[0][2])
        self.assertIn("I_P", result.unscored[1][2])
        self.assertEqual(result.worst_draw, 0)

    def test_twenty_and_twenty_one_failures_on_the_same_ten_thousand_draws(self):
        drops = [0, 0.15]
        good = np.zeros((1, 2, 2, 2, 2, N))
        unit = 0.002 / N
        good[:, :, :, 0, 0] = good[:, :, :, 1, 1] = unit
        bad = np.ma.array(np.repeat(good, 21, axis=0))
        bad[:19, 0, 0, 0, 0, 495] = np.ma.masked
        bad[19, :, :, 0, 0, 495] += unit
        bad[20, :, :, 0, 0, 495] += 0.4995 * unit

        def batches():
            for start in range(0, DRAWS - len(bad), 100):
                count = min(100, DRAWS - len(bad) - start)
                yield np.broadcast_to(good, (count, *good.shape[1:]))
            yield bad

        xy = np.zeros((N, 2))
        xy[495] = (15.5, 0)
        point = {"reference_a": 16 * unit}
        provenance = {"model": "test v1", "mapping": {"lsb": 495}, "seed": 123}
        zero, positive = score_point(
            batches(), p_drops=drops, m_drops=drops, nominal=np.full((2, N), unit),
            coordinates=xy, point=point, provenance=provenance,
            gradients=[(0, 0), (0, 1)],
        )
        self.assertEqual((zero.failures, positive.failures), (20, 21))
        self.assertTrue(zero.passed)
        self.assertFalse(positive.passed)
        point["reference_a"] *= 1.02
        provenance["mapping"]["lsb"] = 0
        for result in (zero, positive):
            record = result.record()
            self.assertEqual(record["passed"], result.passed)
            self.assertEqual(record["passing_draws"], DRAWS - result.failures)
            self.assertEqual(record["point"], {"reference_a": 16 * unit})
            self.assertEqual(record["provenance"], {"model": "test v1", "mapping": {"lsb": 495},
                                                    "seed": 123})
            self.assertEqual(result.draws, DRAWS)
            self.assertEqual(result.worst_draw, DRAWS - 2)
            self.assertEqual(result.peak_dnl.trace, "I_P")
            self.assertEqual(result.peak_dnl.draw, DRAWS - 2)
            self.assertEqual(result.unscored, [(i, 1, "unresolved load point")
                                               for i in range(DRAWS - 21, DRAWS - 2)])

    @patch("spec.static_yield.DRAWS", 1)
    def test_half_lsb_and_adjacent_site_currents_through_the_load_solver(self):
        unit = 2047 * 2.0**-30
        tie = 3070 * 2.0**-30  # even P steps = 1024, endpoint LSB = 2048
        currents = np.zeros((1, 2, 2, 2, 2, N))
        currents[..., 0, 0, :] = currents[..., 1, 1, :] = unit
        for extent in (0.125, 0.150):
            for lsb_site, failures in ((np.nextafter(tie, 0), 0), (tie, 0),
                                       (np.nextafter(tie, np.inf), 1)):
                with self.subTest(extent=extent, lsb_site=lsb_site):
                    currents[..., 0, 0, 495] = lsb_site
                    case, = score_point(
                        [currents], p_drops=[0, extent], m_drops=[0, extent],
                        nominal=np.full((2, N), unit), coordinates=np.zeros((N, 2)),
                        point={}, provenance={}, gradients=[(0, 0)],
                    )
                    self.assertEqual(case.unscored, [])
                    self.assertEqual(case.failures, failures)
                    if lsb_site == tie:
                        self.assertEqual(case.peak_dnl.lsb, 0.5)
                        grid = LoadGrid([0, extent], [0, extent], currents)
                        p, m = grid.solve()
                        np.testing.assert_array_equal(p[0], CODES * unit + (CODES % 2) * (tie - unit))
                        np.testing.assert_array_equal(m[0], (N - CODES) * unit)

    @patch("spec.static_yield.DRAWS", 1)
    def test_half_lsb_refinement_uses_the_gradient_and_loaded_response(self):
        q = 2.0**-30
        currents = np.zeros((1, 2, 2, 2, 2, N))
        currents[..., 0, 0, :] = currents[..., 1, 1, :] = 2047 * q
        # Site 0 sinks -d_P/64 in either selection. All P steps and their
        # endpoint LSB are scaled by 1/(1 + 50/64), a non-dyadic factor.
        currents[:, 1, :, :, 0, 0] -= 0.125 / 64
        xy = np.zeros((N, 2))
        xy[495, 0] = 15.5
        nominal = np.zeros((2, N))
        tie = 400 * 1023 * q  # the positive gradient adds 1023*q at the LSB site
        for site, failures in ((tie, 0), (np.nextafter(tie, np.inf), 1)):
            nominal[0, 495] = site
            case, = score_point([currents], p_drops=[0, 0.125], m_drops=[0, 0.125],
                                nominal=nominal, coordinates=xy, point={}, provenance={},
                                gradients=[(0, 1)])
            self.assertEqual(case.unscored, [])
            self.assertEqual(case.failures, failures)
            if site == tie:
                self.assertEqual(case.record()["peak_dnl"]["lsb"], 0.5)

    def test_incomplete_case_cannot_be_reported(self):
        with self.assertRaisesRegex(ValueError, "expected 10,000 draws, got 0"):
            score_point([], p_drops=[0, 0.15], m_drops=[0, 0.15], nominal=np.ones((2, N)),
                        coordinates=np.zeros((N, 2)), point={}, provenance={})
