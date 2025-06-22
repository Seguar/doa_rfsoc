function angles = IMS_dsp(raw_d, avg, loading)
%IMS_DSP Single-source MVDR and MUSIC peak directions in degrees.
%   raw_d is 4-by-N complex I+jQ. avg is a 4-by-4 FPGA covariance.
%   Either input may be [] or have a leading capture dimension, as in
%   the Python MAT files. Each output row represents one capture.
%   loading is a nonnegative fraction of mean channel power for MVDR.

if nargin < 3
    loading = 0;
end
validateattributes(loading, {'numeric'}, {'scalar','real','finite','nonnegative'});
if isempty(raw_d) && isempty(avg)
    error('DOA:NoData', 'Supply raw samples, averaged matrices or both.');
end

grid = -90:0.01:90;
A = exp(-1i*pi*(0:3).' * sind(grid));
angles.raw = scan(raw_d, false, A, grid, loading);
angles.avg = scan(avg, true, A, grid, loading);
end

function out = scan(data, averaged, A, grid, loading)
if isempty(data)
    out = zeros(0, 2);
    return
end
validateattributes(data, {'numeric'}, {'finite'});
if ismatrix(data)
    data = reshape(data, 1, size(data,1), size(data,2));
end
if ndims(data) > 3 || size(data,2) ~= 4 || (averaged && size(data,3) ~= 4)
    error('DOA:Shape', 'Expected 4-by-N raw data or 4-by-4 averaged matrices.');
end
out = zeros(size(data,1), 2);
for k = 1:size(data,1)
    X = reshape(double(data(k,:,:)), 4, []);
    if averaged
        % Signed truncation can offset conjugate imaginary words by one.
        delta = X - X';
        if any(real(delta(:)) ~= 0) || any(abs(imag(delta(:))) > 1)
            error('DOA:Layout', 'Inconsistent FPGA covariance words.');
        end
        R = (X + X') / 2;
    else
        R = X * X' / size(X,2);
    end
    power = real(diag(R));
    if mean(power) <= 0 || any(power < 0)
        error('DOA:Power', 'Invalid receiver power.');
    end
    R = R + eye(4) * (loading * mean(power));
    [V, D] = eig(R, 'vector');
    [values, order] = sort(real(D));
    if values(1) <= 4 * eps * values(end)
        error('DOA:Rank', 'Check capture rank or specify diagonal loading.');
    end
    noise = V(:,order(1:3));
    [~, im] = min(real(sum(conj(A) .* (R \ A), 1)));
    [~, is] = min(sum(abs(noise' * A).^2, 1));
    out(k,:) = grid([im, is]);  % MVDR, MUSIC
end
end
