"""Loaded differential settling on the synthetic §1 DAC, from a settled old code."""

import unittest

import numpy as np


RAIL_V = 1.20
LOAD_OHM = 50
LOAD_PF = 1.0
FULL_SCALE_A = 0.002
LSB_V = 2 * LOAD_OHM * FULL_SCALE_A / 1023
RAMP_PS = 100


def mean_gate_voltage(code):
    # Eight equal 16 fF capacitors connect node X to these unary gates.
    unary = code // 16
    p_high = sum(group <= unary for group in range(29, 33))
    m_high = sum(group > unary for group in range(33, 37))
    return RAIL_V * (p_high + m_high) / 8


def output_tail(old, new, time_ps):
    """Signed RC mode contributions to V_M − V_P error in endpoint LSBs after the ramp."""
    # Pin P connects to X through 40 kΩ. The eight capacitors at X see the
    # mean gate ramp. Ohms times pF give ps. M has only its external load.
    pin_rate = 1 / (LOAD_OHM * LOAD_PF)
    p_to_x = 1 / (40_000 * LOAD_PF)
    x_to_p = 1 / (40_000 * (8 * 0.016))
    rates, modes = np.linalg.eig([
        [-pin_rate - p_to_x, p_to_x, 0],
        [x_to_p, -x_to_p, 0],
        [0, 0, -pin_rate],
    ])

    # Track P, X and M relative to their instantaneous DC solutions. Those
    # DC voltages ramp by -step, -step and +step as P's sink current changes.
    # Capacitive feedthrough adds the mean gate slope at X during the ramp.
    step = (new - old) * LSB_V / 2
    gate_step = mean_gate_voltage(new) - mean_gate_voltage(old)
    forcing = np.array([step, step + gate_step, -step]) / RAMP_PS
    # Each mode starts at zero, integrates constant forcing for 100 ps,
    # then decays freely. Project the modes onto the loaded pin difference.
    at_ramp_end = np.linalg.solve(modes, forcing) * np.expm1(rates * RAMP_PS) / rates
    tail = at_ramp_end * np.exp(rates * (time_ps - RAMP_PS))
    return (modes[2] - modes[0]) * tail / LSB_V


class LoadedOutputSettling(unittest.TestCase):
    def test_minimum_vectors_settle(self):
        # Reversing a transition negates every mode. With the unary gates
        # quiet, error scales with code distance, largest at 496 ↔ 511.
        cases = [(0, 1023), (496, 511)]
        cases.extend((k - 1, k) for k in range(16, 1024, 16))
        # All modes decay. Their absolute sum at 9 ns bounds the whole window.
        bound = max(np.abs(output_tail(old, new, 9000)).sum() for old, new in cases)
        self.assertAlmostEqual(bound, 0.169, delta=0.0005)
        self.assertLess(bound, 0.5)

    def test_four_unary_gates_switch_together_and_miss_deadline(self):
        for old, new in ((448, 512), (512, 448)):
            with self.subTest(old=old, new=new):
                at_deadline = abs(output_tail(old, new, 9000).sum())
                before_next_edge = abs(output_tail(old, new, 10_000).sum())
                self.assertAlmostEqual(at_deadline, 0.682, delta=0.0005)
                self.assertAlmostEqual(before_next_edge, 0.561, delta=0.0005)
                self.assertGreater(at_deadline, 0.5)
