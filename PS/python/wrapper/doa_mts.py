import pynq
from pynq import Overlay, MMIO
import xrfclk
import xrfdc
import numpy as np
import time
import os
import subprocess

MODULE_PATH = os.path.dirname(os.path.realpath(__file__))
CLOCKWIZARD_LOCK_ADDRESS = 0x0004
CLOCKWIZARD_RESET_ADDRESS = 0x0000
CLOCKWIZARD_RESET_TOKEN = 0x000A
MTS_START_TILE = 0x01
MAX_DAC_TILES = 4
MAX_ADC_TILES = 4
DAC_REF_TILE = 2
ADC_REF_TILE = 2

RFSOC4X2_LMK_FREQ = 500.0
RFSOC4X2_LMX_FREQ = 500.0
RFSOC4X2_DAC_TILES = 0b0101
RFSOC4X2_ADC_TILES = 0b0101
SAMPLE_RATE = 125e6
# Phase offsets from the original setup. Recalibrate for your array.
DEFAULT_PHASES = (-24, -64.5, 132.88, 179.67)


class doaMtsOverlay(Overlay):
    """
    The MTS overlay demonstrates the RFSoC multi-tile synchronization capability that enables
    multiple RF DAC and ADC tiles to achieve latency alignment. This capability is key to enabling
    Massive MIMO, phased array RADAR applications and beamforming.
    """
    def __init__(self, bitfile_name=None, *, mixer_phases=DEFAULT_PHASES, **kwargs):
        """Program the board, initialize clocks and synchronize four receivers."""
        bitfile_name = resolve_binary_path(bitfile_name)
        if np.shape(mixer_phases) != (4,) or not np.isfinite(mixer_phases).all():
            raise ValueError("supply four mixer phases in degrees")

        # Only use on an idle board. Active kernels can hold the driver open.
        if b'zocl' in subprocess.check_output(['lsmod']):
            subprocess.run(['rmmod', 'zocl'], check=True)
        subprocess.run(['modprobe', 'zocl'], check=True)

        self.ACTIVE_DAC_TILES = RFSOC4X2_DAC_TILES
        self.ACTIVE_ADC_TILES = RFSOC4X2_ADC_TILES

        self.init_rf_clks()
        time.sleep(0.5)
        super().__init__(bitfile_name, **kwargs)
        
        self.xrfdc = self.usp_rf_data_converter_1       
        self.xrfdc.mts_dac_config.RefTile = DAC_REF_TILE  # DAC tile distributing reference clock
        self.xrfdc.mts_adc_config.RefTile = ADC_REF_TILE  # ADC                
        
        self.adc_tiles = {}
        self.adc = {}
        bitvector = self.ACTIVE_ADC_TILES
        
        for n in range(MAX_ADC_TILES):
            if (bitvector & 0x1):
                self.adc_tiles[n] = self.xrfdc.adc_tiles[n]
                self.adc[n] = self.adc_tiles[n].blocks[0]
                self.adc[n+1] = self.adc_tiles[n].blocks[1]
            bitvector = bitvector >> 1

        self.dac_tiles = {}
        self.dac = {}
        bitvector = self.ACTIVE_DAC_TILES

        for n in range(MAX_DAC_TILES):
            if (bitvector & 0x1):
                self.dac_tiles[n] = self.xrfdc.dac_tiles[n]
                self.dac[n] = self.dac_tiles[n].blocks[0]
            bitvector = bitvector >> 1

        # self.configure_adcs()
        # self.configure_dacs()

        # map PL GPIO registers
        self.dac_enable =  self.control.gpio_control.axi_gpio_dac.channel1[0]       
        self.trig_cap = self.control.gpio_control.axi_gpio_bram_adc.channel1[0]
        
        # DAC Player Memory - DACs will play this waveform
        self.dac0_player = self.memdict_to_view("dac_0/axi_bram_ctrl_0")
        self.dac1_player = self.memdict_to_view("dac_1/axi_bram_ctrl_0")
        
        # ADC Capture Memories
        self.adc_capture = self.memdict_to_view("URAM_capture/axi_bram_ctrl_0")
        # Earlier overlays support raw capture only.
        self.adc_prod = self.adc_fifo = None
        if "URAM_prod/axi_bram_ctrl_0" in self.mem_dict:
            self.adc_prod = self.memdict_to_view("URAM_prod/axi_bram_ctrl_0", "int32")
        if "fifo_mat/axi_bram_ctrl_0" in self.mem_dict:
            self.adc_fifo = self.memdict_to_view("fifo_mat/axi_bram_ctrl_0", "int32")
        self._window = None

        # Reset GPIOs and bring to known state
        self.dac_enable.off()
        self.trig_cap.off() 

        for _ in range(2):
            self.mts_sync(-1, *mixer_phases)

    def init_rf_clks(self, lmk_freq=RFSOC4X2_LMK_FREQ, lmx_freq=RFSOC4X2_LMX_FREQ):
        """Initialise the LMK and LMX clocks for the radio hierarchy.

        The radio clocks are required to talk to the RF-DCs and only need
        to be initialised once per session.

        """        
        xrfclk.set_ref_clks(lmk_freq=lmk_freq, lmx_freq=lmx_freq)

    def memdict_to_view(self, ip, dtype='int16'):
        """ Configures access to internal memory via MMIO"""
        baseAddress = self.mem_dict[ip]["phys_addr"]
        mem_range = self.mem_dict[ip]["addr_range"]
        ipmmio = MMIO(baseAddress, mem_range)
        return ipmmio.array[0:ipmmio.length].view(dtype)

    def verify_clock_tree(self):
        """ Verify the PL and PL_SYSREF clocks are active by verifying an MMCM is in the LOCKED state"""
        Xstatus = self.clocktreeMTS.MTSclkwiz.read(CLOCKWIZARD_LOCK_ADDRESS) # reads the LOCK register
        # the ClockWizard AXILite registers are NOT fully mapped: refer to PG065
        if (Xstatus != 1):
            raise Exception("The MTS ClockTree has failed to LOCK. Please verify board clocking configuration")

    def trigger_capture(self):
        """ Internal loopback of DAC waveform to internal capture mirror"""        
        self.trig_cap.off()
        self.trig_cap.on() # actually triggers adc[A..C] to capture too
        self.trig_cap.off()

    def internal_capture(self, buffer):
        """ Captures ADC samples from 4 channels and stores to internal memories """
        if not np.issubdtype(buffer.dtype, np.int16):
            raise Exception("buffer not defined or np.int16!")
        self.trigger_capture()
        buffer[0] = np.copy(self.adc_capture[0:len(buffer[0])])

    def prod_capture(self, buffer):
        """Read the product memory after an existing trigger."""
        if self.adc_prod is None:
            raise RuntimeError("this overlay has no product memory")
        buffer[0] = self.adc_prod[:len(buffer[0])]

    def fifo_capture(self, buffer):
        """Read the matrix memory after an existing trigger."""
        if self.adc_fifo is None:
            raise RuntimeError("this overlay has no matrix memory")
        buffer[0] = self.adc_fifo[:len(buffer[0])]

    def capture_hybrid(self, window_log2=16, *, include_raw=False):
        """Return 32 int32 matrix words and optionally the int16 raw buffer.

        One trigger arms both memories. The average runs continuously, so
        the raw capture and the matrix can span different samples.
        """
        if self.adc_fifo is None:
            raise RuntimeError("use the hybrid bitstream in PS/python/wrapper")
        if not isinstance(window_log2, (int, np.integer)) or not 0 <= window_log2 <= 24:
            raise ValueError("window_log2 must be an integer from 0 to 24")

        k = int(window_log2)
        period = (2**k + 1) / SAMPLE_RATE
        if self._window != k:
            self.control.gpio_control.axi_gpio_win_len.channel1[0:5].write(k)
            # win_avg latches k at a window boundary. At startup the
            # preceding window can be as long as 2**24 samples.
            previous = 24 if self._window is None else self._window
            time.sleep((2**previous + 1) / SAMPLE_RATE + period + 0.001)
            self._window = k

        self.trigger_capture()
        # No completion register. Allow both slots and the raw RAM to fill.
        time.sleep(max(3 * period, 65536 / SAMPLE_RATE) + 0.001)
        matrix = np.copy(self.adc_fifo[32:64])
        raw = np.copy(self.adc_capture) if include_raw else None
        return matrix, raw

    def mts_sync(self, adcTarget=-1, mixer_phase1=0.0, mixer_phase2=0.0, mixer_phase3=0.0, mixer_phase4=0.0):
        """
        MTS
        """

        # self.clocktreeMTS.MTSclkwiz.mmio.write_reg(CLOCKWIZARD_RESET_ADDRESS, CLOCKWIZARD_RESET_TOKEN)
        # time.sleep(0.1)
        self.xrfdc.mts_adc_config.Tiles = self.ACTIVE_ADC_TILES
        self.xrfdc.mts_adc_config.SysRef_Enable = 1
        self.xrfdc.mts_adc_config.Target_Latency = adcTarget
        self.xrfdc.mts_adc()
        self.verify_clock_tree()
        # self.xrfdc.mts_adc_config.SysRef_Enable = 0
        time.sleep(0.1)
        # self.xrfdc.mts_adc_config.Tiles = self.ACTIVE_ADC_TILES
        # self.xrfdc.mts_adc_config.SysRef_Enable = 1
        # self.xrfdc.mts_adc_config.Target_Latency = adcTarget
        # self.xrfdc.mts_adc()

        self.configure_adc_tiles(0)
        self.configure_adc_tiles(2)
        self.configure_adcs(mixer_phase1=mixer_phase1, mixer_phase2=mixer_phase2, mixer_phase3=mixer_phase3, mixer_phase4=mixer_phase4)
        # time.sleep(1)
        # self.xrfdc.mts_adc_config.SysRef_Enable = 0
    def configure_adc_tiles(self, tile_num, pll_freq=500.00, sample_freq=5000.00):
            """
            Single ADC tune
            """
            # self.adc_tiles[tile_num].Reset()
            # self.adc_tiles[tile_num].StartUp()
            # time.sleep(0.5)
            # self.adc_tiles[tile_num].DynamicPLLConfig(1, pll_freq, sample_freq)
            self.adc_tiles[tile_num].SetupFIFOBoth(0)
            self.adc_tiles[tile_num].SetupFIFOBoth(1)
            # self.adc_tiles[tile_num].SetupFIFO(True)


    def configure_adc(self, dev_num, nyquist_zone=2, centre_freq=0, event_src=xrfdc.EVNT_SRC_SYSREF, mixer_phase=0.0):
            """
            Single ADC tune
            """         
            self.adc[dev_num].NyquistZone = nyquist_zone
            self.adc[dev_num].MixerSettings = {
                'CoarseMixFreq'  : xrfdc.COARSE_MIX_BYPASS,
                'EventSource'    : event_src,
                'FineMixerScale' : xrfdc.MIXER_SCALE_AUTO,
                'Freq'           : centre_freq,
                'MixerMode'      : xrfdc.MIXER_MODE_R2C,
                'MixerType'      : xrfdc.MIXER_TYPE_FINE,
                'PhaseOffset'    : mixer_phase
            }
            self.adc[dev_num].ResetNCOPhase()
            self.adc[dev_num].CoarseDelaySettings = {
                'CoarseDelay'    : 0, 
                'EventSource'    : event_src
                }
            self.adc[dev_num].QMCSettings = {
                'EnablePhase'    : 0,
                'EnableGain'     : 1,
                'GainCorrectionFactor': 1.9,
                'PhaseCorrectionFactor': 0.0,
                'OffsetCorrectionFactor': 0,
                'EventSource': event_src}
            if not(event_src==xrfdc.EVNT_SRC_SYSREF):
                self.adc[dev_num].UpdateEvent(xrfdc.EVENT_MIXER)
                self.adc[dev_num].UpdateEvent(xrfdc.EVENT_CRSE_DLY)
                self.adc[dev_num].UpdateEvent(xrfdc.EVENT_QMC)
            
    def configure_adcs(self, nyquist_zone=2, centre_freq=5700, event_src=xrfdc.EVNT_SRC_SYSREF, mixer_phase1=0.0, mixer_phase2=0.0, mixer_phase3=0.0, mixer_phase4=0.0):
            """
            All ADCs tune
            """
            self.configure_adc(0, nyquist_zone, centre_freq, event_src, mixer_phase1)
            self.configure_adc(1, nyquist_zone, centre_freq, event_src, mixer_phase2)
            self.configure_adc(2, nyquist_zone, centre_freq, event_src, mixer_phase3)
            self.configure_adc(3, nyquist_zone, centre_freq, event_src, mixer_phase4)

    def configure_dac(self, tile_num, dev_num, pll_freq=500.00, sample_freq=5000.00, nyquist_zone=2, centre_freq=0):
        """
        Single DAC tune
        """
        
        self.dac_tiles[tile_num].DynamicPLLConfig(1, pll_freq, sample_freq)
        self.dac[dev_num].NyquistZone = nyquist_zone
        self.dac[dev_num].MixerSettings = {
            'CoarseMixFreq'  : xrfdc.COARSE_MIX_BYPASS,
            'EventSource'    : xrfdc.EVNT_SRC_SYSREF,
            'FineMixerScale' : xrfdc.MIXER_SCALE_AUTO,
            'Freq'           : centre_freq,
            'MixerMode'      : xrfdc.MIXER_MODE_R2R,
            'MixerType'      : xrfdc.MIXER_TYPE_COARSE,
            'PhaseOffset'    : 0.0
        }
        self.dac[dev_num].UpdateEvent(xrfdc.EVNT_SRC_TILE)
        self.dac_tiles[tile_num].SetupFIFO(True)            

    def configure_dacs(self, pll_freq=500.00, sample_freq=5000.00, nyquist_zone=2, centre_freq=0):
        """
        All DAC tune
        """
        
        self.configure_dac(0,0)
        self.configure_dac(2,0)

        
    def get_custom_data(self, data_size):
        """
        Data from 4 (I + Q) channels, int16
        """
        AlignedCaptureSamples = np.zeros((1,data_size),dtype=np.int16)
        self.internal_capture(AlignedCaptureSamples)
        custom_data = AlignedCaptureSamples[0]
        return custom_data
        

def resolve_binary_path(bitfile_name=None):
    """Prefer the bundled pair by default. Honor explicit legacy paths."""
    if bitfile_name is None:
        bitfile_name = os.path.join(MODULE_PATH, "doa_mts.bit")
    path = os.fspath(bitfile_name)
    if not os.path.isfile(path):
        path = os.path.join(MODULE_PATH, path)
    for required in (path, os.path.splitext(path)[0] + ".hwh"):
        if not os.path.isfile(required):
            raise FileNotFoundError(required)
    return os.path.abspath(path)
