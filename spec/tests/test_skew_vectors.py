"""Clock-to-gate skew vectors and coverage rule in target-spec.md section 1."""

import itertools
import math
import unittest

CARRIES = [(16 * u - 1, 16 * u) for u in range(1, 64)]
ALIGNED = CARRIES + [(b, a) for a, b in CARRIES] + [(0, 1023), (1023, 0)]
LOW_BITS = [(496 + a, 496 + b) for a, b in itertools.permutations(range(16), 2)]


def moves(old, new):
    """Direction of each binary control: +1 rising, -1 falling, 0 quiet."""
    return tuple((new >> i & 1) - (old >> i & 1) for i in range(4))


def crossing(tau, ramp=100.0):
    """50% crossing (ps) of an RC load driven by a linear ramp, for tau >= 72."""
    return tau * math.log(2 * tau / ramp * math.expm1(ramp / tau))


def crossing_mixed(tau_a, tau_b, ramp=100.0):
    """50% crossing of the mean of two such responses, found by bisection."""
    def level(t):
        return sum(
            1 - tau / ramp * math.expm1(ramp / tau) * math.exp(-t / tau)
            for tau in (tau_a, tau_b)
        ) / 2

    low, high = ramp, 2000.0
    for _ in range(60):
        mid = (low + high) / 2
        low, high = (mid, high) if level(mid) < 0.5 else (low, mid)
    return high


# Synthetic fixture, not the DAC: 1 kohm drivers, 50 fF unary gates, 100 fF
# binary gates and 65 fF between binary gates 0 and 1 (on each side).
UNARY = crossing(50.0)
ALONE = crossing(100.0)
TOGETHER = ALONE  # no current in the coupling capacitor
ONE_QUIET = crossing_mixed(100.0, 230.0)
OPPOSED = crossing(230.0)


def crossings(old, new):
    """Crossing time of each changing gate; M mirrors P, so P stands for both."""
    binary = moves(old, new)
    times = {}
    for bit in range(4):
        if not binary[bit]:
            continue
        if bit > 1:
            times[bit] = ALONE
        elif not binary[1 - bit]:
            times[bit] = ONE_QUIET
        else:
            times[bit] = TOGETHER if binary[0] == binary[1] else OPPOSED
    first, last = sorted((old >> 4, new >> 4))
    times.update({4 + group: UNARY for group in range(first, last)})
    return times


def skew(old, new):
    times = crossings(old, new).values()
    return max(times) - min(times)


def gate_bounds(vectors):
    bounds = {}
    for vector in vectors:
        for gate, time in crossings(*vector).items():
            low, high = bounds.get(gate, (time, time))
            bounds[gate] = (min(low, time), max(high, time))
    return bounds


class SkewVectorTests(unittest.TestCase):
    def test_carries_and_full_scale_move_binary_controls_together(self):
        self.assertEqual({moves(*v) for v in ALIGNED}, {(1,) * 4, (-1,) * 4})

    def test_low_bit_changes_reach_every_binary_switching_combination(self):
        self.assertEqual(len(LOW_BITS), 240)
        covered = {moves(*v) for v in ALIGNED + LOW_BITS}
        expected = set(itertools.product((-1, 0, 1), repeat=4)) - {(0,) * 4}
        self.assertEqual(covered, expected)
        self.assertEqual(moves(497, 498), (-1, 1, 0, 0))

    def test_low_bit_changes_keep_unary_groups_quiet(self):
        self.assertEqual({code >> 4 for v in LOW_BITS for code in v}, {31})

    def test_covered_gate_ranges_do_not_bound_same_change_skew(self):
        required = ALIGNED + LOW_BITS
        # Every low-nibble change, with the unary groups quiet, rising or falling.
        legal = [
            (16 * old_u + a, 16 * new_u + b)
            for a, b in itertools.product(range(16), repeat=2)
            for old_u, new_u in ((0, 0), (0, 63), (63, 0))
            if 16 * old_u + a != 16 * new_u + b
        ]
        bounds = gate_bounds(required)
        self.assertEqual(bounds, gate_bounds(legal))
        self.assertAlmostEqual(max(map(lambda v: skew(*v), required)), 87.78, delta=0.01)
        self.assertAlmostEqual(skew(1, 18), 119.16, delta=0.01)
        span = max(h for _, h in bounds.values()) - min(
            low for low, _ in bounds.values()
        )
        self.assertGreater(span, 100)


if __name__ == "__main__":
    unittest.main()
