function test_matlab
% Run from the repository root with addpath('tests'); test_matlab
root = fileparts(fileparts(mfilename('fullpath')));
addpath(fullfile(root, 'Misc', 'matlab'));
theta = [-26.35 41.72];
raw = complex(zeros(2,4,5));
avg = complex(zeros(2,4,4));
for k = 1:2
    a = exp(-1i*pi*(0:3).' * sind(theta(k)));
    x = [1000*a, 200*eye(4)];
    raw(k,:,:) = x;
    r = x*x'/size(x,2);
    avg(k,:,:) = complex(floor(real(r)),floor(imag(r)));
end
angles = IMS_dsp(raw, avg);
assert(max(abs(angles.raw - theta.'), [], 'all') < 0.011)
assert(max(abs(angles.avg - theta.'), [], 'all') < 0.011)

single = IMS_dsp(squeeze(raw(1,:,:)), []);
assert(isequal(single.raw, angles.raw(1,:)) && isempty(single.avg))
loaded = IMS_dsp([], a*a', 0.01);
assert(max(abs(loaded.avg - theta(2))) < 0.011)

check_error(@() IMS_dsp(zeros(4,10), []), 'DOA:Power')
check_error(@() IMS_dsp([], ones(4)), 'DOA:Rank')
check_error(@() IMS_dsp(ones(8,10), []), 'DOA:Shape')
check_error(@() IMS_dsp([], triu(ones(4))), 'DOA:Layout')
disp('MATLAB DOA tests passed')
end

function check_error(f, expected)
try
    f();
catch err
    assert(strcmp(err.identifier, expected), 'Unexpected error %s', err.message)
    return
end
error('DOA:Test', 'Missing error %s.', expected)
end
