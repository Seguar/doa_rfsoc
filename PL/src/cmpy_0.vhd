-- Synthesizable replacement for the unarchived cmpy_0 IP instance.
-- Four registered stages, signed 14-bit samples in 16-bit lanes (Q above I).
-- Keep the lane padding for the conjugate of Q = -8192. The interface is
-- non-blocking. This implements the arithmetic, not a vendor netlist.
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity cmpy_0 is
  port (
    aclk               : in  std_logic;
    s_axis_a_tvalid    : in  std_logic;
    s_axis_a_tdata     : in  std_logic_vector(31 downto 0);
    s_axis_b_tvalid    : in  std_logic;
    s_axis_b_tdata     : in  std_logic_vector(31 downto 0);
    m_axis_dout_tvalid : out std_logic;
    m_axis_dout_tdata  : out std_logic_vector(63 downto 0)
  );
end entity;

architecture rtl of cmpy_0 is
  signal ar, ai, br, bi : signed(15 downto 0) := (others => '0');
  signal rr, ii, ri, ir : signed(31 downto 0) := (others => '0');
  signal re, im : signed(31 downto 0) := (others => '0');
  signal valid : std_logic_vector(3 downto 0) := (others => '0');
begin
  process (aclk)
  begin
    if rising_edge(aclk) then
      ar <= signed(s_axis_a_tdata(15 downto 0));
      ai <= signed(s_axis_a_tdata(31 downto 16));
      br <= signed(s_axis_b_tdata(15 downto 0));
      bi <= signed(s_axis_b_tdata(31 downto 16));

      rr <= ar * br;
      ii <= ai * bi;
      ri <= ar * bi;
      ir <= ai * br;

      re <= rr - ii;
      im <= ri + ir;

      m_axis_dout_tdata <= std_logic_vector(im) & std_logic_vector(re);
      valid <= valid(2 downto 0) & (s_axis_a_tvalid and s_axis_b_tvalid);
    end if;
  end process;
  m_axis_dout_tvalid <= valid(3);
end architecture;
