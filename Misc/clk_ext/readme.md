# RFSoC 4×2 clocks

The [wrapper](../../PS/python/wrapper/doa_mts.py) calls `xrfclk.set_ref_clks(lmk_freq=500.0, lmx_freq=500.0)`. These are the original LMK04828 and LMX2594 register tables from this project. The LMK table differs from the [RFSoC-MTS example](https://github.com/Xilinx/RFSoC-MTS/tree/f8e93e7f89d0e80f0e4edf5a2ea4b45f0fcd6d3d/boards/RFSoC4x2/xrfclk).

The [PYNQ 3.0.1 reader](https://github.com/Xilinx/PYNQ/blob/v3.0.1/sdbuild/packages/xrfclk/package/xrfclk/xrfclk.py#L226-L250) reads `CHIP_frequency.txt` files next to `xrfclk.py`. On the board, locate that directory with

```python
from pathlib import Path
import xrfclk.xrfclk as driver

print(Path(driver.__file__).parent)
```

Check the board and reference clock configuration first. If these profiles are needed, back up any existing profiles outside that directory, install the two tables with the filenames shown here, and restart the notebook kernel. An extra underscore in a profile name prevents the reader from splitting the chip and frequency correctly.
