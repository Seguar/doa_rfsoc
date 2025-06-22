"""Check the shipped handoff and exercise trigger/readout with fake MMIO."""

import importlib.util
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
WRAPPER = ROOT / "PS/python/wrapper"


def load_wrapper():
    spec = importlib.util.spec_from_file_location("doa_mts", WRAPPER / "doa_mts.py")
    module = importlib.util.module_from_spec(spec)
    modules = {name: MagicMock() for name in ("pynq", "xrfdc", "xrfclk")}
    modules["pynq"].Overlay = object
    with patch.dict(sys.modules, modules):
        spec.loader.exec_module(module)
    return module


class OverlayTests(unittest.TestCase):
    def test_hybrid_handoff(self):
        doc = ET.parse(WRAPPER / "doa_mts.hwh")
        self.assertEqual(doc.find("SYSTEMINFO").get("DEVICE"), "xczu48dr")
        params = {m.get("FULLNAME"): {p.get("NAME"): p.get("VALUE")
                  for p in m.findall("PARAMETERS/PARAMETER")} for m in doc.iter("MODULE")}
        addresses = {x.get("INSTANCE"): int(x.get("BASEVALUE"), 16) for x in doc.iter("MEMRANGE")}
        for name, base, width, count in [
            ("URAM_capture", 0xA0400000, 128, 65536),
            ("URAM_prod", 0xA0600000, 512, 16384),
            ("fifo_mat", 0xA00C0000, 1024, 2),
        ]:
            self.assertEqual(addresses[name + "_axi_bram_ctrl_0"], base)
            writer = params[f"/{name}/ADCRAMcapture_0"]
            self.assertEqual(int(writer["DWIDTH"]), width)
            self.assertEqual(int(writer["MEM_SIZE_BYTES"]), count * width // 8)
        gpio = params["/control/gpio_control/axi_gpio_win_len"]
        self.assertEqual(gpio["C_GPIO_WIDTH"], "5")
        adc = params["/usp_rf_data_converter_1"]
        for tile in (0, 2):
            self.assertEqual(adc[f"ADC{tile}_Multi_Tile_Sync"], "true")
            self.assertEqual(float(adc[f"ADC{tile}_Sampling_Rate"]), 5)
            for block in (0, 1):
                self.assertEqual(adc[f"ADC_Decimation_Mode{tile}{block}"], "40")

    def test_pair_selection(self):
        wrapper = load_wrapper()
        self.assertEqual(Path(wrapper.resolve_binary_path()), WRAPPER / "doa_mts.bit")
        raw = ROOT / "PL/out/doa_mts.bit"
        self.assertEqual(Path(wrapper.resolve_binary_path(raw)), raw)
        with self.assertRaises(FileNotFoundError):
            wrapper.resolve_binary_path("absent.bit")
        doc = ET.parse(raw.with_suffix(".hwh"))
        self.assertIsNone(doc.find(".//MODULE[@FULLNAME='/fifo_mat/win_avg_0']"))

    def test_trigger_then_read_one_matrix(self):
        wrapper = load_wrapper()
        hw = object.__new__(wrapper.doaMtsOverlay)
        hw._window = None
        hw.adc_fifo = np.zeros(1024, dtype=np.int32)
        hw.adc_capture = np.arange(64, dtype=np.int16)
        hw.control = MagicMock()
        gpio = hw.control.gpio_control.axi_gpio_win_len.channel1
        hw.trigger_capture = MagicMock(side_effect=lambda: hw.adc_fifo.__setitem__(
            slice(32, 64), np.arange(32)))
        with patch.object(wrapper, "time") as clock:
            matrix, raw = hw.capture_hybrid(16, include_raw=True)
            hw.trigger_capture.assert_called_once()
            gpio.__getitem__.return_value.write.assert_called_once_with(16)
            self.assertGreater(clock.sleep.call_args.args[0], 2*65536/125e6)
            self.assertIsNone(hw.capture_hybrid(16)[1])
            self.assertEqual(gpio.__getitem__.return_value.write.call_count, 1)
            for k in (-1, 25, 1.5):
                with self.assertRaises(ValueError):
                    hw.capture_hybrid(k)
            hw.adc_fifo = None
            with self.assertRaises(RuntimeError):
                hw.capture_hybrid()
        hw.adc_capture[:] = 0
        np.testing.assert_array_equal(raw, np.arange(64))
        np.testing.assert_array_equal(matrix, np.arange(32))


if __name__ == "__main__":
    unittest.main()
