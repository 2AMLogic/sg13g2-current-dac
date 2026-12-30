"""Coverage of the clock-to-gate skew vectors in target-spec.md section 1."""

import itertools
import unittest

CARRIES = [(16 * u - 1, 16 * u) for u in range(1, 64)]
ALIGNED = CARRIES + [(b, a) for a, b in CARRIES] + [(0, 1023), (1023, 0)]
LOW_BITS = [(496 + a, 496 + b) for a, b in itertools.permutations(range(16), 2)]


def moves(old, new):
    """Direction of each binary control: +1 rising, -1 falling, 0 quiet."""
    return tuple((new >> i & 1) - (old >> i & 1) for i in range(4))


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


if __name__ == "__main__":
    unittest.main()
