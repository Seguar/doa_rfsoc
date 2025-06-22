library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity datapath_tb is
  generic (k : natural range 0 to 16 := 2);
end entity;

architecture test of datapath_tb is
  constant n : positive := 2**k;
  signal clk : std_logic := '0';
  type samples is array (0 to 7) of std_logic_vector(15 downto 0);
  signal x : samples := (others => (others => '0'));
  signal product : std_logic_vector(511 downto 0);
  signal matrix : std_logic_vector(1023 downto 0);
  signal keep : std_logic_vector(127 downto 0);
  signal valid, last, ready, prod_valid : std_logic;

  -- Changing inputs expose permutations and missing/extra pipeline cycles.
  function sample(t, lane : integer) return integer is
  begin
    if t = 4 then
      if lane mod 2 = 0 then return 8191; else return -8192; end if;
    end if;
    return ((lane+1)*t + 7*lane) mod 43 - 21;
  end function;

  function term(t, i, j : integer; imag : boolean) return integer is
    variable a : integer := sample(t, 2*i);
    variable b : integer := sample(t, 2*i+1);
    variable c : integer := sample(t, 2*j);
    variable d : integer := sample(t, 2*j+1);
  begin
    if imag then return b*c - a*d; end if;
    return a*c + b*d;
  end function;

  function floor_div(value : integer) return integer is
  begin
    return (value - value mod n) / n;
  end function;

  procedure check_word(data : std_logic_vector; idx, expected, cycle : integer) is
    variable actual : signed(31 downto 0);
  begin
    actual := signed(data(32*idx+31 downto 32*idx));
    assert actual = to_signed(expected, 32)
      report "cycle" & integer'image(cycle) & ", word" & integer'image(idx) &
             ", got" & integer'image(to_integer(actual)) &
             ", expected" & integer'image(expected) severity failure;
  end procedure;
begin
  clk <= not clk after 4 ns;
  products : entity work.iq_prod port map (
    clk, x(0), '1', open, x(1), '1', open, x(2), '1', open, x(3), '1', open,
    x(4), '1', open, x(5), '1', open, x(6), '1', open, x(7), '1', open,
    product, prod_valid, ready
  );
  average : entity work.win_avg port map (
    clk, to_unsigned(k, 5), product, prod_valid, ready, matrix, keep, valid, last, '1'
  );

  process
    variable idx, total_re, total_im, checked : integer := 0;
  begin
    for cycle in 1 to 12 + 3*(n+1) loop
      for i in x'range loop
        x(i) <= std_logic_vector(to_signed(sample(cycle, i), 16));
      end loop;
      wait until rising_edge(clk);
      wait for 1 ns;

      if cycle >= 7 then
        idx := 0;
        for i in 0 to 3 loop
          for j in i to 3 loop
            check_word(product, idx, term(cycle-6, i, j, false), cycle);
            idx := idx+1;
            if i /= j then
              check_word(product, idx, term(cycle-6, i, j, true), cycle);
              idx := idx+1;
            end if;
          end loop;
        end loop;
      end if;

      -- The original averager publishes and clears on a separate clock.
      assert (valid = '1') = ((cycle-1) mod (n+1) = 0) severity failure;
      assert last = valid and ready = '1' and prod_valid = '1' severity failure;
      if valid = '1' and cycle > n+9 then
        assert keep = (keep'range => '1') severity failure;
        for i in 0 to 3 loop
          for j in 0 to 3 loop
            total_re := 0;
            total_im := 0;
            for t in cycle-n-9 to cycle-10 loop
              total_re := total_re + term(t, i, j, false);
              total_im := total_im + term(t, i, j, true);
            end loop;
            check_word(matrix, 8*i+2*j, floor_div(total_re), cycle);
            check_word(matrix, 8*i+2*j+1, floor_div(total_im), cycle);
          end loop;
        end loop;
        checked := checked+1;
      end if;
    end loop;
    assert checked >= 2 severity failure;
    report "Products and covariance passed for N =" & integer'image(n);
    std.env.finish;
    wait;
  end process;
end architecture;
