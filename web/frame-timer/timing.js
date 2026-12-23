'use strict';
// Pure timing maths, shared by the page and timing.test.js.
const Timing = {
  // Rough reaction bands for enemy visible to enemy dead, see the guide in index.html.
  // [upper limit in ms, name, what it means, colour]
  BANDS: [
    [150, 'Not a reaction', 'Prefire, guess or outside info', '#b18cff'],
    [200, 'Barely human', 'At the limit of human reaction', '#ff6b6b'],
    [275, 'Extremely fast', 'Highlight-clip kill', '#ff9f4a'],
    [375, 'Fast', 'Crosshair already placed well', '#f2d14b'],
    [525, 'Typical', 'See, adjust, shoot', '#63c98a'],
    [700, 'Slow', 'Surprised, or a big aim correction', '#6f9fd8'],
  ],
  // How far the limits move, in ms, for what the clip shows. All assume 35 ms ping.
  // kill:  reaction + your ping, because the server confirms the kill.
  // held:  the enemy swung and killed you. Their swing and their shot reach you
  //        equally late, so the delay cancels: 35 less than a kill.
  // swung: you swung and died. They see you about 71 ms late (Riot's figure at
  //        144 fps) and their shot takes about 35 ms to reach you: 105 in all.
  SHIFT: { kill: 0, held: -35, swung: 70 },
  bandsFor(mode) {
    return Timing.BANDS.map(([limit, ...rest]) => [limit + Timing.SHIFT[mode], ...rest]);
  },
  // Rounded as displayed, so 150.0 ms never lands in the band below it.
  bandIndex(seconds, mode = 'kill') {
    const ms = Math.round(Math.abs(seconds) * 1e4) / 10, n = Timing.bandsFor(mode).findIndex(b => ms < b[0]);
    return n < 0 ? Timing.BANDS.length - 1 : n;
  },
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
