'use strict';
// Pure timing maths, shared by the page and timing.test.js.
const Timing = {
  // Average rate. Containers such as WebM round each timestamp to 1 ms, so a
  // single frame interval is not a reliable rate, but the average is.
  fps(ts) {
    return ts.length > 1 ? (ts.length - 1) / (ts[ts.length - 1] - ts[0]) : 0;
  },
  isVariable(ts) {
    if (ts.length < 3) return false;
    const mean = 1 / Timing.fps(ts);
    let odd = 0;
    // 1.1 ms slack ignores millisecond rounding.
    for (let i = 1; i < ts.length; i++) if (Math.abs(ts[i] - ts[i - 1] - mean) > mean * 0.2 + 0.0011) odd++;
    return odd / (ts.length - 1) > 0.01;
  },
  // Real-world seconds since the first frame. With a capture rate set, the
  // file's own timestamps are ignored and frames are counted instead.
  time(ts, i, rate) {
    return rate ? i / rate : ts[i] - ts[0];
  },
  // An event first visible in frame i happened after frame i-1 was taken, so
  // the error between two events is at most one frame gap either way.
  measure(ts, a, b, rate) {
    const gap = i => {
      if (rate) return 1 / rate;
      if (ts.length < 2) return 0;
      return i > 0 ? ts[i] - ts[i - 1] : ts[1] - ts[0];
    };
    return {
      seconds: Timing.time(ts, b, rate) - Timing.time(ts, a, rate),
      frames: b - a,
      error: Math.max(gap(a), gap(b)),
    };
  },
  // Last frame starting at or before t seconds after the first frame.
  indexAt(ts, t, rate) {
    if (rate) return Math.max(0, Math.min(ts.length - 1, Math.floor(t * rate + 1e-6)));
    let lo = 0, hi = ts.length - 1;
    while (lo < hi) {
      const mid = (lo + hi + 1) >> 1;
      if (ts[mid] - ts[0] <= t + 1e-6) lo = mid; else hi = mid - 1;
    }
    return lo;
  },
  // Stopwatch reading at frame i for a run from frame a to frame b.
  elapsed(ts, a, b, i, rate) {
    return Timing.time(ts, Math.min(Math.max(i, a), b), rate) - Timing.time(ts, a, rate);
  },
  clock(s) {
    const ms = Math.round(s * 1000), m = Math.floor(ms / 60000);
    const sec = (ms % 60000 / 1000).toFixed(3);
    return m ? `${m}:${sec.padStart(6, '0')}` : sec;
  },
};
if (typeof module === 'object') module.exports = Timing;
