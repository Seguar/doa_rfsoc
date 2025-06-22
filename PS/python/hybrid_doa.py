"""Four-channel DOA reference. Only NumPy is needed on the host."""

import numpy as np


def _words(data, bits, width):
    data = np.asarray(data)
    if data.dtype.kind != "i" or data.dtype.itemsize * 8 != bits:
        raise TypeError(f"expected signed int{bits} words")
    if data.ndim != 1 or not data.size or data.size % width:
        raise ValueError(f"expected a flat buffer of complete {width}-word records")
    return data.reshape(-1, width)


def decode_raw(words):
    """Decode successive I0,Q0,...,I3,Q3 int16 rows to four channels by time."""
    rows = _words(words, 16, 8)
    return (rows[:, ::2] + 1j * rows[:, 1::2]).T


def covariance(samples):
    """Return the uncentered spatial covariance of four I+jQ receiver streams."""
    x = np.asarray(samples, dtype=np.complex128)
    if x.ndim != 2 or x.shape[0] != 4 or not x.shape[1] or not np.isfinite(x).all():
        raise ValueError("expected finite samples with shape (4, N), N > 0")
    return (x @ x.conj().T) / x.shape[1]


def decode_products(words):
    """Average iq_prod rows. The four real powers have no imaginary word."""
    mean = _words(words, 32, 16).mean(axis=0)
    upper = np.insert(mean, [1, 8, 13, 16], 0.0)
    r = np.empty((4, 4), dtype=np.complex128)
    i, j = np.triu_indices(4)
    r[i, j] = upper[::2] + 1j * upper[1::2]
    r[j, i] = r[i, j].conj()
    return r


def decode_matrix(words):
    """Decode one win_avg row, 16 complex elements in row-major order."""
    rows = _words(words, 32, 32)
    if len(rows) != 1:
        raise ValueError("select exactly one 128-byte matrix")
    r = (rows[0, ::2] + 1j * rows[0, 1::2]).reshape(4, 4)
    # Truncating signed fixed-point conjugates can leave a one-count difference.
    if (r.real != r.real.T).any() or np.any(np.abs(r.imag + r.imag.T) > 1):
        raise ValueError("inconsistent matrix words, check capture timing and layout")
    return (r + r.conj().T) / 2


def steering(angles):
    """Half-wavelength ULA. Return one steering column per angle in degrees."""
    theta = np.atleast_1d(np.asarray(angles, dtype=float))
    if (theta.ndim != 1 or not theta.size or not np.isfinite(theta).all()
            or np.any(np.abs(theta) > 90)):
        raise ValueError("expected scan angles in [-90, 90] degrees")
    return np.exp(-1j * np.pi * np.arange(4)[:, None] * np.sin(np.deg2rad(theta)))


def _loaded(r, loading):
    r = np.asarray(r, dtype=np.complex128)
    if r.shape != (4, 4) or not np.isfinite(r).all() or not np.allclose(r, r.conj().T):
        raise ValueError("expected a finite Hermitian 4 x 4 covariance")
    power = r.diagonal().real.mean()
    if power <= 0 or np.any(r.diagonal().real < 0):
        raise ValueError("invalid receiver power, check signal and trigger")
    if not np.isfinite(loading) or loading < 0:
        raise ValueError("loading must be a nonnegative fraction of mean power")
    return r + loading * power * np.eye(4)


def broadside_weights(reference):
    """Estimate phase-only corrections from one strong source at zero degrees.

    R[0, m] has the phase of channel zero relative to channel m. Keep
    the same receiver settings for the reference and subsequent captures.
    """
    row = _loaded(reference, 0.0)[0]
    if np.any(np.abs(row) == 0):
        raise ValueError("each receiver must correlate with channel zero")
    return row / np.abs(row)


def decode_capture(matrix_words, raw_words, phase):
    """Apply the same unit phasors to raw samples and a packed covariance."""
    phase = np.asarray(phase, dtype=np.complex128)
    if phase.shape != (4,) or not np.allclose(np.abs(phase), 1):
        raise ValueError("expected four unit-magnitude phase corrections")
    samples = phase[:, None] * decode_raw(raw_words)
    r = phase[:, None] * decode_matrix(matrix_words) * phase.conj()
    return samples, (r + r.conj().T) / 2


def spectra(r, angles, sources=1, loading=0.0):
    """Return linear MVDR and MUSIC spectra, with one value per scan angle.

    Set sources to the signal subspace dimension. Loading is relative to
    trace(R)/4. A scalar diagonal load preserves the noise eigenvectors.
    """
    if not isinstance(sources, (int, np.integer)) or not 1 <= sources < 4:
        raise ValueError("sources must be 1, 2 or 3")
    values, vectors = np.linalg.eigh(_loaded(r, loading))
    if values[0] <= 4 * np.finfo(float).eps * values[-1]:
        raise ValueError("MVDR needs a positive definite matrix. Check data or use loading.")
    # eigh orders eigenvalues from smallest to largest. Reuse the projection
    # for a^H R^-1 a and for the squared length in the noise subspace.
    projection = np.abs(vectors.conj().T @ steering(angles)) ** 2
    mvdr = 1 / np.sum(projection / values[:, None], axis=0)
    noise = projection[:4 - sources].sum(axis=0)
    music = 1 / np.maximum(noise, np.finfo(float).eps)
    return mvdr, music


def mvdr_weights(r, look, loading):
    """Compute distortionless weights for one look angle and a relative load."""
    a = steering(look)
    if a.shape[1] != 1:
        raise ValueError("expected one look direction")
    a = a[:, 0]
    z = np.linalg.solve(_loaded(r, loading), a)
    return z / np.vdot(a, z)


def example_data():
    """Simulate a 30-degree source at 10 dB SNR, quantized to ADC counts."""
    rng = np.random.default_rng(2025)
    n = 2**16
    tone = 1000 * np.exp(2j * np.pi * np.arange(n) / 125)
    noise = rng.standard_normal((4, n)) + 1j * rng.standard_normal((4, n))
    x = steering(30) * tone + 1000 / np.sqrt(20) * noise
    samples = np.rint(x.real) + 1j * np.rint(x.imag)
    raw = covariance(samples)

    # Illustrate final signed truncation and packing for the same samples.
    # This omits pipeline timing and the original multiplier IP.
    words = np.stack((raw.real, raw.imag), axis=-1).ravel()
    averaged = decode_matrix(np.floor(words).astype(np.int32))
    return samples, averaged


def example():
    samples, averaged = example_data()
    angles = np.linspace(-90, 90, 18001)
    for label, r in (("Raw I/Q", covariance(samples)), ("Packed matrix", averaged)):
        mvdr, music = spectra(r, angles)
        print(f"{label:14} MVDR {angles[mvdr.argmax()]:.2f}°"
              f"   MUSIC {angles[music.argmax()]:.2f}°")


if __name__ == "__main__":
    example()
