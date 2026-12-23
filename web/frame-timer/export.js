'use strict';
// Stopwatch overlay and frame-exact export. Needs Mediabunny and Timing.
const Exporter = {
  POSITIONS: { bl: 'Bottom left', bc: 'Bottom centre', br: 'Bottom right', ml: 'Middle left', mr: 'Middle right', tl: 'Top left', tc: 'Top centre', tr: 'Top right' },

  // watch: {a, b, rate, pos, bands}. bands is a Timing.SHIFT mode, or false for a plain clock.
  // Holds 0 before the first mark and the final time after the second.
  drawWatch(g, x, y, w, h, ts, i, watch) {
    const a = Math.min(watch.a, watch.b), b = Math.max(watch.a, watch.b);
    const size = Math.min(w, h) * 0.075, pad = size * 0.35, margin = size * 0.6;
    const elapsed = Timing.elapsed(ts, a, b, i, watch.rate), text = Timing.clock(elapsed);
    const running = i >= a && i < b;
    const colour = i < a ? '#fff' : watch.bands ? Timing.BANDS[Timing.bandIndex(elapsed, watch.bands)][3] : running ? '#5cc8f2' : '#fff';
    g.save();
    g.font = `600 ${size}px Bahnschrift, "DIN Alternate", "Segoe UI", sans-serif`;
    g.textAlign = 'center'; g.textBaseline = 'middle';
    // Fixed-width digit cells stop the text from shaking as it counts.
    const digit = Math.max(...[...'0123456789'].map(c => g.measureText(c).width));
    const cells = [...text].map(c => /\d/.test(c) ? digit : g.measureText(c).width);
    const bw = cells.reduce((p, c) => p + c, 0) + pad * 2, bh = size * 1.35;
    const [v, u] = watch.pos;
    let left = x + (u === 'l' ? margin : u === 'r' ? w - bw - margin : (w - bw) / 2);
    const top = y + (v === 't' ? margin : v === 'b' ? h - bh - margin : (h - bh) / 2);
    g.fillStyle = 'rgba(12,13,14,.78)';
    g.beginPath(); g.roundRect(left, top, bw, bh, size * 0.16); g.fill();
    // An outline marks the final time.
    if (i >= b) { g.strokeStyle = colour; g.lineWidth = size * 0.07; g.stroke(); }
    g.fillStyle = colour;
    left += pad;
    [...text].forEach((c, n) => { g.fillText(c, left + cells[n] / 2, top + bh * 0.54); left += cells[n]; });
    g.restore();
  },

  // First encoder this computer has for the size and rate, H.264 preferred.
  async pickEncoder(width, height, framerate, bitrate) {
    const mb = Math.ceil(width / 16) * Math.ceil(height / 16);
    // [level, most macroblocks per frame, most macroblocks per second]
    const level = [[40, 8192, 245760], [42, 8704, 522240], [51, 36864, 983040], [52, 36864, 2073600], [62, 139264, 16711680]]
      .find(l => mb <= l[1] && mb * framerate <= l[2]);
    const tries = [];
    if (level) tries.push(['avc', `avc1.6400${level[0].toString(16)}`]);
    tries.push(['hevc', 'hvc1.1.6.L186.B0'], ['av1', 'av01.0.16M.08'], ['vp9', 'vp09.00.62.08']);
    for (const [codec, full] of tries) {
      const r = await VideoEncoder.isConfigSupported({ codec: full, width, height, framerate, bitrate }).catch(() => null);
      if (r?.supported) return { codec, full };
    }
    throw Error('This browser has no video encoder for this size and frame rate.');
  },

  // Re-encodes frames s..e with their original timestamps and copies the audio.
  // Throws if even one frame is missing from the result.
  async run({ input, ts, w, h, s, e, watch, target, signal, progress }) {
    const M = Mediabunny, W = w - w % 2, H = h - h % 2;
    const track = await input.getPrimaryVideoTrack();
    const fps = Timing.fps(ts) || 30, total = e - s + 1;
    const gap = i => i + 1 < ts.length ? ts[i + 1] - ts[i] : 1 / fps;
    const t0 = ts[s], end = ts[e] + gap(e);

    const { averageBitrate } = await track.computePacketStats(500);
    // Generous on purpose: the picture is being compressed a second time.
    const bitrate = Math.round(Math.min(Math.max(averageBitrate * 2, W * H * fps * 0.15), 2e8));
    const enc = await Exporter.pickEncoder(W, H, Math.ceil(fps), bitrate);

    const canvas = new OffscreenCanvas(W, H), g = canvas.getContext('2d', { alpha: false });
    const output = new M.Output({ format: new M.Mp4OutputFormat(), target });
    let encoded = 0, samples = null;
    const video = new M.CanvasSource(canvas, {
      codec: enc.codec, fullCodecString: enc.full, bitrate, keyFrameInterval: 1, latencyMode: 'quality',
      onEncoderConfig: c => { c.framerate = fps; },
      onEncodedPacket: () => { encoded++; },
    });
    output.addVideoTrack(video);

    const audio = [], skipped = [];
    for (const t of await input.getAudioTracks()) {
      const codec = await t.getCodec(), decoderConfig = await t.getDecoderConfig();
      if (!codec || !decoderConfig || !output.format.getSupportedAudioCodecs().includes(codec)) { skipped.push(codec || 'unknown'); continue; }
      const sink = new M.EncodedPacketSink(t), source = new M.EncodedAudioPacketSource(codec);
      let p = await sink.getPacket(t0) ?? await sink.getFirstPacket();
      while (p && p.timestamp < t0 - 1e-6) p = await sink.getNextPacket(p);
      output.addAudioTrack(source);
      audio.push({ sink, source, p, meta: { decoderConfig } });
    }
    const pushAudio = async until => {
      for (const a of audio) {
        while (a.p && a.p.timestamp < until) {
          await a.source.add(a.p.clone({ timestamp: Math.max(0, a.p.timestamp - t0) }), a.meta);
          a.p = await a.sink.getNextPacket(a.p);
        }
      }
    };

    try {
      await output.start();
      samples = new M.VideoSampleSink(track).samples(t0, end);
      let next = s;
      for await (const sample of samples) {
        const k = Timing.indexAt(ts, sample.timestamp - ts[0]);
        if (signal.aborted) { sample.close(); throw new DOMException('Cancelled', 'AbortError'); }
        if (k < s || k > e) { sample.close(); continue; }
        if (k !== next) { sample.close(); throw Error(`Frame ${next + 1} could not be decoded, so the export was stopped.`); }
        sample.draw(g, 0, 0, w, h);
        sample.close();
        if (watch) Exporter.drawWatch(g, 0, 0, W, H, ts, k, watch);
        await pushAudio(ts[k] + gap(k));
        await video.add(ts[k] - t0, gap(k));
        progress(++next - s, total);
      }
      video.close(); for (const a of audio) a.source.close();
      await output.finalize();
      if (encoded !== total) throw Error(`The encoder returned ${encoded} of ${total} frames, so the export was discarded.`);
      return { codec: enc.codec, skipped };
    } catch (err) {
      await samples?.return().catch(() => {});
      await output.cancel().catch(() => {});
      throw err;
    }
  },
};
