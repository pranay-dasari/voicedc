/**
 * AudioWorklet processor: captures microphone audio and emits 100 ms chunks
 * of raw 16-bit little-endian PCM at 16 kHz (the Live API input format).
 *
 * Loaded with AudioContext.audioWorklet.addModule(). The main thread receives
 * chunks as { pcm: ArrayBuffer } messages.
 *
 * Doc check (2026-12-11): input encoding confirmed as audio/pcm;rate=16000, 16-bit LE.
 */

const TARGET_HZ = 16_000;
const CHUNK_SAMPLES = 1_600; // 100 ms worth at 16 kHz

class VoiceCaptureProcessor extends AudioWorkletProcessor {
  private readonly _out = new Int16Array(CHUNK_SAMPLES);
  private _outPos = 0;
  // Phase accumulator for the downsampler (input rate → 16 kHz).
  private _phase = 0;
  private _ratio = 1; // set lazily from sampleRate

  constructor() {
    super();
    // sampleRate is a global inside the worklet scope (the AudioContext rate).
    this._ratio = sampleRate / TARGET_HZ;
  }

  process(inputs: Float32Array[][]): boolean {
    const ch = inputs[0]?.[0];
    if (!ch) return true;

    for (let i = 0; i < ch.length; i++) {
      // Advance through the input at the downsampling ratio.
      this._phase += 1;
      if (this._phase < this._ratio) continue;
      this._phase -= this._ratio;

      // Clamp and convert to 16-bit signed integer.
      const f = Math.max(-1, Math.min(1, ch[i]));
      this._out[this._outPos++] = f < 0 ? f * 0x8000 : f * 0x7fff;

      if (this._outPos >= CHUNK_SAMPLES) {
        // Transfer ownership of the buffer (zero-copy) and allocate a fresh one.
        const copy = this._out.slice(0, this._outPos).buffer;
        this.port.postMessage({ pcm: copy }, [copy]);
        this._outPos = 0;
      }
    }
    return true;
  }
}

registerProcessor("voice-capture", VoiceCaptureProcessor);
