"""Check the continuous-time, loaded-output SFDR example in target-spec.md §4."""

import unittest

import numpy as np


CLOCKS = 4096
CLOCK_PS = 10_000
CARRIER_BIN = 1843
BINS = np.arange(1, CLOCKS // 2 + 1)
RISE_DELAY_PS = 466.5
FALL_DELAY_PS = 446.5
RAMP_PS = 100
LOAD_OHMS = 50
TAU_PS = LOAD_OHMS * 1.0  # 1 pF per pin


def ramp_response(elapsed_ps):
    """Unit linear ramp through the first-order load, including its settling tail."""
    during = np.clip(elapsed_ps, 0, RAMP_PS)
    after = np.maximum(elapsed_ps - RAMP_PS, 0)
    lag = -TAU_PS * np.expm1(-during / TAU_PS) * np.exp(-after / TAU_PS)
    return (during - lag) / RAMP_PS


def loaded_voltage(times_ps):
    """One row per clock, at the given times after its rising edge."""
    phase = (CARRIER_BIN * np.arange(CLOCKS)) % CLOCKS
    code = np.clip(np.floor(512 + 511.5 * np.sin(2 * np.pi * phase / CLOCKS)), 0, 1023)
    settled = LOAD_OHMS * 0.002 * (2 * code / 1023 - 1)  # V_M - V_P
    previous = np.roll(settled, 1)
    change = (settled - previous)[:, None]
    # After more than 180 time constants the previous ramp has settled to machine precision.
    rising = ramp_response(times_ps - RISE_DELAY_PS)
    falling = ramp_response(times_ps - FALL_DELAY_PS)
    return previous[:, None] + change * np.where(change >= 0, rising, falling)


def linear_segment_coefficients(times_ps, voltage):
    """Integrate each linear voltage segment over the full record using §4."""
    frequency = BINS[:, None] / (CLOCKS * CLOCK_PS)
    width = np.diff(times_ps)
    midpoint = times_ps[:-1] + width / 2
    kernel = np.sinc(frequency * width) * np.exp(-2j * np.pi * frequency * midpoint)

    # All clocks in this fixture use the same relative knots. The FFT sums the
    # clock-start phase factors for each segment, preserving its width and area.
    changes = np.fft.rfft(np.diff(voltage, axis=1), axis=0)[BINS]
    boundary = voltage[0, 0] - voltage[-1, -1]
    return (boundary + (changes * kernel).sum(axis=1)) / (2j * np.pi * BINS)


def sfdr(coefficients):
    amplitude = np.abs(coefficients)
    carrier = amplitude[CARRIER_BIN - 1]
    amplitude[CARRIER_BIN - 1] = 0
    peak = np.argmax(amplitude)
    return BINS[peak], 20 * np.log10(carrier / amplitude[peak])


class LoadedOutputSFDR(unittest.TestCase):
    def test_edge_resolved_integral_rejects_delayed_ramps(self):
        for step_ps in (5, 2.5):
            with self.subTest(step_ps=step_ps):
                # Include both ramp breakpoints and resolve the RC tails.
                end_ps = RISE_DELAY_PS + RAMP_PS + 40 * TAU_PS
                edge_times = np.arange(FALL_DELAY_PS, end_ps + step_ps, step_ps)
                times = np.r_[0, edge_times, CLOCK_PS]
                spur, dbc = sfdr(linear_segment_coefficients(times, loaded_voltage(times)))
                self.assertEqual(spur, 410)
                self.assertAlmostEqual(dbc, 58.4059, places=3)
                self.assertLess(dbc, 60)

    def test_clock_aligned_point_samples_give_false_pass(self):
        for samples in (32, 64):
            with self.subTest(samples=samples):
                times = np.arange(samples) * CLOCK_PS / samples
                waveform = loaded_voltage(times).ravel()
                spur, dbc = sfdr(np.fft.rfft(waveform)[BINS])
                self.assertEqual(spur, 410)
                self.assertAlmostEqual(dbc, 61.59, delta=0.02)
