**Repo for the paper**

**<https://ieeexplore.ieee.org/document/11107027>**

Four-channel direction-of-arrival estimation with MVDR and MUSIC on the RFSoC 4×2. The FPGA computes a 4 × 4 spatial covariance matrix. The processor scans for arrival angles using either that matrix or raw I/Q samples.

## Run without a board

From the repository root with Python 3 and NumPy installed, run

```sh
python3 PS/python/hybrid_doa.py
python3 -m unittest discover -s tests
```

The [example](PS/python/hybrid_doa.py) simulates a 30° source at 10 dB SNR. It uses 65,536 samples per channel and a 0.01° grid. Both estimators should peak near 30° for the raw samples and the packed matrix.

`spectra` accepts a source count for MUSIC. `mvdr_weights` computes diagonally loaded beamforming weights for a chosen look direction.

The [notebook](PS/python/notebook/hybrid_doa.ipynb) runs the same example by default. It also supports a spectrum plot with Matplotlib and board capture export with SciPy.

## Run on RFSoC 4×2

1. Use an idle board with PYNQ 3.0.1, the [RFSoC-MTS extensions](https://github.com/Xilinx/RFSoC-MTS/tree/f8e93e7f89d0e80f0e4edf5a2ea4b45f0fcd6d3d) and the [500 MHz clock profiles](Misc/clk_ext/).
2. Copy [PS/python](PS/python/) as a directory. Keep the `doa_mts.bit` and `doa_mts.hwh` pair in [wrapper](PS/python/wrapper/) beside `doa_mts.py`. The pairs in `PL/out` and `PS/python/boot` support raw capture only.
3. Open `notebook/hybrid_doa.ipynb`. Set `USE_BOARD = True` and calibrate the array with a 0° reference. The notebook includes an optional phase correction in software. Initialization reloads the driver, programs the FPGA and sets the RF clocks.

For MATLAB, add [Misc/matlab](Misc/matlab/) to the path and run `DAQ_raw_avg` in the directory containing `raw.mat` and `avg.mat`. `IMS_dsp(raw_d, avg)` returns one row per capture with MVDR and MUSIC angles in degrees.

## Hardware and scope

The [hardware notes](PL/README.md) cover memory layout, simulation and the Vivado 2022.2 build. The supplied bitstreams are the original builds. The source rebuild uses a replacement multiplier and corrected capture logic.

The Python and MATLAB examples are reconstructed references. The paper’s measurement files, RF setup and timing benchmarks are outside this repository. The [legacy notebooks](PS/python/notebook/legacy/) preserve earlier board experiments.
