# frame-timer

Measure the time between two moments in a high-frame-rate video. Open a clip, step to the start
frame, mark it, step to the end frame, mark it, and read the time in milliseconds.

## Run it

Use it at <https://pollie80.github.io/helpful-apps/frame-timer/>, or open `index.html` in a current version of Chrome or Edge. There is nothing to install, and the
video is never uploaded.

## Use it

1. Drop in an MP4, MOV, WebM or MKV.
2. Find the start moment and press `A`. Find the end moment and press `B`.
3. Read the time, its error margin and the frame count. Save it to keep a list and copy it as CSV.

| Key | Does |
| --- | --- |
| Left / Right | Step 1 frame (with Shift, 10 frames) |
| Space | Play or pause, from real time down to 1/100 speed |
| Home / End | First or last frame |
| A / B | Mark start or end |
| I / O | Set the trim start or end |

Scroll to zoom the picture, drag to move it, double-click to reset.

**Reaction guide** opens reference reaction times and Valorant server figures next to your result.

## Trim and stopwatch

**Export MP4** saves the trimmed part, or the whole video if no trim is set. With both
marks set, it burns in a clock that starts at mark A and stops at mark B; untick **Stopwatch** to
leave it out. The clock follows **Recorded at** if that is set. Its colour
shows the reaction band the time falls in, as explained in the guide; untick **Colour by reaction
speed** for a plain clock.

- Every frame is kept with its original timing. The frame count is checked, and the export is
  discarded if any frame is missing.
- The video is re-encoded so that cuts land on the exact frame. Audio is copied unchanged.
- **What happened** shifts the reaction bands, because network delay adds to your own kills, mostly
  cancels when an enemy swings you, and counts both ways when you swing them.

## Accuracy

- Times come from the timestamp of each frame in the file, so variable-frame-rate clips work.
- The error is one frame gap either way: 4.2 ms at 240 fps, 8.3 ms at 120 fps.
- Some phones save slow motion as an ordinary 30 fps file. Enter the camera's capture rate under
  **Recorded at**, or the times will be too long. The whole marked section must be in slow motion.

## Limits

- Playable codecs depend on the browser. HEVC, the iPhone default, needs hardware support.

## Development

`node --test timing.test.js` runs the timing tests.

`vendor/mediabunny.min.js` is [Mediabunny](https://mediabunny.dev) 1.66.8, unmodified, under the
MPL-2.0 (`vendor/mediabunny-LICENSE`). It reads the video files.
