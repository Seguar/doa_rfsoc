// Check the byte addresses and data actually sampled by a synchronous BRAM.
`timescale 1ns/1ps
module capture_tb;
  reg clk = 0, rst_n = 0, trig = 0, valid = 0;
  reg [1023:0] data = 0;
  wire [1023:0] dout;
  wire [127:0] we;
  wire [31:0] addr;
  wire en, ready;
  integer writes = 0;
  always #4 clk = ~clk;

  ADCRAMcapture #(.DWIDTH(1024), .MEM_SIZE_BYTES(256)) dut (
    .axis_clk(clk), .axis_aresetn(rst_n), .trig_cap(trig),
    .CAP_AXIS_tvalid(valid), .CAP_AXIS_tdata(data), .CAP_AXIS_tready(ready),
    .bram_clk(), .bram_rst(), .bram_wdata(dout), .bram_rdata(1024'b0),
    .bram_we(we), .bram_en(en), .bram_addr(addr)
  );

  always @(posedge clk) begin
    if (en && |we) begin
      if (writes >= 4 || addr !== (writes % 2)*128 || !(&we) ||
          dout !== {32{writes + 32'd1}})
        $fatal(1, "Unexpected write %0d at byte %0d, data %h", writes, addr, dout[31:0]);
      writes = writes + 1;
    end
  end

  task automatic send(input integer value);
    begin
      valid = 1;
      data = {32{value}};
      @(negedge clk);
      valid = 0;
      data = 'x;
    end
  endtask

  initial begin
    repeat(3) @(negedge clk);
    rst_n = 1;
    trig = 1;
    @(negedge clk);
    trig = 0;
    repeat(25) @(negedge clk);
    send(1);
    repeat(12) @(negedge clk);
    send(2);
    repeat(5) @(negedge clk);
    send(99);
    if (writes !== 2) $fatal(1, "Expected two separated writes");
    // Continuous data, including the exact trigger edge, then stop at capacity.
    trig = 1;
    @(negedge clk);
    trig = 0;
    repeat(14) @(negedge clk);
    send(3);
    send(4);
    send(99);
    repeat(4) @(negedge clk);
    if (writes !== 4 || !ready) $fatal(1, "Expected two continuous writes");
    $display("Capture passed");
    $finish;
  end
endmodule
