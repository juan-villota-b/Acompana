/* AudioWorkletProcessor: Float32 mono -> PCM signed 16-bit mono at 16 kHz.
   Remuestrea por interpolación lineal y entrega bloques de 80 ms. */

class PCM16Downsampler extends AudioWorkletProcessor {
  constructor(options) {
    super();
    const config = (options && options.processorOptions) || {};
    const target = Number(config.targetRate);
    this.targetRate = Number.isFinite(target) && target > 0 ? target : 16000;
    this.ratio = sampleRate / this.targetRate;
    this.chunkSize = Math.max(160, Math.round(this.targetRate * 0.08));
    this.chunk = new Int16Array(this.chunkSize);
    this.offset = 0;
    this.buffer = new Float32Array(0);
    this.readPos = 0;

    this.port.onmessage = (event) => {
      if (event.data === "flush") this.flush();
    };
  }

  postChunk() {
    if (this.offset === 0) return;
    const buffer = this.chunk.buffer;
    this.port.postMessage(buffer, [buffer]);
    this.chunk = new Int16Array(this.chunkSize);
    this.offset = 0;
  }

  write(value) {
    let sample = value;
    if (!Number.isFinite(sample)) sample = 0;
    sample = sample < -1 ? -1 : sample > 1 ? 1 : sample;
    this.chunk[this.offset] = sample < 0 ? sample * 0x8000 : sample * 0x7fff;
    this.offset += 1;
    if (this.offset >= this.chunkSize) this.postChunk();
  }

  flush() {
    if (this.offset === 0) return;
    const copy = this.chunk.slice(0, this.offset);
    this.port.postMessage(copy.buffer, [copy.buffer]);
    this.chunk = new Int16Array(this.chunkSize);
    this.offset = 0;
  }

  process(inputs) {
    const input = inputs[0];
    if (!input || input.length === 0) return true;
    const channel = input[0];
    if (!channel || channel.length === 0) return true;

    const combined = new Float32Array(this.buffer.length + channel.length);
    combined.set(this.buffer, 0);
    combined.set(channel, this.buffer.length);
    this.buffer = combined;

    while (this.readPos + 1 < this.buffer.length) {
      const index = Math.floor(this.readPos);
      const fraction = this.readPos - index;
      const first = this.buffer[index];
      const second = this.buffer[index + 1];
      this.write(first + (second - first) * fraction);
      this.readPos += this.ratio;
    }

    const keepFrom = Math.min(this.buffer.length, Math.floor(this.readPos));
    if (keepFrom > 0) {
      this.buffer = this.buffer.slice(keepFrom);
      this.readPos -= keepFrom;
    }

    return true;
  }
}

registerProcessor("pcm16-downsampler", PCM16Downsampler);
