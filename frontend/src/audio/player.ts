/**
 * Plays 24 kHz 16-bit little-endian PCM chunks received from the relay.
 *
 * Doc check (2026-12-11): Gemini Live API outputs audio/pcm at 24 kHz, 16-bit LE.
 * Chunks arrive as base64 strings via the WebSocket.
 */

const SAMPLE_RATE = 24_000;

export class PcmPlayer {
  private _ctx: AudioContext | null = null;
  private _nextAt = 0; // scheduled end of last buffer (AudioContext time)
  private _stopped = false;

  start(): void {
    this._ctx = new AudioContext({ sampleRate: SAMPLE_RATE });
    this._nextAt = this._ctx.currentTime;
    this._stopped = false;
  }

  /** Decode a base64-encoded Int16 PCM chunk and schedule it for playback. */
  enqueue(b64: string): void {
    if (this._stopped || !this._ctx) return;
    const ctx = this._ctx;

    const binary = atob(b64);
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);

    const samples = bytes.length / 2;
    const float32 = new Float32Array(samples);
    const view = new DataView(bytes.buffer);
    for (let i = 0; i < samples; i++) {
      const int16 = view.getInt16(i * 2, /* littleEndian= */ true);
      float32[i] = int16 / (int16 < 0 ? 0x8000 : 0x7fff);
    }

    const buf = ctx.createBuffer(1, samples, SAMPLE_RATE);
    buf.copyToChannel(float32, 0);

    const src = ctx.createBufferSource();
    src.buffer = buf;
    src.connect(ctx.destination);

    // Schedule gaplessly.
    const startAt = Math.max(this._nextAt, ctx.currentTime);
    src.start(startAt);
    this._nextAt = startAt + buf.duration;
  }

  /** Stop playback immediately (barge-in). */
  interrupt(): void {
    if (!this._ctx) return;
    // Disconnect by recreating the context.
    void this._ctx.close();
    this._ctx = new AudioContext({ sampleRate: SAMPLE_RATE });
    this._nextAt = this._ctx.currentTime;
  }

  stop(): void {
    this._stopped = true;
    if (this._ctx) {
      void this._ctx.close();
      this._ctx = null;
    }
  }
}
