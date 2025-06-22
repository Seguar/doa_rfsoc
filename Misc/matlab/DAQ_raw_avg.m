% Read Python captures in the current directory and print angles in degrees.
raw = load('raw.mat', 'raw_d');
matrix = load('avg.mat', 'avg');
raw_d = raw.raw_d;

% Older exports used interleaved I0,Q0,...,I3,Q3 words.
if isvector(raw_d) && isreal(raw_d)
    words = reshape(double(raw_d), 8, []);
    raw_d = complex(words(1:2:end,:), words(2:2:end,:));
end

angles = IMS_dsp(raw_d, matrix.avg);
disp('Raw I/Q, MVDR and MUSIC (degrees)')
disp(angles.raw)
disp('FPGA covariance, MVDR and MUSIC (degrees)')
disp(angles.avg)
