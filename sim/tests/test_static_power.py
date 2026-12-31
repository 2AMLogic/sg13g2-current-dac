import unittest

from sim.static_power.decoder import estimate
from sim.static_power.run import power


class StaticPowerTest(unittest.TestCase):
    def test_supply_branches_at_each_endpoint(self):
        # VCAS returns 1 µA from the array, so the receiver can take 31 µA
        # from a 30 µA pin. The follower measurement already includes VBIAS load.
        op = {
            "vcas_v": 0.5, "receiver_a": 31e-6, "array_vcas_a": -1e-6,
            "follower_a": 6e-6, "array_vbias_a": 2e-6,
        }
        for selection, pins, gates, switch_mw in [
            ("P", (2e-3, -2e-6), (3e-6, -1e-6), 0.0036),
            ("M", (-2e-6, 2e-3), (-1e-6, 5e-6), 0.0060),
        ]:
            with self.subTest(selection=selection):
                op.update(zip(("p_a", "m_a"), pins))
                op.update(zip(("gp_a", "gm_a"), gates))
                terms = power(1.20, 30, selection, op, decoder_mw=0.001)
                local_mw = 0.0072 + switch_mw + 0.001
                self.assertAlmostEqual(terms["receiver_mw"], 0.0155)
                self.assertAlmostEqual(terms["reference_mw"], 0.015)
                self.assertAlmostEqual(terms["reference_headroom_mw"], 0.028)
                self.assertAlmostEqual(terms["follower_mw"], 0.0072)
                self.assertAlmostEqual(terms["switch_gate_mw"], switch_mw)
                self.assertAlmostEqual(terms["deselected_pullup_mw"], -0.0024)
                self.assertAlmostEqual(terms["pullups_mw"], 2.3976)
                self.assertAlmostEqual(terms["local_mw"], local_mw)
                self.assertAlmostEqual(terms["local_headroom_mw"], 1.80 - local_mw)

    def test_decoder_liberty_matches_and_proxies(self):
        totals = {"typ": 0.001, "slow": 0.003, "fast": 0.002}
        for point, lib, basis in [
            (("ff", -40, 1.32), "fast", "matched"),
            (("ss", 125, 1.08), "slow", "matched"),
            (("tt", 27, 1.2), "typ", "25C_proxy"),
            (("ff", 125, 1.32), "slow", "max_library_proxy"),
            (("sf", -40, 1.32), "slow", "max_library_proxy"),
            (("fs", 125, 1.08), "slow", "max_library_proxy"),
        ]:
            with self.subTest(point=point):
                self.assertEqual(estimate(*point, totals),
                                 {"decoder_lib": lib, "decoder_basis": basis, "decoder_mw": totals[lib]})
