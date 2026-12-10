"""Standalone RWAV <-> WAV converter.

This is a self-contained utility (not wired into the patcher yet).  It can:

* Decode an NW4R ``RWAV`` file (PCM8, PCM16 or DSP-ADPCM) to a standard
  16-bit PCM ``.wav``.
* Encode a 16-bit PCM ``.wav`` back into an ``RWAV`` (DSP-ADPCM by default,
  or lossless PCM16 with ``--pcm16``).

The RWAV binary layout follows BrawlCrate's ``RWAV.cs``:

    RWAV (0x20)  : NW4RCommonHeader + info/data offset+length
    INFO         : 'INFO' + size + WaveInfo + channel table + per-channel
                   ChannelInfo + (for ADPCM) ADPCMInfo
    DATA         : 'DATA' + size + per-channel sample data (0x20 aligned)

DSP-ADPCM is the Nintendo GameCube/Wii 4-bit ADPCM codec: 8-byte frames whose
first byte is ``(coef_index << 4) | scale_exponent`` followed by 14 signed
4-bit samples.  Decoding is exact; encoding simulates the decoder per sample so
the output is always a valid, drift-free stream.

Usage:
    python rwav_converter.py decode  input.rwav  output.wav
    python rwav_converter.py encode  input.wav   output.rwav [--pcm16] [--loop N]
"""

from __future__ import annotations

import argparse
import array
import io
import math
import struct
import sys
import wave
from dataclasses import dataclass, field

try:
    import numpy as _np
except Exception:  # numpy is optional; the pure-Python encoder is the fallback
    _np = None

# Encoding ids (AudioFormatInfo._encoding)
ENC_PCM8 = 0
ENC_PCM16 = 1
ENC_ADPCM = 2

SAMPLES_PER_FRAME = 14
NIBBLES_PER_FRAME = 16
BYTES_PER_FRAME = 8

# Limits observed in every retail SD stream: the scale exponent never exceeds
# 12 and no predictor sits on the stability limit.
MAX_SCALE = 12
MAX_POLE_RADIUS = 0.985


def _clamp16(value: int) -> int:
    if value > 32767:
        return 32767
    if value < -32768:
        return -32768
    return value


def _clamp_short(value: int) -> int:
    return max(-32768, min(32767, int(value)))


def _align(value: int, alignment: int) -> int:
    rem = value % alignment
    return value if rem == 0 else value + (alignment - rem)


def nibbles_from_samples(num_samples: int) -> int:
    """DSP-ADPCM nibble address of a sample index.

    Each 16-nibble frame is a 2-nibble header followed by 14 samples, so sample
    ``s`` lives at ``(s // 14) * 16 + s % 14 + 2``.  The same formula gives the
    end address when passed the sample count.  Matches every RWAV in the retail
    SD WZSound (loop start and end fields).
    """
    return (num_samples // SAMPLES_PER_FRAME) * NIBBLES_PER_FRAME \
        + num_samples % SAMPLES_PER_FRAME + 2


def samples_from_nibbles(nibbles: int) -> int:
    """Sample count for an ADPCM nibble count (BrawlCrate WaveInfo.Get)."""
    return nibbles // 16 * 14 + (nibbles % 16 - 2)


# --------------------------------------------------------------------------- #
# Parsed representation                                                        #
# --------------------------------------------------------------------------- #

@dataclass
class ChannelData:
    coefs: list = field(default_factory=lambda: [0] * 16)  # 8 (c1,c2) pairs
    ps: int = 0
    yn1: int = 0
    yn2: int = 0
    lps: int = 0
    lyn1: int = 0
    lyn2: int = 0
    samples: list = field(default_factory=list)            # decoded int16 PCM


@dataclass
class RwavSound:
    encoding: int = ENC_ADPCM
    looped: int = 0
    sample_rate: int = 32000
    loop_start: int = 0
    num_samples: int = 0
    channels: list = field(default_factory=list)           # list[ChannelData]


# --------------------------------------------------------------------------- #
# DSP-ADPCM codec                                                              #
# --------------------------------------------------------------------------- #

def decode_dsp_adpcm(data: bytes, start: int, num_samples: int, coefs, yn1=0, yn2=0):
    """Decode ``num_samples`` samples of DSP-ADPCM starting at ``data[start]``."""
    frames = (num_samples + SAMPLES_PER_FRAME - 1) // SAMPLES_PER_FRAME
    if _np is None or num_samples <= 0 or start < 0 or start + frames * BYTES_PER_FRAME > len(data):
        return _decode_dsp_adpcm_plain(data, start, num_samples, coefs, yn1, yn2)

    # Everything that does not depend on the previous samples is worked out for
    # the whole stream at once; only the feedback itself runs sample by sample.
    stream = _np.frombuffer(data, dtype=_np.uint8, count=frames * BYTES_PER_FRAME, offset=start)
    stream = stream.reshape(frames, BYTES_PER_FRAME)
    header = stream[:, 0]
    nibbles = _np.empty((frames, SAMPLES_PER_FRAME), dtype=_np.int64)
    nibbles[:, 0::2] = stream[:, 1:] >> 4
    nibbles[:, 1::2] = stream[:, 1:] & 0x0F
    nibbles[nibbles >= 8] -= 16
    scale_shift = (header & 0x0F).astype(_np.int64)[:, None]
    excitation = (((nibbles << scale_shift) << 11) + 1024).reshape(-1)[:num_samples].tolist()
    predictors = [(coefs[index * 2], coefs[index * 2 + 1]) for index in range(len(coefs) // 2)]

    out = []
    append = out.append
    hist1, hist2 = yn1, yn2
    position = 0
    for coef_index in (header >> 4).tolist():
        c1, c2 = predictors[coef_index]
        for value in excitation[position:position + SAMPLES_PER_FRAME]:
            value = (value + c1 * hist1 + c2 * hist2) >> 11
            if value > 32767:
                value = 32767
            elif value < -32768:
                value = -32768
            hist2 = hist1
            hist1 = value
            append(value)
        position += SAMPLES_PER_FRAME
    return out


def _decode_dsp_adpcm_plain(data, start, num_samples, coefs, yn1=0, yn2=0):
    """The decoder without NumPy; also reads streams whose last frame is cut short."""
    out = []
    hist1, hist2 = yn1, yn2
    pos = start
    produced = 0
    while produced < num_samples:
        header = data[pos]
        pos += 1
        scale = 1 << (header & 0x0F)
        coef_index = (header >> 4) & 0x0F
        c1 = coefs[coef_index * 2]
        c2 = coefs[coef_index * 2 + 1]
        for s in range(SAMPLES_PER_FRAME):
            if produced >= num_samples:
                break
            if s % 2 == 0:
                nibble = (data[pos] >> 4) & 0x0F
            else:
                nibble = data[pos] & 0x0F
                pos += 1
            if nibble >= 8:
                nibble -= 16
            value = (((nibble * scale) << 11) + 1024 + c1 * hist1 + c2 * hist2) >> 11
            value = _clamp16(value)
            hist2 = hist1
            hist1 = value
            out.append(value)
            produced += 1
    return out


def _encode_frame(frame_samples, hist1, hist2, coef_pairs):
    """Pick the (coef, scale, nibbles) that best reproduce one frame.

    Returns (header_byte, data_bytes(7), new_hist1, new_hist2).
    """
    best = None
    for coef_index, (c1, c2) in enumerate(coef_pairs):
        # Pick a starting scale from the largest residual for this predictor.
        max_residual = 0
        h1, h2 = hist1, hist2
        for target in frame_samples:
            predictor = (c1 * h1 + c2 * h2) >> 11
            residual = target - predictor
            if abs(residual) > abs(max_residual):
                max_residual = residual
            h2 = h1
            h1 = target  # rough history for scale estimation
        scale = 0
        limit = abs(max_residual)
        while scale < MAX_SCALE and limit > 7:
            scale += 1
            limit >>= 1

        for trial_scale in (scale, min(scale + 1, MAX_SCALE), max(scale - 1, 0)):
            h1, h2 = hist1, hist2
            nibbles = []
            error = 0
            step = (1 << trial_scale) << 11
            for target in frame_samples:
                predictor = c1 * h1 + c2 * h2
                base = (target << 11) - 1024 - predictor
                nibble = int(round(base / step)) if step else 0
                if nibble < -8:
                    nibble = -8
                elif nibble > 7:
                    nibble = 7
                value = (((nibble * (1 << trial_scale)) << 11) + 1024 + predictor) >> 11
                value = _clamp16(value)
                error += (value - target) * (value - target)
                h2 = h1
                h1 = value
                nibbles.append(nibble & 0x0F)
            if best is None or error < best[0]:
                best = (error, coef_index, trial_scale, nibbles, h1, h2)

    _err, coef_index, scale, nibbles, new_h1, new_h2 = best
    while len(nibbles) < SAMPLES_PER_FRAME:
        nibbles.append(0)
    header = ((coef_index & 0x0F) << 4) | (scale & 0x0F)
    body = bytes(((nibbles[2 * k] << 4) | nibbles[2 * k + 1]) for k in range(7))
    return header, body, new_h1, new_h2


def encode_dsp_adpcm(samples, coefs):
    """Encode PCM16 samples to DSP-ADPCM bytes using the given 16-short coefs.

    Uses a fast NumPy-vectorised predictor/scale search (when NumPy is
    available) followed by an exact per-sample pass, which is ~8x faster than
    the pure-Python search with effectively identical quality.
    """
    if _np is not None and len(samples) >= SAMPLES_PER_FRAME:
        try:
            return _encode_dsp_adpcm_np(samples, coefs)
        except Exception:
            pass  # fall back to the reference implementation

    coef_pairs = [(coefs[i * 2], coefs[i * 2 + 1]) for i in range(8)]
    out = bytearray()
    hist1 = hist2 = 0
    first_header = 0
    for start in range(0, len(samples), SAMPLES_PER_FRAME):
        frame = samples[start:start + SAMPLES_PER_FRAME]
        header, body, hist1, hist2 = _encode_frame(frame, hist1, hist2, coef_pairs)
        if start == 0:
            first_header = header
        out.append(header)
        out.extend(body)
    return bytes(out), first_header


def _search_coef_scale_np(s, coef_pairs):
    """Vectorised per-frame (coef_index, scale) estimate using original-sample
    history.  Only used to *rank* predictors; the exact nibbles are produced by
    the sequential pass with real quantised feedback."""
    N = len(s)
    nframes = (N + SAMPLES_PER_FRAME - 1) // SAMPLES_PER_FRAME
    pad = nframes * SAMPLES_PER_FRAME - N
    h1 = _np.empty(N, dtype=_np.int64)
    h2 = _np.empty(N, dtype=_np.int64)
    h1[0] = 0
    h1[1:] = s[:-1]
    h2[0] = 0
    if N > 1:
        h2[1] = 0
    if N > 2:
        h2[2:] = s[:-2]

    best_err = None
    best_coef = None
    best_scale = None
    for ci, (c1, c2) in enumerate(coef_pairs):
        pred = c1 * h1 + c2 * h2
        resid = s - (pred >> 11)
        rp = _np.concatenate([_np.abs(resid), _np.zeros(pad, dtype=_np.int64)]).reshape(nframes, SAMPLES_PER_FRAME)
        scale = _np.zeros(nframes, dtype=_np.int64)
        limit = rp.max(axis=1).copy()
        for _ in range(MAX_SCALE):
            m = (scale < MAX_SCALE) & (limit > 7)
            scale[m] += 1
            limit[m] >>= 1
        sc = _np.repeat(scale, SAMPLES_PER_FRAME)[:N]
        step = (_np.int64(1) << sc) << 11
        nib = _np.clip(_np.round(((s << 11) - 1024 - pred) / step).astype(_np.int64), -8, 7)
        val = _np.clip(((nib * (_np.int64(1) << sc) << 11) + 1024 + pred) >> 11, -32768, 32767)
        err = (val - s) ** 2
        ep = _np.concatenate([err, _np.zeros(pad, dtype=_np.int64)]).reshape(nframes, SAMPLES_PER_FRAME).sum(axis=1)
        if best_err is None:
            best_err, best_coef, best_scale = ep, _np.full(nframes, ci), scale
        else:
            take = ep < best_err
            best_err = _np.where(take, ep, best_err)
            best_coef = _np.where(take, ci, best_coef)
            best_scale = _np.where(take, scale, best_scale)
    return best_coef, best_scale


def _encode_dsp_adpcm_np(samples, coefs):
    coef_pairs = [(coefs[i * 2], coefs[i * 2 + 1]) for i in range(8)]
    s = _np.asarray(samples, dtype=_np.int64)
    best_coef, best_scale = _search_coef_scale_np(s, coef_pairs)
    sl = samples.tolist() if hasattr(samples, "tolist") else list(samples)
    out = _exact_pass(sl, coef_pairs, best_coef, best_scale)
    return bytes(out), out[0]


def _exact_pass(sl, coef_pairs, best_coef, best_scale, first_frame=0, hist1=0, hist2=0, skipped=0):
    """Encode frames ``first_frame`` onwards with real quantised feedback,
    starting from the decoder history ``hist1``/``hist2``.  Each frame uses the
    ranked predictor and the best of the estimated scale and its neighbours.
    ``sl`` may leave out the first ``skipped`` samples."""
    out = bytearray()
    nframes = len(best_coef)
    for fi in range(first_frame, nframes):
        ci = int(best_coef[fi])
        c1, c2 = coef_pairs[ci]
        est = int(best_scale[fi])
        frame = sl[fi * SAMPLES_PER_FRAME - skipped:(fi + 1) * SAMPLES_PER_FRAME - skipped]
        # Exact pass with quantised feedback; refine the scale by +/-1.
        best = None
        for ts in (est, min(est + 1, MAX_SCALE), max(est - 1, 0)):
            h1, h2 = hist1, hist2
            nibbles = []
            error = 0
            step = (1 << ts) << 11
            for target in frame:
                predictor = c1 * h1 + c2 * h2
                nibble = int(round(((target << 11) - 1024 - predictor) / step)) if step else 0
                if nibble < -8:
                    nibble = -8
                elif nibble > 7:
                    nibble = 7
                value = _clamp16((((nibble * (1 << ts)) << 11) + 1024 + predictor) >> 11)
                error += (value - target) * (value - target)
                h2 = h1
                h1 = value
                nibbles.append(nibble & 0x0F)
            if best is None or error < best[0]:
                best = (error, ts, nibbles, h1, h2)
        _err, ts, nibbles, hist1, hist2 = best
        while len(nibbles) < SAMPLES_PER_FRAME:
            nibbles.append(0)
        out.append(((ci & 0x0F) << 4) | (ts & 0x0F))
        out.extend(((nibbles[2 * k] << 4) | nibbles[2 * k + 1]) for k in range(7))
    return out


# Encoding several sounds together: one sound has to be encoded sample after
# sample, but separate sounds are independent, so the same step is done for all
# of them at once.  Below LOCKSTEP_MIN_JOBS sounds the plain loop is faster.
LOCKSTEP_MIN_JOBS = 7
LOCKSTEP_MAX_SAMPLES = 8_000_000     # samples held in memory by one batch


def encode_dsp_adpcm_many(jobs, progress=None):
    """``encode_dsp_adpcm`` for many ``(samples, coefs)`` jobs, with identical
    results.  ``progress(done, total)`` counts samples."""
    results = [None] * len(jobs)
    total = sum(len(samples) for samples, _coefs in jobs) or 1
    done = [0]

    def advance(count):
        done[0] += count
        if progress:
            progress(min(done[0], total), total)

    def single(index):
        samples, coefs = jobs[index]
        results[index] = encode_dsp_adpcm(samples, coefs)
        advance(len(samples))

    prepared = []
    for index, (samples, coefs) in enumerate(jobs):
        if _np is None or len(samples) < SAMPLES_PER_FRAME:
            single(index)
            continue
        try:
            coef_pairs = [(coefs[i * 2], coefs[i * 2 + 1]) for i in range(8)]
            s = _np.asarray(samples, dtype=_np.int64)
            best_coef, best_scale = _search_coef_scale_np(s, coef_pairs)
            prepared.append((index, s, coef_pairs, best_coef, best_scale))
        except Exception:
            single(index)

    # Longest first, in batches of bounded size.
    prepared.sort(key=lambda item: -len(item[1]))
    position = 0
    while position < len(prepared):
        batch, held = [], 0
        while position < len(prepared) and (not batch or held + len(prepared[position][1]) <= LOCKSTEP_MAX_SAMPLES):
            batch.append(prepared[position])
            held += len(prepared[position][1])
            position += 1
        encoded = None
        if len(batch) >= LOCKSTEP_MIN_JOBS:
            before = done[0]
            try:
                encoded = _exact_pass_lockstep(batch, advance)
            except Exception:
                encoded = None
                done[0] = before
        if encoded is None:
            for index, _s, _pairs, _coef, _scale in batch:
                single(index)
        else:
            for (index, _s, _pairs, _coef, _scale), blob in zip(batch, encoded):
                results[index] = (blob, blob[0])
    if progress:
        progress(total, total)
    return results


def _exact_pass_lockstep(batch, advance):
    """``_exact_pass`` for a batch of sounds (longest first), stepping through
    all of them together.  Returns the encoded bytes of each."""
    np = _np
    count = len(batch)
    full = np.array([len(s) // SAMPLES_PER_FRAME for _i, s, _p, _c, _sc in batch], dtype=np.int64)
    frames = int(full[0])
    # The sounds' complete frames laid end to end.
    frame_start = np.concatenate(([0], np.cumsum(full)[:-1]))
    sample_start = frame_start * SAMPLES_PER_FRAME
    targets = np.concatenate([s[:int(n) * SAMPLES_PER_FRAME] for (_i, s, _p, _c, _sc), n in zip(batch, full)])
    coef_index, c1_all, c2_all, est_all = [], [], [], []
    for (_index, _s, coef_pairs, best_coef, best_scale), n in zip(batch, full):
        pairs = np.asarray(coef_pairs, dtype=np.int64)
        chosen = np.asarray(best_coef[:int(n)], dtype=np.int64)
        coef_index.append(chosen)
        c1_all.append(pairs[chosen, 0])
        c2_all.append(pairs[chosen, 1])
        est_all.append(np.asarray(best_scale[:int(n)], dtype=np.int64))
    coef_index, c1_all, c2_all, est_all = (np.concatenate(part) for part in (coef_index, c1_all, c2_all, est_all))
    # Sounds still running at each frame: a prefix, because they are sorted by length.
    active_at = (full[:, None] > np.arange(frames)[None, :]).sum(axis=0)

    out = np.zeros((int(full.sum()), BYTES_PER_FRAME), dtype=np.uint8)
    hist1 = np.zeros(count, dtype=np.int64)
    hist2 = np.zeros(count, dtype=np.int64)
    columns = np.arange(count)
    within = np.arange(SAMPLES_PER_FRAME)[:, None]
    nibbles = np.empty((SAMPLES_PER_FRAME, 3, count), dtype=np.int64)
    maximum, minimum, rint = np.maximum, np.minimum, np.rint
    stopped_at = frames
    reported = 0
    for fi in range(frames):
        active = int(active_at[fi])
        if active < LOCKSTEP_MIN_JOBS:
            stopped_at = fi           # the few long sounds left finish in the plain loop
            break
        rows = frame_start[:active] + fi
        c1, c2, est = c1_all[rows], c2_all[rows], est_all[rows]
        scales = np.stack((est, minimum(est + 1, MAX_SCALE), maximum(est - 1, 0)))
        step = np.left_shift(1, scales) << 11
        step_float = step.astype(np.float64)
        frame = targets[(sample_start[:active] + fi * SAMPLES_PER_FRAME)[None, :] + within]   # [sample, sound]
        frame_q11 = frame << 11
        h1, h2 = hist1[:active], hist2[:active]
        error = np.zeros((3, active), dtype=np.int64)
        for k in range(SAMPLES_PER_FRAME):
            predictor = c1 * h1
            predictor += c2 * h2
            predictor += 1024
            scaled = (frame_q11[k] - predictor) / step_float
            rint(scaled, out=scaled)
            maximum(scaled, -8, out=scaled)
            minimum(scaled, 7, out=scaled)
            nibble = scaled.astype(np.int64)
            value = nibble * step
            value += predictor
            value >>= 11
            maximum(value, -32768, out=value)
            minimum(value, 32767, out=value)
            difference = value - frame[k]
            difference *= difference
            error += difference
            h2 = h1
            h1 = value
            nibbles[k, :, :active] = nibble
        best = error.argmin(axis=0)           # first of equal errors, like the plain loop
        cols = columns[:active]
        new_h1, new_h2 = h1[best, cols], h2[best, cols]
        hist1[:active] = new_h1
        hist2[:active] = new_h2
        chosen = nibbles[:, best, cols] & 0x0F
        out[rows, 0] = (coef_index[rows] << 4) | scales[best, cols]
        out[rows, 1:] = ((chosen[0::2] << 4) | chosen[1::2]).T
        reported += active
        if fi % 64 == 63:
            advance(reported * SAMPLES_PER_FRAME)
            reported = 0
    advance(reported * SAMPLES_PER_FRAME)

    encoded = []
    for j, (_index, s, coef_pairs, best_coef, best_scale) in enumerate(batch):
        reached = min(int(full[j]), stopped_at)
        first = int(frame_start[j])
        blob = bytearray(out[first:first + reached].tobytes())
        if reached < len(best_coef):          # a partial last frame, or frames left to the plain loop
            skipped = reached * SAMPLES_PER_FRAME
            blob += _exact_pass(s[skipped:].tolist(), coef_pairs, best_coef, best_scale,
                                first_frame=reached, hist1=int(hist1[j]), hist2=int(hist2[j]), skipped=skipped)
            advance(len(s) - skipped)
        encoded.append(bytes(blob))
    return encoded


def _pole_radius(a1: float, a2: float) -> float:
    """Largest pole magnitude of the predictor y[n] = a1*y[n-1] + a2*y[n-2]."""
    disc = a1 * a1 + 4.0 * a2
    if disc >= 0:
        root = math.sqrt(disc)
        return max(abs(a1 + root), abs(a1 - root)) / 2.0
    return math.sqrt(-a2)


def _stabilise(a1: float, a2: float):
    """Pull a predictor's poles inside ``MAX_POLE_RADIUS`` so decoder state
    errors (e.g. at a loop wrap) die out instead of persisting or growing."""
    radius = _pole_radius(a1, a2)
    if radius > MAX_POLE_RADIUS:
        g = MAX_POLE_RADIUS / radius
        return a1 * g, a2 * g * g
    return a1, a2


def _fit_predictors_np(samples):
    """Fit 8 predictors to the sound: split-and-refine (LBG) where every frame
    is assigned to the predictor with the least prediction error and each
    predictor is re-solved over its frames."""
    x = _np.asarray(samples, dtype=_np.float64)
    frames = len(x) // SAMPLES_PER_FRAME
    if frames == 0:
        return None
    n = frames * SAMPLES_PER_FRAME
    x0 = x[:n]
    x1 = _np.concatenate(([0.0], x[:n - 1]))
    x2 = _np.concatenate(([0.0, 0.0], x[:n - 2]))

    def per_frame(values):
        return values.reshape(frames, SAMPLES_PER_FRAME).sum(axis=1)

    c00, r1, r2 = per_frame(x0 * x0), per_frame(x0 * x1), per_frame(x0 * x2)
    m11, m12, m22 = per_frame(x1 * x1), per_frame(x1 * x2), per_frame(x2 * x2)

    def solve(mask):
        s_r1, s_r2 = float(r1[mask].sum()), float(r2[mask].sum())
        s11, s12, s22 = float(m11[mask].sum()), float(m12[mask].sum()), float(m22[mask].sum())
        det = s11 * s22 - s12 * s12
        if det > 1e-9 * max(s11 * s22, 1.0):
            return _stabilise((s_r1 * s22 - s_r2 * s12) / det, (s_r2 * s11 - s_r1 * s12) / det)
        if s11 > 0:
            return _stabilise(s_r1 / s11, 0.0)
        return 0.0, 0.0

    book = [solve(slice(None))]
    while True:
        for _ in range(6):
            a1 = _np.array([b[0] for b in book])[:, None]
            a2 = _np.array([b[1] for b in book])[:, None]
            err = c00 - 2.0 * (a1 * r1 + a2 * r2) + a1 * a1 * m11 + 2.0 * a1 * a2 * m12 + a2 * a2 * m22
            assign = err.argmin(axis=0)
            for k in range(len(book)):
                mask = assign == k
                if mask.any():
                    book[k] = solve(mask)
        if len(book) >= 8:
            return book
        book = [_stabilise(a1 + d, a2 - d / 2) for a1, a2 in book for d in (0.02, -0.02)]


def compute_coefficients(samples):
    """Build 8 predictor pairs (16 shorts) for a channel.

    Every predictor is stable (poles inside ``MAX_POLE_RADIUS``), like the
    retail encoder's, so a decoder whose history differs slightly from the
    encoder's recovers instead of drifting.
    """
    book = None
    if _np is not None and len(samples) >= SAMPLES_PER_FRAME:
        try:
            book = _fit_predictors_np(samples)
        except Exception:
            book = None

    if book is None:
        r0 = r1 = r2 = 0
        prev1 = prev2 = 0
        for x in samples:
            r0 += x * x
            r1 += x * prev1
            r2 += x * prev2
            prev2 = prev1
            prev1 = x
        book = [(0.0, 0.0), (0.9, 0.0), (1.8, -0.85), (1.5, -0.6), (1.0, -0.5), (0.0, -0.9)]
        det = r0 * r0 - r1 * r1
        if r0 > 0 and det != 0:
            book.append(((r1 * r0 - r2 * r1) / det, (r0 * r2 - r1 * r1) / det))
            book.append((r1 / r0, 0.0))
        else:
            book.extend([(0.5, 0.0), (1.2, -0.4)])
        book = [_stabilise(a1, a2) for a1, a2 in book]

    coefs = []
    for a1, a2 in book[:8]:
        coefs.append(_clamp_short(round(a1 * 2048)))
        coefs.append(_clamp_short(round(a2 * 2048)))
    return coefs


# --------------------------------------------------------------------------- #
# RWAV parsing                                                                 #
# --------------------------------------------------------------------------- #

def _u16(b, o):
    return struct.unpack_from(">H", b, o)[0]


def _s16(b, o):
    return struct.unpack_from(">h", b, o)[0]


def _u32(b, o):
    return struct.unpack_from(">I", b, o)[0]


def _s32(b, o):
    return struct.unpack_from(">i", b, o)[0]


def read_rwav(data: bytes) -> RwavSound:
    if data[:4] != b"RWAV":
        raise ValueError("Not an RWAV file (missing 'RWAV' magic).")

    info_off = _u32(data, 0x10)
    data_off = _u32(data, 0x18)

    wi = info_off + 8  # WaveInfo base; offsets inside WaveInfo are relative to it.
    encoding = data[wi + 0]
    looped = data[wi + 1]
    channels = data[wi + 2]
    sample_rate = _u16(data, wi + 4)
    loop_start = _s32(data, wi + 8)
    nibbles = _s32(data, wi + 0x0C)
    channel_table_off = _u32(data, wi + 0x10)

    if encoding == ENC_ADPCM:
        num_samples = samples_from_nibbles(nibbles)
    else:
        num_samples = nibbles

    # For ADPCM the loop_start field is a NIBBLE address; normalise it to a
    # sample index so RwavSound.loop_start is always in samples.
    if encoding == ENC_ADPCM and looped:
        loop_start = samples_from_nibbles(loop_start)

    sound = RwavSound(
        encoding=encoding,
        looped=looped,
        sample_rate=sample_rate,
        loop_start=loop_start,
        num_samples=num_samples,
    )

    sample_base = data_off + 8  # DATA block content
    for c in range(channels):
        channel_info_off = _u32(data, wi + channel_table_off + c * 4)
        ci = wi + channel_info_off
        channel_data_off = _s32(data, ci + 0x00)
        adpcm_info_off = _s32(data, ci + 0x04)

        chan = ChannelData()
        start = sample_base + channel_data_off

        if encoding == ENC_ADPCM:
            ai = wi + adpcm_info_off
            chan.coefs = [_s16(data, ai + 2 * i) for i in range(16)]
            chan.ps = _s16(data, ai + 0x22)
            chan.yn1 = _s16(data, ai + 0x24)
            chan.yn2 = _s16(data, ai + 0x26)
            chan.lps = _s16(data, ai + 0x28)
            chan.lyn1 = _s16(data, ai + 0x2A)
            chan.lyn2 = _s16(data, ai + 0x2C)
            chan.samples = decode_dsp_adpcm(data, start, num_samples, chan.coefs,
                                            chan.yn1, chan.yn2)
        elif encoding == ENC_PCM16:
            chunk = bytes(data[start:start + 2 * max(num_samples, 0)])
            if len(chunk) != 2 * max(num_samples, 0):
                raise ValueError("RWAV sample data is cut short.")
            values = array.array("h")
            values.frombytes(chunk)
            if sys.byteorder == "little":      # the samples are stored big-endian
                values.byteswap()
            chan.samples = values.tolist()
        elif encoding == ENC_PCM8:
            chan.samples = []
            for i in range(num_samples):
                v = data[start + i]
                if v >= 128:
                    v -= 256
                chan.samples.append(v << 8)
        else:
            raise ValueError(f"Unsupported RWAV encoding: {encoding}")

        sound.channels.append(chan)

    return sound


# --------------------------------------------------------------------------- #
# RWAV building                                                                #
# --------------------------------------------------------------------------- #

def build_rwav(sound: RwavSound, encoded=None) -> bytes:
    """Build the RWAV.  ``encoded`` optionally gives each ADPCM channel's
    ``(coefs, data, first_header)`` when it was encoded beforehand."""
    channels = sound.channels
    num_channels = len(channels)
    num_samples = sound.num_samples
    encoding = sound.encoding

    # --- Encode / lay out per-channel sample data ---
    channel_blobs = []
    adpcm_meta = []  # (coefs, ps, yn1, yn2, lps, lyn1, lyn2)
    if encoding == ENC_ADPCM:
        for index, chan in enumerate(channels):
            if encoded is not None:
                coefs, blob, first_header = encoded[index]
            else:
                coefs = chan.coefs if any(chan.coefs) else compute_coefficients(chan.samples)
                blob, first_header = encode_dsp_adpcm(chan.samples, coefs)
            # The end address points at sample index ``num_samples``, so the
            # frame holding it must exist even when the count is a multiple of 14.
            frames_needed = num_samples // SAMPLES_PER_FRAME + 1
            if len(blob) < frames_needed * BYTES_PER_FRAME:
                blob += b"\x00" * (frames_needed * BYTES_PER_FRAME - len(blob))
            # Loop context: the predictor/scale byte of the loop frame and the two
            # reconstructed samples just before loop_start.  A sound that is not
            # looped, or loops from sample 0, restarts with the first frame's
            # header and zero history.
            lps, lyn1, lyn2 = first_header, 0, 0
            if sound.looped and 0 < sound.loop_start < num_samples:
                ls = sound.loop_start
                frame_byte = (ls // SAMPLES_PER_FRAME) * BYTES_PER_FRAME
                lps = blob[frame_byte] if frame_byte < len(blob) else first_header
                recon = decode_dsp_adpcm(blob, 0, ls, coefs, 0, 0)
                lyn1 = _clamp16(recon[ls - 1]) if ls >= 1 and ls - 1 < len(recon) else 0
                lyn2 = _clamp16(recon[ls - 2]) if ls >= 2 and ls - 2 < len(recon) else 0
            channel_blobs.append(blob)
            adpcm_meta.append((coefs, first_header, 0, 0, lps, lyn1, lyn2))
    elif encoding == ENC_PCM16:
        for chan in channels:
            channel_blobs.append(b"".join(struct.pack(">h", _clamp16(s)) for s in chan.samples))
    elif encoding == ENC_PCM8:
        for chan in channels:
            channel_blobs.append(bytes((_clamp16(s) >> 8) & 0xFF for s in chan.samples))
    else:
        raise ValueError(f"Unsupported encoding for build: {encoding}")

    # --- INFO layout (offsets relative to WaveInfo start) ---
    wave_info_size = 0x1C
    table_off = wave_info_size                       # 0x1C
    table_size = num_channels * 4
    channel_info_off = table_off + table_size
    channel_info_size = 0x1C
    adpcm_info_size = 0x30 if encoding == ENC_ADPCM else 0

    channel_info_offsets = []
    adpcm_info_offsets = []
    cursor = channel_info_off
    for _c in range(num_channels):
        channel_info_offsets.append(cursor)
        cursor += channel_info_size
    for _c in range(num_channels):
        adpcm_info_offsets.append(cursor if encoding == ENC_ADPCM else 0)
        cursor += adpcm_info_size

    info_content_size = cursor  # size of WaveInfo region (relative bytes)

    # INFO block = 8-byte header + info_content, then pad so DATA aligns to 0x20.
    info_block_unpadded = 8 + info_content_size
    info_off = 0x20
    data_off = _align(info_off + info_block_unpadded, 0x20)
    info_length = data_off - info_off
    wave_info_start = info_off + 8
    data_location = data_off - wave_info_start  # points to DATA block from WaveInfo

    # --- Channel sample offsets within DATA content ---
    channel_data_offsets = []
    off = 0
    for blob in channel_blobs:
        channel_data_offsets.append(off)
        off += len(blob)
    data_content = b"".join(channel_blobs)

    data_block_unpadded = 8 + len(data_content)
    data_length = _align(data_block_unpadded, 0x20)
    file_size = data_off + data_length

    # --- Assemble INFO ---
    info = bytearray(info_length)
    struct.pack_into(">4sI", info, 0, b"INFO", info_length)
    w = 8  # WaveInfo start within info bytearray
    nibbles = nibbles_from_samples(num_samples) if encoding == ENC_ADPCM else num_samples
    info[w + 0] = encoding
    info[w + 1] = 1 if sound.looped else 0
    info[w + 2] = num_channels
    info[w + 3] = 0
    struct.pack_into(">H", info, w + 4, sound.sample_rate & 0xFFFF)
    info[w + 6] = 0  # data location type: offset
    info[w + 7] = 0
    # loop_start is kept in samples; ADPCM stores it as a nibble address (and
    # stores the address of sample 0 when the sound does not loop).
    loop_sample = sound.loop_start if sound.looped else 0
    loop_field = nibbles_from_samples(loop_sample) if encoding == ENC_ADPCM else loop_sample
    struct.pack_into(">i", info, w + 8, loop_field)
    struct.pack_into(">i", info, w + 0x0C, nibbles)
    struct.pack_into(">I", info, w + 0x10, table_off)
    struct.pack_into(">I", info, w + 0x14, data_location)
    struct.pack_into(">I", info, w + 0x18, 0)

    for c in range(num_channels):
        struct.pack_into(">I", info, w + table_off + c * 4, channel_info_offsets[c])

    for c in range(num_channels):
        ci = w + channel_info_offsets[c]
        struct.pack_into(">i", info, ci + 0x00, channel_data_offsets[c])
        struct.pack_into(">i", info, ci + 0x04, adpcm_info_offsets[c] if encoding == ENC_ADPCM else 0)
        for vol_off in (0x08, 0x0C, 0x10, 0x14):
            struct.pack_into(">I", info, ci + vol_off, 0x01000000)  # 1.0 (8.24 fixed)
        struct.pack_into(">i", info, ci + 0x18, 0)

    if encoding == ENC_ADPCM:
        for c in range(num_channels):
            coefs, ps, yn1, yn2, lps, lyn1, lyn2 = adpcm_meta[c]
            ai = w + adpcm_info_offsets[c]
            for i in range(16):
                struct.pack_into(">h", info, ai + 2 * i, _clamp_short(coefs[i]))
            struct.pack_into(">H", info, ai + 0x20, 0)          # gain
            struct.pack_into(">h", info, ai + 0x22, ps)         # predictor/scale
            struct.pack_into(">h", info, ai + 0x24, yn1)
            struct.pack_into(">h", info, ai + 0x26, yn2)
            struct.pack_into(">h", info, ai + 0x28, lps)
            struct.pack_into(">h", info, ai + 0x2A, lyn1)
            struct.pack_into(">h", info, ai + 0x2C, lyn2)
            struct.pack_into(">h", info, ai + 0x2E, 0)          # pad

    # --- Assemble DATA ---
    data_block = bytearray(data_length)
    struct.pack_into(">4sI", data_block, 0, b"DATA", data_length)
    data_block[8:8 + len(data_content)] = data_content

    # --- Assemble RWAV header ---
    header = bytearray(0x20)
    struct.pack_into(">4sHHIHH", header, 0, b"RWAV", 0xFEFF, 0x0102, file_size, 0x20, 2)
    struct.pack_into(">IIII", header, 0x10, info_off, info_length, data_off, data_length)

    return bytes(header) + bytes(info) + bytes(data_block)


def reencode_rwav_adpcm(rwav_bytes: bytes) -> bytes:
    """Re-encode an RWAV to DSP-ADPCM in place, preserving loop info.

    Used by the HD "reduce" step: PCM sounds become ADPCM (smaller) while the
    ``looped`` flag, ``loop_start`` and the per-channel loop context are kept, so
    looping still works.  Returns the original bytes if it is already ADPCM.
    """
    sound = read_rwav(rwav_bytes)
    if sound.encoding == ENC_ADPCM:
        return rwav_bytes
    sound.encoding = ENC_ADPCM
    for chan in sound.channels:
        chan.coefs = [0] * 16  # force coefficient recompute
    return build_rwav(sound)


# --------------------------------------------------------------------------- #
# WAV I/O                                                                      #
# --------------------------------------------------------------------------- #

def _write_wav(sound: RwavSound, dst) -> None:
    num_channels = len(sound.channels)
    num_samples = sound.num_samples

    interleaved = array.array("h", bytes(2 * num_samples * num_channels))
    for index, chan in enumerate(sound.channels):
        samples = chan.samples
        if len(samples) != num_samples:
            samples = (list(samples) + [0] * num_samples)[:num_samples]
        try:
            column = array.array("h", samples)
        except OverflowError:
            column = array.array("h", [_clamp16(s) for s in samples])
        interleaved[index::num_channels] = column
    if sys.byteorder == "big":
        interleaved.byteswap()

    with wave.open(dst, "wb") as w:
        w.setnchannels(num_channels)
        w.setsampwidth(2)
        w.setframerate(sound.sample_rate)
        w.writeframes(interleaved.tobytes())


def rwav_bytes_to_wav(rwav_bytes: bytes, wav_path: str) -> None:
    _write_wav(read_rwav(rwav_bytes), wav_path)


def rwav_to_wav_bytes(rwav_bytes: bytes) -> bytes:
    """Decode an RWAV (bytes) to a 16-bit PCM WAV (bytes)."""
    buf = io.BytesIO()
    _write_wav(read_rwav(rwav_bytes), buf)
    return buf.getvalue()


def _read_wav(src):
    with wave.open(src, "rb") as w:
        num_channels = w.getnchannels()
        sample_width = w.getsampwidth()
        sample_rate = w.getframerate()
        num_samples = w.getnframes()
        raw = w.readframes(num_samples)

    if sample_width != 2:
        raise ValueError("Only 16-bit PCM WAV input is supported.")

    values = array.array("h")
    values.frombytes(raw[:num_samples * num_channels * 2])
    if sys.byteorder == "big":
        values.byteswap()
    channels = [ChannelData() for _ in range(num_channels)]
    for c in range(num_channels):
        channels[c].samples = values[c::num_channels].tolist()
    return sample_rate, num_samples, channels


def _build_from_wav(src, encoding: int, loop_start: int) -> bytes:
    sample_rate, num_samples, channels = _read_wav(src)
    sound = RwavSound(
        encoding=encoding,
        looped=1 if loop_start >= 0 else 0,
        sample_rate=sample_rate,
        loop_start=loop_start if loop_start >= 0 else 0,
        num_samples=num_samples,
        channels=channels,
    )
    return build_rwav(sound)


def wav_to_rwav_bytes(wav_path: str, encoding: int = ENC_ADPCM, loop_start: int = -1) -> bytes:
    return _build_from_wav(wav_path, encoding, loop_start)


def wav_bytes_to_rwav(wav_bytes: bytes, encoding: int = ENC_ADPCM, loop_start: int = -1) -> bytes:
    """Encode a WAV (bytes) into an RWAV (bytes)."""
    return _build_from_wav(io.BytesIO(wav_bytes), encoding, loop_start)


def wavs_to_rwavs(wav_list, progress=None):
    """Encode several WAVs (bytes) to ADPCM RWAVs with the same results as
    ``wav_bytes_to_rwav``, but much faster for many sounds.

    Returns one entry per WAV: the RWAV bytes, or the exception that WAV raised.
    ``progress(done, total)`` counts samples.
    """
    results = [None] * len(wav_list)
    sounds, jobs, owners = {}, [], []
    for index, wav_bytes in enumerate(wav_list):
        try:
            sample_rate, num_samples, channels = _read_wav(io.BytesIO(wav_bytes))
            sound = RwavSound(encoding=ENC_ADPCM, looped=0, sample_rate=sample_rate,
                              loop_start=0, num_samples=num_samples, channels=channels)
            coefs = [compute_coefficients(chan.samples) for chan in channels]
        except Exception as exc:
            results[index] = exc
            continue
        sounds[index] = (sound, coefs)
        for channel, chan in enumerate(channels):
            jobs.append((chan.samples, coefs[channel]))
            owners.append(index)

    encoded = {}
    for index, (blob, first_header) in zip(owners, encode_dsp_adpcm_many(jobs, progress)):
        encoded.setdefault(index, []).append((blob, first_header))
    for index, (sound, coefs) in sounds.items():
        try:
            results[index] = build_rwav(sound, encoded=[
                (coefs[channel], blob, first_header)
                for channel, (blob, first_header) in enumerate(encoded.get(index, []))])
        except Exception as exc:
            results[index] = exc
    return results


def wav_info(wav_bytes: bytes):
    """Return ``(sample_rate, channels, num_samples)`` for a WAV (bytes)."""
    sample_rate, num_samples, channels = _read_wav(io.BytesIO(wav_bytes))
    return sample_rate, len(channels), num_samples


def crop_wav_bytes(wav_bytes: bytes, start: int, length: int) -> bytes:
    """Return a WAV (bytes) containing only samples ``[start, start+length)``."""
    sample_rate, num_samples, channels = _read_wav(io.BytesIO(wav_bytes))
    start = max(0, min(start, num_samples))
    end = max(start, min(start + length, num_samples))
    for chan in channels:
        chan.samples = chan.samples[start:end]
    sound = RwavSound(
        encoding=ENC_PCM16,
        sample_rate=sample_rate,
        num_samples=end - start,
        channels=channels,
    )
    buf = io.BytesIO()
    _write_wav(sound, buf)
    return buf.getvalue()


def _pcm_wav_bytes(sample_rate, channels) -> bytes:
    """``channels`` (their samples as 16-bit values) as a WAV (bytes)."""
    sound = RwavSound(
        encoding=ENC_PCM16,
        sample_rate=sample_rate,
        num_samples=len(channels[0].samples) if channels else 0,
        channels=channels,
    )
    buf = io.BytesIO()
    _write_wav(sound, buf)
    return buf.getvalue()


def _resampled(samples, rate, target_rate):
    """``samples`` at ``target_rate`` instead of ``rate``, by linear interpolation."""
    if rate == target_rate or len(samples) < 2:
        return samples
    count = max(1, int(round(len(samples) * target_rate / rate)))
    step = rate / target_rate
    last = len(samples) - 1
    if _np is not None:
        positions = _np.minimum(_np.arange(count) * step, last)
        values = _np.interp(positions, _np.arange(len(samples)), _np.asarray(samples, dtype=_np.float64))
        return _np.rint(values).astype(_np.int64).tolist()
    result = []
    for index in range(count):
        position = min(index * step, last)
        low = int(position)
        high = min(low + 1, last)
        result.append(int(round(samples[low] + (samples[high] - samples[low]) * (position - low))))
    return result


# A part of what ``join_wav_bytes`` joins that is no sound but a fade: put in
# the place of its WAV.
FADE = "fade"
# The sample rate of a sound that is made of nothing but silence.
SILENCE_SAMPLE_RATE = 32000


def fade_plan(entries):
    """What the fades among sounds that play one after another come to.

    ``entries`` holds, in their order, the length of each sound and, for each
    fade, a pair ``(before, after)``: how far it reaches into the sound ahead
    of it and into the sound after it (all in one unit).  Between two sounds
    the two together are how long the fade is: for that long the first fades
    out while the second fades in, and for that long they overlap.  A sound
    neither fades nor overlaps for longer than it is, so a fade longer than
    the shorter of the two has all of that one inside it, while the longer
    one goes on fading for as long as the fade is.  Ahead of the first sound
    only ``after`` counts: for that long it fades in; after the last sound
    only ``before``: for that long it fades out.  Fades next to each other
    add up.

    Returns ``(fade in, joins, fade out)``, ``joins`` holding for each sound
    and the next ``(how long they overlap, for how long the first fades out,
    for how long the second fades in)``.
    """
    lengths = [entry for entry in entries if not isinstance(entry, tuple)]
    if not lengths:
        return 0, [], 0
    before = [0] * (len(lengths) + 1)       # of the fades ahead of each sound, and after the last one
    after = [0] * (len(lengths) + 1)
    sounds = 0
    for entry in entries:
        if isinstance(entry, tuple):
            before[sounds] += max(0, entry[0])
            after[sounds] += max(0, entry[1])
        else:
            sounds += 1
    joins = []
    for index in range(1, len(lengths)):
        fade = before[index] + after[index]
        falling, rising = min(fade, lengths[index - 1]), min(fade, lengths[index])
        joins.append((min(falling, rising), falling, rising))
    return min(after[0], lengths[0]), joins, min(before[-1], lengths[-1])


def _crossfaded(pieces, fade_in, joins, fade_out):
    """The samples of ``pieces`` one after another, as ``fade_plan`` tells (in
    samples): the first one fading in, each overlapping the next and the last
    one fading out.  Where two overlap, one fades out as the other fades in.
    A piece shorter than its two fades together is still fading in when it
    starts to fade out."""
    if not (fade_in or fade_out or any(any(join) for join in joins)):
        return [sample for piece in pieces for sample in piece]
    total = sum(len(piece) for piece in pieces) - sum(overlap for overlap, _falling, _rising in joins)
    mixed = _np.zeros(total) if _np is not None else [0.0] * total
    position = 0
    for index, piece in enumerate(pieces):
        rising = joins[index - 1][2] if index else fade_in
        overlap, falling, _rising = joins[index] if index < len(joins) else (0, fade_out, 0)
        count = len(piece)
        if _np is not None:
            values = _np.array(piece, dtype=_np.float64)
            if rising:
                values[:rising] *= _np.arange(1, rising + 1) / (rising + 1)
            if falling:
                values[count - falling:] *= 1 - _np.arange(1, falling + 1) / (falling + 1)
            mixed[position:position + count] += values
        else:
            for offset, value in enumerate(piece):
                if offset < rising:
                    value *= (offset + 1) / (rising + 1)
                if offset >= count - falling:
                    value *= 1 - (offset - (count - falling) + 1) / (falling + 1)
                mixed[position + offset] += value
        position += count - overlap
    if _np is not None:
        return _np.clip(_np.rint(mixed), -32768, 32767).astype(_np.int64).tolist()
    return [_clamp16(int(round(value))) for value in mixed]


def join_wav_bytes(parts) -> bytes:
    """Return a WAV (bytes) that plays ``parts`` one after another.

    ``parts`` is ``[(wav_bytes, start, length)]``: the samples ``[start,
    start+length)`` of each WAV are used.  A part whose WAV is ``None`` is
    silence, ``length`` seconds of it.  The result has the highest sample rate
    and the most channels found among the parts, so none of them loses
    anything: a part with a lower rate is resampled and one with fewer
    channels has its last channel repeated.

    A part ``(FADE, before, after)`` is no sound: it makes the sounds on
    either side of it fade, reaching that many seconds into the one ahead of
    it and into the one after it (see ``fade_plan``).  Two sounds with a fade
    between them overlap for as long as it reaches both ways together (never
    for longer than the shorter of them is), which makes the result that much
    shorter.
    """
    sounds = []     # (sample rate, the samples of each channel); (None, seconds) for silence; (FADE, (before, after))
    for wav_bytes, start, length in parts:
        if wav_bytes is FADE:
            sounds.append((FADE, (max(0.0, float(start)), max(0.0, float(length)))))
            continue
        if wav_bytes is None:
            sounds.append((None, max(0.0, float(length))))
            continue
        sample_rate, num_samples, channels = _read_wav(io.BytesIO(wav_bytes))
        start = max(0, min(start, num_samples))
        end = max(start, min(start + length, num_samples))
        if channels:
            sounds.append((sample_rate, [chan.samples[start:end] for chan in channels]))
    if not any(kind is not FADE for kind, _what in sounds):
        raise ValueError("There is nothing to join.")

    heard = [(sample_rate, channels) for sample_rate, channels in sounds if isinstance(sample_rate, int)]
    rate = max((sample_rate for sample_rate, _channels in heard), default=SILENCE_SAMPLE_RATE)
    count = max((len(channels) for _rate, channels in heard), default=1)
    pieces = []     # the samples of each channel of each sound, at ``rate``
    entries = []    # for ``fade_plan``, in samples
    for sample_rate, channels in sounds:
        if sample_rate is FADE:
            entries.append((channels[0] * rate, channels[1] * rate))
            continue
        if sample_rate is None:
            pieces.append([[0] * int(round(channels * rate))] * count)
        else:
            pieces.append([_resampled(channels[min(index, len(channels) - 1)], sample_rate, rate)
                           for index in range(count)])
        entries.append(len(pieces[-1][0]))
    fade_in, joins, fade_out = fade_plan(entries)
    # Whole samples, rounded down (a hair is added for seconds that are not exact).
    whole = lambda samples: int(samples + 1e-6)

    joined = [ChannelData() for _ in range(count)]
    for index, chan in enumerate(joined):
        chan.samples = _crossfaded([piece[index] for piece in pieces],
                                   whole(fade_in), [tuple(whole(part) for part in join) for join in joins],
                                   whole(fade_out))
    return _pcm_wav_bytes(rate, joined)


# What "Muffle" lets through: a sound heard under water has little left above
# a few hundred hertz.  That is all of the effect; with less of it more is let
# through, up to ``MUFFLE_OPEN_HZ`` where hardly anything is taken away.
MUFFLE_CUTOFF_HZ = 600.0
MUFFLE_OPEN_HZ = 12000.0
# Taking the high tones away makes a sound quieter, so it is turned up again:
# never by more than this, and never past full scale.
MUFFLE_MAX_GAIN = 16.0


def muffle_cutoff_hz(amount: float) -> float:
    """The frequency above which "Muffle" takes the sound away, for an
    ``amount`` of it from 0 (hardly any) to 1 (all of it)."""
    amount = max(0.0, min(float(amount), 1.0))
    return MUFFLE_CUTOFF_HZ * (MUFFLE_OPEN_HZ / MUFFLE_CUTOFF_HZ) ** (1.0 - amount)


def _low_passed(samples, rate, cutoff=MUFFLE_CUTOFF_HZ):
    """``samples`` through a steep low-pass filter (fourth-order Butterworth
    response at ``cutoff`` hertz).

    Returns ``(filtered samples as floats, loudness before, loudness after)``.
    The loudness is the sound's energy weighted the way the ear hears (the A
    curve); it is ``None`` without numpy.
    """
    count = len(samples)
    if _np is not None:
        if count < 2:
            return _np.asarray(samples, dtype=_np.float64), 0.0, 0.0
        # In the frequency domain: quick for any length, and nothing is delayed.
        # The zeros after the sound keep its end from wrapping round to its start.
        size = 1 << (count + int(rate * 0.05)).bit_length()
        spectrum = _np.fft.rfft(_np.asarray(samples, dtype=_np.float64), size)
        frequencies = _np.fft.rfftfreq(size, 1.0 / rate)
        squared = frequencies ** 2
        heard = (squared ** 2 / ((squared + 20.6 ** 2) * _np.sqrt((squared + 107.7 ** 2) * (squared + 737.9 ** 2))
                                 * (squared + 12194.0 ** 2))) ** 2
        before = float((_np.abs(spectrum) ** 2 * heard).sum())
        spectrum /= _np.sqrt(1.0 + (frequencies / cutoff) ** 8)
        after = float((_np.abs(spectrum) ** 2 * heard).sum())
        return _np.fft.irfft(spectrum, size)[:count], before, after

    # Without numpy: the same response from two second-order sections.
    values = [float(sample) for sample in samples]
    omega = 2.0 * math.pi * min(cutoff, rate * 0.45) / rate
    for q in (0.54119610, 1.30656296):
        alpha = math.sin(omega) / (2.0 * q)
        a0 = 1.0 + alpha
        b1 = (1.0 - math.cos(omega)) / a0
        b0 = b2 = b1 / 2.0
        a1 = -2.0 * math.cos(omega) / a0
        a2 = (1.0 - alpha) / a0
        x1 = x2 = y1 = y2 = 0.0
        for index, x in enumerate(values):
            y = b0 * x + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
            x2, x1, y2, y1 = x1, x, y1, y
            values[index] = y
    return values, None, None


def muffle_wav_bytes(wav_bytes: bytes, amount: float = 1.0) -> bytes:
    """Return the WAV (bytes) sounding as if heard under water: only its low
    frequencies are left.  Its length, sample rate and channels stay as they are.

    ``amount`` is how much of the effect there is, from 0 (hardly any) to 1
    (all of it): see ``muffle_cutoff_hz``.

    The result is turned up to be as loud as the sound was (as the ear hears
    it), as far as that goes without clipping; all channels by the same amount.
    Without numpy it is turned up to the peak the sound had.
    """
    sample_rate, num_samples, channels = _read_wav(io.BytesIO(wav_bytes))
    cutoff = muffle_cutoff_hz(amount)
    filtered = [_low_passed(chan.samples, sample_rate, cutoff) for chan in channels]

    peak = max((float(abs(values).max()) if _np is not None else max(map(abs, values)))
               for values, _before, _after in filtered if len(values)) if num_samples else 0.0
    if _np is not None:
        before = sum(before for _values, before, _after in filtered)
        after = sum(after for _values, _before, after in filtered)
        gain = math.sqrt(before / after) if after > 0 else 1.0
    else:
        gain = max(abs(sample) for chan in channels for sample in chan.samples) / peak if peak else 1.0
    gain = max(1.0, min(gain, MUFFLE_MAX_GAIN, 32767.0 / peak if peak else 1.0))

    for chan, (values, _before, _after) in zip(channels, filtered):
        if _np is not None:
            chan.samples = _np.clip(_np.rint(values * gain), -32768, 32767).astype(_np.int64).tolist()
        else:
            chan.samples = [_clamp16(int(round(value * gain))) for value in values]
    return _pcm_wav_bytes(sample_rate, channels)


# "Echo" repeats the sound, each time this much later and quieter than before.
ECHO_DELAY_SECONDS = 0.25
# How loud a repeat is compared with the one before it, with all of the effect.
ECHO_MAX_LEVEL = 0.6
# The repeats end once they would be quieter than this, compared with the sound.
ECHO_FLOOR = 0.02


def echo_repeats(amount: float):
    """``(level, count)`` for an ``amount`` of "Echo" from 0 (none) to 1 (all of
    it): how loud each repeat is compared with the one before it, and how many
    repeats there are.  More of it is both louder and longer."""
    level = ECHO_MAX_LEVEL * max(0.0, min(float(amount), 1.0))
    if level <= 0:
        return 0.0, 0
    count = 1
    while level ** (count + 1) >= ECHO_FLOOR:
        count += 1
    return level, count


def echo_tail_seconds(amount: float) -> float:
    """How much longer "Echo" makes a sound: its repeats go on past its end."""
    return echo_repeats(amount)[1] * ECHO_DELAY_SECONDS


def echo_wav_bytes(wav_bytes: bytes, amount: float = 0.5) -> bytes:
    """Return the WAV (bytes) with an echo: the sound again and again, later and
    quieter each time (see ``echo_repeats``).  The result is longer than the
    sound by ``echo_tail_seconds``; its sample rate and channels stay.

    Where the sound and its repeats together would go past full scale, the
    whole result is turned down instead of clipped; all channels alike.
    """
    sample_rate, num_samples, channels = _read_wav(io.BytesIO(wav_bytes))
    level, count = echo_repeats(amount)
    if not num_samples or not count:
        return wav_bytes
    delay = max(1, int(round(ECHO_DELAY_SECONDS * sample_rate)))
    total = num_samples + count * delay

    mixed = []
    for chan in channels:
        if _np is not None:
            sound = _np.asarray(chan.samples, dtype=_np.float64)
            values = _np.zeros(total)
            for repeat in range(count + 1):
                values[repeat * delay:repeat * delay + num_samples] += sound * level ** repeat
        else:
            values = [0.0] * total
            for repeat in range(count + 1):
                factor = level ** repeat
                for index, sample in enumerate(chan.samples, repeat * delay):
                    values[index] += sample * factor
        mixed.append(values)

    peak = max((float(_np.abs(values).max()) if _np is not None else max(map(abs, values))) for values in mixed)
    scale = min(1.0, 32767.0 / peak) if peak else 1.0
    for chan, values in zip(channels, mixed):
        if _np is not None:
            chan.samples = _np.clip(_np.rint(values * scale), -32768, 32767).astype(_np.int64).tolist()
        else:
            chan.samples = [_clamp16(int(round(value * scale))) for value in values]
    return _pcm_wav_bytes(sample_rate, channels)


# How loud a sound is made compared with another one (see
# ``match_level_wav_bytes``): left as it is, as loud on average, or with the
# same peak.
LEVEL_NORMAL = "normal"
LEVEL_AVERAGE = "average"
LEVEL_PEAK = "peak"
LEVELS = (LEVEL_NORMAL, LEVEL_AVERAGE, LEVEL_PEAK)
# A sound may have to be turned up further than its peaks have room for before
# it is as loud on average as another.  Those peaks are then held under full
# scale by a limiter: the volume comes down ahead of each of them, over this
# long, stays down while there are more of them and comes up again as slowly.
# That leaves the wave of the sound as it is, where clipping it would crackle.
LIMITER_SECONDS = 0.02
# It is not turned up by more than this past where its highest peak is at full
# scale (24 dB): beyond that little is left of how the sound rises and falls.
LIMITER_MAX_DRIVE = 16.0
# How close to the level that is wanted is close enough (0.1 dB), and how many
# times at most a volume is tried to get there.
LEVEL_TOLERANCE = 0.9886
LEVEL_STEPS = 24


def _levels(channels):
    """``(average, peak)`` of ``channels`` (the samples of each, as whole
    numbers): the root of the mean of their squares and the largest of them,
    whichever way it points.  ``(0.0, 0)`` when there are none."""
    squares = count = peak = 0
    for samples in channels:
        if not len(samples):
            continue
        # Whole numbers, so the result is the same with numpy and without it.
        if _np is not None:
            values = _np.asarray(samples, dtype=_np.int64)
            squares += int(_np.dot(values, values))
            peak = max(peak, int(_np.abs(values).max()))
        else:
            squares += sum(sample * sample for sample in samples)
            peak = max(peak, max(map(abs, samples)))
        count += len(samples)
    return (math.sqrt(squares / count) if count else 0.0), peak


def wav_levels(wav_bytes: bytes):
    """How loud a WAV (bytes) is: ``(average, peak)`` of its samples as 16-bit
    values, all of its channels together.  The average is the root of the mean
    of their squares (RMS), which is what an average level in decibels is taken
    of; the peak is the largest of them, whichever way it points.  A sound
    without samples has ``(0.0, 0)``."""
    _sample_rate, _num_samples, channels = _read_wav(io.BytesIO(wav_bytes))
    return _levels([chan.samples for chan in channels])


def _peaks_ahead(channels, window):
    """For each sample of ``channels`` (the samples of each), the largest
    magnitude among it and the ``window`` samples after it, in any channel:
    what a limiter has to have made room for by then."""
    count = len(channels[0])
    size = window + 1
    if _np is not None:
        # The largest of each ``size`` samples in a row, from two passes over blocks
        # of that many: the largest from a sample to the end of its block, and from
        # the start of the block the last of them is in up to that one.
        padded = _np.zeros(-(-(count + window) // size) * size)
        for samples in channels:
            _np.maximum(padded[:count], _np.abs(_np.asarray(samples, dtype=_np.float64)), out=padded[:count])
        blocks = padded.reshape(-1, size)
        to_here = _np.maximum.accumulate(blocks, axis=1).ravel()
        from_here = _np.maximum.accumulate(blocks[:, ::-1], axis=1)[:, ::-1].ravel()
        return _np.maximum(from_here[:count], to_here[window:window + count])
    loudest = [float(max(abs(samples[index]) for samples in channels)) for index in range(count)]
    ahead = [0.0] * count
    waiting = []        # the samples that may still be the largest one: later ones first, each larger than the next
    first = 0           # where in ``waiting`` those that are near enough begin
    for index in range(count - 1, -1, -1):
        while len(waiting) > first and loudest[waiting[-1]] <= loudest[index]:
            waiting.pop()
        waiting.append(index)
        if waiting[first] > index + window:
            first += 1
        ahead[index] = loudest[waiting[first]]
    return ahead


def _limited(channels, ahead, window, gain):
    """``channels`` (the samples of each) turned up by ``gain``, their peaks
    held under full scale: the volume is, at each sample, the mean of what
    the peaks from ``window`` samples before it to ``window`` after it leave
    room for (``ahead`` is ``_peaks_ahead`` of them).  Returns the samples of
    each channel as 16-bit values."""
    count = len(ahead)
    if _np is not None:
        with _np.errstate(divide="ignore"):
            room = _np.minimum(1.0, 32767.0 / (ahead * gain))
        total = _np.cumsum(_np.concatenate((_np.ones(window), room)))
        before = _np.concatenate(([0.0], total[:count - 1]))
        volume = (total[window:] - before) / (window + 1) * gain
        return [_np.clip(_np.rint(_np.asarray(samples, dtype=_np.float64) * volume), -32768, 32767).astype(_np.int64)
                for samples in channels]
    total = []
    running = 0.0
    for part in [1.0] * window + [min(1.0, 32767.0 / (peak * gain)) if peak else 1.0 for peak in ahead]:
        running += part
        total.append(running)
    volume = [(total[index + window] - (total[index - 1] if index else 0.0)) / (window + 1) * gain
              for index in range(count)]
    return [[_clamp16(int(round(sample * volume[index]))) for index, sample in enumerate(samples)]
            for samples in channels]


def match_level_wav_bytes(wav_bytes: bytes, reference_wav_bytes: bytes, level: str = LEVEL_AVERAGE) -> bytes:
    """Return the WAV (bytes) turned up or down to be as loud as
    ``reference_wav_bytes``: on average (``LEVEL_AVERAGE``) or at its peak
    (``LEVEL_PEAK``); see ``wav_levels``.  All channels are turned by the same
    amount; its length, sample rate and channels stay as they are.

    A sound that has to be turned up further than its peaks have room for, to
    be as loud on average, is turned up all the same and its peaks are held
    under full scale by a limiter (see ``LIMITER_SECONDS``), which makes it
    more even: it is turned up until its average is that of the reference, or
    as far as ``LIMITER_MAX_DRIVE`` lets it be.

    The sound is returned as it is with ``LEVEL_NORMAL``, and when it or the
    reference is silent.
    """
    if level not in (LEVEL_AVERAGE, LEVEL_PEAK):
        return wav_bytes
    which = 1 if level == LEVEL_PEAK else 0
    wanted = wav_levels(reference_wav_bytes)[which]
    sample_rate, _num_samples, channels = _read_wav(io.BytesIO(wav_bytes))
    sounds = [chan.samples for chan in channels]
    levels = _levels(sounds)
    if not wanted or not levels[which]:
        return wav_bytes
    gain = wanted / levels[which]
    room = 32767.0 / levels[1]      # how far it can be turned up before its highest peak is at full scale

    if level == LEVEL_AVERAGE and gain > max(1.0, room):
        window = max(1, int(round(LIMITER_SECONDS * sample_rate)))
        ahead = _peaks_ahead(sounds, window)
        # The limiter takes some of the loudness away again, so it has to be turned up
        # more than that; the more, the louder.  The volume that gets the average
        # there is looked for between this one, which is too little, and the most
        # there may be, which is tried first: it may not be enough.
        high = room * LIMITER_MAX_DRIVE
        low = min(gain, high)
        gain = high
        for _step in range(LEVEL_STEPS):
            limited = _limited(sounds, ahead, window, gain)
            average = _levels(limited)[0]
            if wanted * LEVEL_TOLERANCE <= average <= wanted / LEVEL_TOLERANCE or (gain == high and average < wanted):
                break
            if average < wanted:
                low = gain
            else:
                high = gain
            gain = math.sqrt(low * high)
        for chan, values in zip(channels, limited):
            chan.samples = values.tolist() if _np is not None else values
        return _pcm_wav_bytes(sample_rate, channels)

    if gain > 1:
        gain = max(1.0, min(gain, room))
    if gain == 1:
        return wav_bytes
    for chan in channels:
        if _np is not None:
            values = _np.asarray(chan.samples, dtype=_np.float64) * gain
            chan.samples = _np.clip(_np.rint(values), -32768, 32767).astype(_np.int64).tolist()
        else:
            chan.samples = [_clamp16(int(round(sample * gain))) for sample in chan.samples]
    return _pcm_wav_bytes(sample_rate, channels)


# --------------------------------------------------------------------------- #
# CLI                                                                          #
# --------------------------------------------------------------------------- #

def main(argv):
    parser = argparse.ArgumentParser(description="Convert between RWAV and WAV.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_dec = sub.add_parser("decode", help="RWAV -> WAV")
    p_dec.add_argument("input")
    p_dec.add_argument("output")

    p_enc = sub.add_parser("encode", help="WAV -> RWAV")
    p_enc.add_argument("input")
    p_enc.add_argument("output")
    p_enc.add_argument("--pcm16", action="store_true", help="Store lossless PCM16 instead of ADPCM")
    p_enc.add_argument("--loop", type=int, default=-1, help="Loop start sample (enables looping)")

    args = parser.parse_args(argv)

    if args.command == "decode":
        with open(args.input, "rb") as f:
            rwav_bytes_to_wav(f.read(), args.output)
        print(f"Decoded {args.input} -> {args.output}")
    elif args.command == "encode":
        encoding = ENC_PCM16 if args.pcm16 else ENC_ADPCM
        out = wav_to_rwav_bytes(args.input, encoding=encoding, loop_start=args.loop)
        with open(args.output, "wb") as f:
            f.write(out)
        print(f"Encoded {args.input} -> {args.output} ({len(out)} bytes)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
