---
name: spectral-analysis
description: |-
  Use when doing FFT, power spectral density (PSD), Welch averaging, windowing, or sampling-rate decisions on vehicle telemetry or dyno signals; when analyzing driveline orders, EPA-cycle speed traces, or driveline noise/vibration; when choosing a simulation output sampling rate or checking for aliasing and Nyquist limits; when converting between time-domain and frequency-domain energy (Parseval); when picking window functions or correcting amplitude for leakage. Covers power-of-two/radix FFT, Hann window 50% overlap, frequency resolution df = fs/N, and Eigen unsupported FFT / FFTW usage in C++.
  中文：用于对车辆遥测或测功机信号做 FFT、功率谱密度 (PSD)、Welch 平均、加窗或采样率决策；分析传动系阶次、EPA 循环速度轨迹或传动系噪声/振动；选择仿真输出采样率或检查混叠与 Nyquist 限制；在时域与频域能量之间换算（Parseval）；选择窗函数或做泄漏幅度校正。涵盖 2 的幂/基频 FFT、Hann 窗 50% 重叠、频率分辨率 df = fs/N，以及 C++ 中 Eigen unsupported FFT / FFTW 用法。
compatibility: requires C++20; FFTW or Eigen unsupported FFT module
metadata:
  version: "1.0"
  project: indigit-cat vehicle digital-twin
---

# Spectral Analysis

Scope: turn sampled time series from telemetry, dyno, or simulation output into
frequency-domain quantities (spectra, PSD, orders) correctly. Internal quantities
are SI. Sampling is uniform in time unless stated. The governing traps are
aliasing, leakage, and wrong amplitude/density normalization.

Hard tolerance ties (`docs/ACCEPTANCE_CONDITIONS.md` §4, `docs/PRD.md` §7.1):
reproducibility same-binary <= 1e-6, math/unit <= 1e-10. A spectrum is "right" only
if its integrated energy matches the time-domain energy to that gate (Parseval) and
if it is alias-free at the frequencies you report.

## Sampling theorem and Nyquist

For a signal sampled at `fs` Hz, the Nyquist frequency is `fN = fs / 2`. Content at
`f > fN` is folded back (aliased) into `[0, fN]` and cannot be removed afterward.
Before FFT, low-pass (anti-alias) filter below `fN`. A sample-and-hold or boxcar
averager is not a brick-wall filter; it attenuates but does not eliminate content
above `fN`.

Choosing simulation output sampling: the physics step is 1 ms (`fs = 1000 Hz`, so
`fN = 500 Hz`). Telemetry of interest (driveline orders, engine firing, wheel speed)
must lie below 500 Hz or be filtered. If a signal has energy at higher orders, raise
the output rate or band-limit; do not just report a spectrum that is aliased.

## Frequency resolution

`df = fs / N`, where N is the FFT length. `df` is the bin width, not the accuracy.
To separate two tones you need a window length (observation time `T = N / fs`) long
enough that `1/T` is small compared to the tone spacing. Example: `fs = 1000 Hz`,
`N = 1000` -> `df = 1 Hz`, observation time 1 s. To resolve 0.1 Hz driveline order
splits, observe >= 10 s. Zero-padding increases interpolation (visual) density of
the spectrum but does NOT improve resolution: resolution is set by `T`, not by the
zero-padded length.

## FFT: power-of-two and radix

The FFT is O(N log N) vs O(N^2) for the naive DFT. Most libraries (FFTW, Eigen FFT)
accept arbitrary N but are fastest on power-of-two or small-prime (radix-2/3/5)
lengths. For a fixed analysis, pick N = power of two >= number of samples; pad the
rest with zeros. Note the sign and normalization convention of the library:
FFTW forward is unnormalized (`X[k] = sum x[n] exp(-i 2 pi k n / N)`); normalize by
`1/N` yourself, and account for the `1/N` only once when computing PSD.

C++ options in this repo:

- FFTW (external, add as dependency; not currently a CMakeLists target)
- Eigen unsupported FFT module: `#include <unsupported/Eigen/FFT>`,
  `Eigen::FFT<double> fft; std::vector<std::complex<double>> out; fft.fwd(out, in);`
  where `in` is a `std::vector<double>`. Eigen FFT uses KissFFT internally and is
  fine for moderate N.
- Plain `std::vector<double>` in, `std::vector<std::complex<double>>` out. No
  fixed-size `std::array` FFT for large N; keep data in contiguous double arrays.

## Window functions and leakage

A rectangular window (no window) is a `sinc` in frequency: each tone leaks into all
bins, and a non-integer number of cycles within N spreads energy across the whole
spectrum (spectral leakage). Apply a window to the time segment before FFT.

Common windows and tradeoffs:

| Window | Mainlobe width (bins) | Sidelobe rolloff | Use |
|---|---|---|---|
| Rectangular | 2 | -13 dB (slow) | only integer-cycle signals, avoid |
| Hann | 4 | -31 dB (fast) | default for PSD, good leakage rejection |
| Hamming | 4 | -43 dB first lobe, slow | similar, slightly less leakage at first lobe |
| Blackman | 6 | -58 dB | maximum leakage rejection, wider mainlobe |
| Flat-top | ~5 | moderate | amplitude accuracy for discrete tones |

Hann window (50% overlap) is the default Welch setup. The Hann window has a
coherent (amplitude) gain of 0.5 and a noise bandwidth of 1.5 bins; correct for both
when reporting amplitude or density.

Amplitude correction for leakage: a windowed FFT of a pure tone shows the tone peak
at `A * CG / 2` (two-sided) where `CG` is the window coherent gain (`CG = mean(w)`,
Hann -> 0.5). Divide the peak by `CG` to recover the amplitude, and account for the
two-sided `1/2`. Alternatively report a density (PSD), which is window-corrected via
the noise bandwidth.

## PSD via Welch averaging

Welch's method: split the signal into overlapping segments, window each, FFT each,
average the squared magnitudes, normalize to a power spectral density.

Algorithm (Hann, 50% overlap):

1. segment length `M` (power of two), overlap `M/2`
2. for each segment: multiply by Hann window, FFT, take `|X|^2`
3. average `|X|^2` over all segments
4. normalize by `(fs * sum(w^2))` for a one-sided PSD in `V^2/Hz` (or `(N)^2`-style
   per library convention); multiply by 2 for one-sided except DC and Nyquist bins

Overlap reduces variance (more segments from the same data) at the cost of
correlated segments. 50% overlap with Hann is standard; >50% adds little variance
reduction for Hann. Averaging more segments lowers PSD variance but lowers `df`
(more segments -> shorter M -> larger `df`). Pick M to balance resolution vs
variance.

Units: PSD is a density (per Hz). An FFT magnitude squared is energy, not density.
Do not report an FFT magnitude as a PSD without the `1/fs` (or `1/df`) density
normalization. SI: signal in m/s -> PSD in (m/s)^2/Hz; acceleration in m/s^2 ->
(m/s^2)^2/Hz.

## Integration in frequency vs time domain (Parseval)

Parseval: total energy is conserved between domains.
`sum |x[n]|^2 = (1/N) sum |X[k]|^2` (for the unnormalized forward FFT). Use this to
check correctness: integrate the PSD over frequency and compare to the time-domain
mean square `mean(x^2)`; they must agree to the 1e-6 reproducibility gate after
window/overlap normalization. A mismatch means a wrong normalization, a missing
window gain, or double-counted one-sided/two-sided factor. This is the single most
reliable self-check for a PSD implementation.

Integrating the PSD of speed over a band gives mean-square speed in that band, not
distance. Distance/energy integrals over a cycle belong to the time domain (see
cycle energy below), not to spectral integration.

## Aliasing traps

- A signal sampled at 1 kHz with a 400 Hz component and a 700 Hz component: the 700
  Hz folds to 300 Hz and is indistinguishable from real 300 Hz. Never report a
  peak without checking it is below `fN` and ideally below the anti-alias cutoff.
- Driveline orders scale with speed. An engine order at high RPM can exceed `fN`
  while the same order at low RPM is fine. Check the worst-case (highest) speed,
  not the average.
- Downsampling without a preceding low-pass filter aliases. If a 1 kHz telemetry
  stream is downsampled to 100 Hz, filter below 50 Hz first, then decimate.

## Project ties

Telemetry / dyno signal processing (`docs/DRIVING_FACTORS.md`, engine and wheel
orders): engine firing order, wheel rotation order, and driveline resonances show up
as speed-proportional tones. Use order analysis (resample to angle domain) for
rotating machinery rather than a fixed-time FFT when speed varies; a plain FFT
smears a speed-varying tone into a wide band. For fixed-speed dyno pulls a fixed
window FFT is acceptable.

EPA-cycle speed-trace analysis (`include/vehicle/cycle.hpp`,
`adapters/cycle/cycle_import.cpp`, REQ-003 in `README.md`): the prescribed speed
trace is a time series in seconds and m/s (or km/h, converted to SI on import).
Cycle energy is computed by exact piecewise integration at power sign changes in the
TIME domain (`cycle_sha256`, `positive_J`, `negative_J`); do NOT estimate it from a
spectrum. Spectral analysis on a cycle trace is useful only for characterizing the
trace's bandwidth (to choose a replay sample rate) or checking for spurious
high-frequency content from a noisy trace, never for energy accounting.

Choosing simulation output sampling (`docs/ACCEPTANCE_CONDITIONS.md` §3, 1 ms step):
the 1 ms physics step gives `fN = 500 Hz`. Any quantity reported spectrally
(ride frequency, wheel-hop, driveline vibration) must be below 500 Hz or filtered.
When a future high-fidelity backend (Chrono) produces contact forces at higher
rates, band-limit before spectral reporting.
