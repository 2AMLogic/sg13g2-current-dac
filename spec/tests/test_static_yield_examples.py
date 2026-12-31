"""Verify the seeded §3 experiments using the public scorer and currents in A."""

import unittest

import numpy as np

from spec.static_yield import (
    ACTIVE_SITES, DRAWS, GRADIENTS, N, SITE_GROUPS, ZERO_GRADIENT, LoadGrid,
    endpoint_errors, score_point,
)


UNIT = 0.002 / N
COORDINATES = np.column_stack((ACTIVE_SITES % 32, ACTIVE_SITES // 32)) - 15.5
POINT = {"process": "synthetic", "temperature_c": 27, "supply_v": 1.2, "reference_a": 16 * UNIT}
PROVENANCE = {
    "model": "section 3 planning model",
    "sampler": f"NumPy {np.__version__} PCG64",
    "seeds": {"site": 1302},
    "mapping": {"site": "row-major active sites, same draw in both selections"},
}


def site_tables(sites, drops, loss):
    """Put each site's perturbed I(0) and the continuous I–V loss on its selected leg."""
    tables = np.zeros((len(sites), len(drops), len(drops), 2, 2, N))
    tables[:, :, :, 0, 0] = sites[:, None, None, 0] - loss[None, :, None, None]
    tables[:, :, :, 1, 1] = sites[:, None, None, 1] - loss[None, None, :, None]
    return tables


def evaluate(*, p_gain=1.0, m_gain=1.0, piecewise=False, shared_bias=False,
             sigma=0.0055, gradients=(ZERO_GRADIENT,)):
    site_rng = np.random.Generator(np.random.PCG64(1302))
    group_rng = np.random.Generator(np.random.PCG64(1303))
    unary = SITE_GROUPS >= 4
    site_sigma = np.where(unary, 0.0050, 0.0055) if shared_bias else sigma
    group_sigma = np.sqrt(0.0055**2 - 0.0050**2)
    nominal = UNIT * np.stack((np.broadcast_to(p_gain, N), np.broadcast_to(m_gain, N)))
    if piecewise:
        drops = np.array([0.0, 0.110, 0.150])
        loss = np.minimum(drops, 0.110) / 1e9 + np.maximum(drops - 0.110, 0) / 100e6
    else:
        drops = np.array([0.0, 0.150])
        loss = drops / 100e6

    provenance = PROVENANCE
    if shared_bias:
        provenance = {
            **PROVENANCE,
            "seeds": {**PROVENANCE["seeds"], "group": 1303},
            "mapping": {
                **PROVENANCE["mapping"],
                "group": "one shared error per unary group in decoder order",
            },
        }

    def batches():
        for start in range(0, DRAWS, 100):
            errors = site_sigma * site_rng.standard_normal((min(100, DRAWS - start), N))
            if shared_bias:
                shared = group_rng.standard_normal((len(errors), 63))
                errors[:, unary] += group_sigma * shared[:, SITE_GROUPS[unary] - 4]
            yield site_tables(nominal * (1 + errors[:, None, :]), drops, loss)

    return score_point(batches(), p_drops=drops, m_drops=drops, nominal=nominal,
                       coordinates=COORDINATES, point=POINT, provenance=provenance,
                       gradients=gradients)


class StaticYieldExamples(unittest.TestCase):
    def test_binary_gain_survives_endpoint_fit(self):
        gain = np.where(SITE_GROUPS < 4, 1.04, 1.0)
        sites = UNIT * np.stack((gain, gain))[None, ...]
        drops = np.array([0.0, 0.150])
        p, _ = LoadGrid(drops, drops, site_tables(sites, drops, drops / 100e6)).solve()
        _, dnl = endpoint_errors(p[0])
        self.assertAlmostEqual(dnl[15], -0.60004, places=5)
        result, = evaluate(p_gain=gain, m_gain=gain)
        self.assertEqual(result.failures, DRAWS)
        self.assertEqual(result.unscored, [])

    def test_load_voltage_selects_the_iv_segment(self):
        p_gain = np.ones(N)
        p_gain[(4 <= SITE_GROUPS) & (SITE_GROUPS < 36)] = 0.9994
        p_gain[SITE_GROUPS >= 36] = 1.0006
        loaded, = evaluate(p_gain=p_gain, piecewise=True)
        self.assertLess(loaded.max_drop_v, 0.110)
        self.assertAlmostEqual(loaded.max_drop_v, 0.10006, places=5)
        self.assertEqual(loaded.failures, 194)
        self.assertEqual(loaded.unscored, [])
        shortcut, = evaluate(p_gain=p_gain)
        self.assertEqual(shortcut.failures, 2)
        self.assertEqual(shortcut.unscored, [])

    def test_equal_unit_variance_can_hide_shared_bias_failures(self):
        shared, = evaluate(shared_bias=True)
        self.assertEqual(shared.failures, 1225)
        self.assertEqual(shared.unscored, [])
        self.assertFalse(shared.passed)
        self.assertEqual(shared.provenance["seeds"], {"site": 1302, "group": 1303})

    def test_planning_score(self):
        results = evaluate(gradients=GRADIENTS)
        expected = [(0, 0)] + [(a, s) for a in (0, 45, 90, 135) for s in (-1, 1)]
        self.assertEqual([r.gradient for r in results], expected)
        for result in results:
            with self.subTest(gradient=result.gradient):
                self.assertEqual(result.failures, 1)
                self.assertEqual(result.unscored, [])
                self.assertEqual(result.draws, DRAWS)
                self.assertTrue(result.passed)
                self.assertEqual(result.point, POINT)
                self.assertEqual(result.provenance, PROVENANCE)
        zero = results[0]
        self.assertEqual(zero.peak_inl.trace, "I_P")
        self.assertAlmostEqual(zero.peak_inl.lsb, 0.5071, places=4)

    def test_planning_budget_depends_on_total_spread(self):
        for sigma, failures in ((0.0060, 5), (0.0065, 26), (0.0075, 156)):
            with self.subTest(sigma=sigma):
                result, = evaluate(sigma=sigma)
                self.assertEqual(result.failures, failures)
