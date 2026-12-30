"""Verify the synthetic static-yield examples in target-spec.md §3."""

import unittest

import numpy as np


BATCH_SIZE = 250
DRAWS = 10_000
CODES = np.arange(1024)
FULL_SCALE_CODE = 1023
UNIT_CURRENT = 0.002 / FULL_SCALE_CODE
LOAD = 50
GROUP_SIZES = np.array([1, 2, 4, 8] + [16] * 63)
GROUP_STARTS = np.r_[0, np.cumsum(GROUP_SIZES[:-1])]
BINARY_ENABLES = (np.arange(16) >> np.arange(4)[:, None]) & 1


def active_site_groups():
    """Return the decoder group for each active site, in row-major order."""
    groups = np.full(1024, -1)
    left = np.delete(np.arange(512), 495)
    pair_groups = np.repeat(np.arange(1, 67), GROUP_SIZES[1:] // 2)
    groups[left] = pair_groups
    groups[1023 - left] = pair_groups
    groups[495] = 0
    return groups[groups >= 0]


SITE_GROUPS = active_site_groups()
GROUP_ORDER = np.argsort(SITE_GROUPS, kind="stable")


def selected_sums(site_currents):
    grouped = np.add.reduceat(site_currents[:, GROUP_ORDER], GROUP_STARTS, axis=1)
    binary = grouped[:, :4] @ BINARY_ENABLES
    unary = np.pad(grouped[:, 4:].cumsum(axis=1), ((0, 0), (1, 0)))
    selected = (unary[:, :, None] + binary[:, None, :]).reshape(-1, len(CODES))
    return selected, grouped.sum(axis=1, keepdims=True)


def load_currents(p_sites, m_sites, resistance):
    """Solve the load lines for one linear segment, with currents in unit LSBs."""
    p_selected, _ = selected_sums(p_sites)
    m_selected, m_total = selected_sums(m_sites)
    p = p_selected / (1 + LOAD * CODES / resistance)
    m = (m_total - m_selected) / (1 + LOAD * (FULL_SCALE_CODE - CODES) / resistance)
    return p, m


def endpoint_errors(trace):
    slope = (trace[:, -1:] - trace[:, :1]) / FULL_SCALE_CODE
    inl = (trace - trace[:, :1]) / slope - CODES
    dnl = np.diff(trace, axis=1) / slope - 1
    return inl, dnl


def evaluate(
    *, p_gain=1.0, m_gain=1.0, resistance=100e6, shared_bias=False, sigma=0.0055
):
    site_rng = np.random.Generator(np.random.PCG64(1302))
    group_rng = np.random.Generator(np.random.PCG64(1303))
    unary = SITE_GROUPS >= 4
    site_sigma = np.where(unary, 0.0050, 0.0055) if shared_bias else sigma
    group_sigma = np.sqrt(0.0055**2 - 0.0050**2)
    failures = 0
    max_drop = 0.0
    p_peak = 0.0
    for _ in range(DRAWS // BATCH_SIZE):
        errors = site_sigma * site_rng.standard_normal((BATCH_SIZE, FULL_SCALE_CODE))
        if shared_bias:
            group_errors = group_sigma * group_rng.standard_normal((BATCH_SIZE, 63))
            errors[:, unary] += group_errors[:, SITE_GROUPS[unary] - 4]
        p, m = load_currents(p_gain * (1 + errors), m_gain * (1 + errors), resistance)
        max_drop = max(max_drop, LOAD * UNIT_CURRENT * max(p.max(), m.max()))
        failed = np.zeros(len(p), dtype=bool)
        for trace in (p, -m, p - m):
            inl, dnl = endpoint_errors(trace)
            failed |= (np.abs(inl).max(axis=1) > 0.5) | (np.abs(dnl).max(axis=1) > 0.5)
            if trace is p:
                p_peak = max(p_peak, np.abs(inl).max(), np.abs(dnl).max())
        failures += np.count_nonzero(failed)
    return failures, max_drop, p_peak


class StaticYieldExamples(unittest.TestCase):
    def test_binary_gain_survives_endpoint_fit(self):
        gain = np.where(SITE_GROUPS < 4, 1.04, 1.0)[None, :]
        p, _ = load_currents(gain, gain, 100e6)
        _, dnl = endpoint_errors(p)
        self.assertAlmostEqual(dnl[0, 15], -0.60004, places=5)
        self.assertEqual(evaluate(p_gain=gain, m_gain=gain)[0], 10_000)

    def test_load_voltage_selects_the_iv_segment(self):
        p_gain = np.ones(FULL_SCALE_CODE)
        p_gain[(4 <= SITE_GROUPS) & (SITE_GROUPS < 36)] = 0.9994
        p_gain[SITE_GROUPS >= 36] = 1.0006
        failures, max_drop, _ = evaluate(p_gain=p_gain, resistance=1e9)
        # Both load lines intersect on the first segment in every draw and code.
        self.assertLess(max_drop, 0.110)
        self.assertAlmostEqual(max_drop, 0.10006, places=5)
        self.assertEqual(failures, 194)
        self.assertEqual(evaluate(p_gain=p_gain, resistance=100e6)[0], 2)

    def test_equal_unit_variance_can_hide_shared_bias_failures(self):
        self.assertEqual(evaluate(shared_bias=True)[0], 1225)
        self.assertEqual(evaluate()[0], 1)

    def test_planning_score_at_zero_gradient(self):
        failures, _, p_peak = evaluate()
        self.assertEqual(failures, 1)
        self.assertAlmostEqual(p_peak, 0.5071, places=4)

    def test_planning_budget_depends_on_total_spread(self):
        for sigma, failures in ((0.0060, 5), (0.0065, 26), (0.0075, 156)):
            with self.subTest(sigma=sigma):
                self.assertEqual(evaluate(sigma=sigma)[0], failures)
