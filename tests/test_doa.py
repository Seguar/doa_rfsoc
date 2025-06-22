"""Offline numerical and wire-format checks. No PYNQ device is required."""

import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "PS/python"))
import hybrid_doa as doa


def plane_wave(angle):
    phase_step = np.exp(-1j * np.pi * np.sin(np.deg2rad(angle)))
    return phase_step ** np.arange(4)


class BufferTests(unittest.TestCase):
    def test_raw(self):
        words = np.array([1, 2, 3, -4, -8192, 8191, 2, 0] * 3, dtype=np.int16)
        data = doa.decode_raw(words)
        self.assertEqual(data.shape, (4, 3))
        np.testing.assert_array_equal(data[:, 0], [1+2j, 3-4j, -8192+8191j, 2])
        r = doa.covariance(data)
        self.assertEqual(r[2, 2], 8192**2 + 8191**2)
        self.assertEqual(r[0, 1], -5+10j)

    def test_products(self):
        x = np.array([[2+3j, 1], [4, 5j], [3-4j, 8], [7+9j, -3j]])
        rows = []
        for t in x.T:
            row = []
            for i in range(4):
                for j in range(i, 4):
                    z = t[i] * t[j].conjugate()
                    row.append(z.real)
                    if i != j:
                        row.append(z.imag)
            rows.extend(row)
        result = doa.decode_products(np.array(rows, dtype=np.int32))
        np.testing.assert_array_equal(result, doa.covariance(x))

    def test_matrix(self):
        words = np.array([
            10, 0,  1, -3,  2,  0,  3,  1,
             1, 2, 11,  0,  4,  1,  0,  0,
             2, 0,  4, -1, 12,  0,  1, -1,
             3,-1,  0,  0,  1,  1, 13,  0,
        ], dtype=np.int32)
        r = doa.decode_matrix(words)
        self.assertEqual(r[0, 1], 1-2.5j)
        self.assertEqual(r[3, 2], 1+1j)
        np.testing.assert_array_equal(r, r.conj().T)
        for index in (1, 2, 3):
            bad = words.copy()
            bad[index] -= 1
            with self.assertRaises(ValueError):
                doa.decode_matrix(bad)

    def test_reference_applied_to_both_paths(self):
        phase = np.array([1, 1j, -1, -1j])
        a = np.array([1, -1j, -1, 1j])  # 30 degrees
        x = np.column_stack((100*a, 5*np.eye(4)))
        observed = phase[:, None] * x
        r = doa.covariance(observed)
        words = np.stack((r.real, r.imag), axis=-1).astype(np.int32).ravel()
        raw = np.stack((observed.real.T, observed.imag.T), axis=-1).astype(np.int16).ravel()
        w = doa.broadside_weights(np.outer(phase, phase.conj()))
        samples, matrix = doa.decode_capture(words, raw, w)
        np.testing.assert_allclose(samples, x)
        np.testing.assert_allclose(matrix, doa.covariance(x))
        with self.assertRaises(ValueError):
            doa.decode_capture(words, raw, np.zeros(4))

    def test_incomplete_or_unsigned(self):
        for decoder, n, dtype in [(doa.decode_raw, 8, np.int16),
                                  (doa.decode_products, 16, np.int32),
                                  (doa.decode_matrix, 32, np.int32)]:
            for length in (0, n-1, n+1):
                with self.assertRaises(ValueError):
                    decoder(np.zeros(length, dtype=dtype))
            with self.assertRaises(TypeError):
                decoder(np.zeros(n, dtype=np.uint32))
        with self.assertRaises(ValueError):
            doa.decode_matrix(np.zeros(64, dtype=np.int32))


class DirectionTests(unittest.TestCase):
    def test_peaks_and_reference_mvdr(self):
        angles = np.linspace(-90, 90, 18001)
        for theta in (-62.7, -13.79, 0, 30, 60):
            a = plane_wave(theta)
            r = 25 * np.outer(a, a.conj()) + np.eye(4)
            p, q = doa.spectra(r, angles)
            self.assertAlmostEqual(angles[p.argmax()], theta)
            self.assertAlmostEqual(angles[q.argmax()], theta)
            for i in (30, 6789, 17000):
                b = plane_wave(angles[i])
                self.assertAlmostEqual(p[i], 1 / np.vdot(b, np.linalg.solve(r, b)).real)

    def test_broadside_correction(self):
        gains = np.array([1.0, 1.2, 0.7, 0.9])
        channels = gains * np.exp(1j * np.deg2rad([18, -65, 135, 179]))
        reference = np.outer(channels, channels.conj()) + 0.02*np.eye(4)
        w = doa.broadside_weights(reference)
        np.testing.assert_allclose(w * channels, gains * channels[0])
        target = channels * plane_wave(-22)
        r = np.outer(target, target.conj()) + 0.02*np.eye(4)
        calibrated = w[:, None] * r * w.conj()
        grid = np.linspace(-90, 90, 1801)
        for p in doa.spectra(calibrated, grid):
            self.assertAlmostEqual(grid[p.argmax()], -22)
        with self.assertRaises(ValueError):
            doa.broadside_weights(np.eye(4))

    def test_two_sources(self):
        a, b = plane_wave(-28), plane_wave(14.5)
        r = np.outer(a, a.conj()) + 9 * np.outer(b, b.conj()) + np.eye(4)
        angles = np.linspace(-80, 80, 1601)
        _, p = doa.spectra(r, angles, sources=2)
        np.testing.assert_allclose(np.sort(angles[np.argsort(p)[-2:]]), [-28, 14.5])

    def test_loaded_beamformer(self):
        a, b = plane_wave(-28), plane_wave(14.5)
        r = np.outer(b, b.conj())
        with self.assertRaises(ValueError):
            doa.spectra(r, [0])
        w = doa.mvdr_weights(r, -28, loading=0.01)
        self.assertAlmostEqual(np.vdot(w, a), 1)
        self.assertLess(abs(np.vdot(w, b)), 0.01)
        p, q = doa.spectra(r, [0, 14.5, 30], loading=0.01)
        self.assertEqual((p.argmax(), q.argmax()), (1, 1))

    def test_bad_inputs(self):
        for r in (np.zeros((4, 4)), np.eye(3), np.triu(np.ones((4, 4))),
                  np.eye(4) * np.nan, np.diag([1, -1, 1, 1])):
            with self.assertRaises(ValueError):
                doa.spectra(r, [0])
        for x in (np.zeros((10, 4)), np.empty((4, 0)), np.ones((4, 2)) * np.nan):
            with self.assertRaises(ValueError):
                doa.covariance(x)
        for key, value in [('sources', 0), ('sources', 4), ('sources', 1.1),
                           ('loading', -1), ('loading', np.inf)]:
            with self.assertRaises(ValueError):
                doa.spectra(np.eye(4), [0], **{key: value})
        for angles in ([-91], [np.nan], [], [[5, 6]]):
            with self.assertRaises(ValueError):
                doa.steering(angles)


if __name__ == "__main__":
    unittest.main()
