# Hybrid DOA hardware

Use the [prebuilt overlay](../PS/python/wrapper/) for the original RFSoC 4×2 design. Its handoff identifies an XCZU48DR and Vivado 2022.2.2. ADC tiles 0 and 2 use multi-tile synchronization, 5 GS/s and 40× decimation. The four complex streams run at 125 MS/s.

## Capture format

The processor sees little-endian signed words. Within each record the lowest address holds the first word.

| Memory | Base | Record | Capacity written per trigger |
| --- | --- | --- | --- |
| `URAM_capture` | `0xA0400000` | 8 × int16 | 65,536 raw snapshots |
| `URAM_prod` | `0xA0600000` | 16 × int32 | 16,384 product rows |
| `fifo_mat` | `0xA00C0000` | 32 × int32 | 2 matrices |

- [Raw samples](../PS/python/hybrid_doa.py) are ordered `I0 Q0 I1 Q1 I2 Q2 I3 Q3`. With channels as rows and `X = I + jQ`, the reference uses `R = X Xᴴ / N` and `aₘ(θ) = exp(−jπm sin θ)` for half-wavelength spacing.
- [iq_prod](src/iq_prod.vhd) computes ten upper-triangular products. Their order is `00 01 02 03 11 12 13 22 23 33`. Each diagonal has one real word. Other entries have a real word followed by an imaginary word.
- [win_avg](src/win_avg.vhd) averages those products, fills the conjugate triangle and emits the full matrix in row-major order. Every element includes both words. Signed truncation can leave a one-count difference between conjugates. The decoder checks this before symmetrizing.

The window GPIO at `0x80030000` takes an exponent `k` from 0 through 24. Each result covers `2**k` samples. The original counter uses a separate publish/reset cycle, giving `2**k + 1` clocks between results. The datapath assumes a continuous input and a ready downstream interface.

`capture_hybrid(16)` reads the second 128-byte slot, words `[32:64]`. The mapped region is 4 KiB, but the capture writer uses just 256 bytes. The wrapper allows time for the window change and both writes. There is no capture-complete flag. The original writer can leave write enable active between valid updates, so check captures against a known signal. A valid-looking matrix alone cannot prove freshness.

Pass `include_raw=True` to copy the raw buffer from the same trigger. The accumulator runs continuously and is independent of that trigger. Raw I/Q and matrix windows can therefore start at different times. Product RAM holds only a quarter as many snapshots as raw RAM.

## Simulate

Run from the repository root with GHDL, Icarus Verilog and GNU Make.

```sh
make -C PL test
make -C PL test WINDOWS=16
```

The [datapath test](../tests/datapath_tb.vhd) checks signed products, conjugation, packing, window arithmetic and output cadence. The [capture test](../tests/capture_tb.sv) checks byte addresses, gaps in valid data and stopping at capacity.

## Build from source

Use Vivado 2022.2 with the `realdigital.org:rfsoc4x2:part0:1.0` board files, GNU Make and `tclsh`.

```sh
make -C PL
```

[build.tcl](build.tcl) registers the RTL before loading the [hybrid block design](doa_mts.tcl). `make -C PL block_design` stops after project creation. The full build checks the routed timing report and writes `doa_mts.bit`, `doa_mts.hwh` and `doa_mts.xsa` under `PL/build/overlay/`. Keep matching bitstream and handoff files together. `make -C PL clean` removes the generated project, overlay and simulation files.

The original `cmpy_0` IP configuration is absent. [cmpy_0.vhd](src/cmpy_0.vhd) is a four-stage arithmetic replacement for signed 14-bit samples in 16-bit lanes. The [capture writer](src/ADCRAMcapture.v) now advances only on completed writes, and the averager explicitly drives the unused bits to zero. These source changes have been tested in simulation. A fresh Vivado implementation, timing and board measurements remain unverified.

The `doa_mts_.tcl` and `doa_mts_prj.tcl` exports and `src/IQ_product` System Generator project are earlier experiments. They are separate from the hybrid build.
