// Encode mono PCM directly so the voice path also works without ffmpeg.
export function wav(samples: Float32Array, rate: number) {
  const size = samples.length * 2;
  const data = new DataView(new ArrayBuffer(44 + size));
  function tag(offset: number, value: string) {
    for (let i = 0; i < value.length; i++) data.setUint8(offset + i, value.charCodeAt(i));
  }
  tag(0, "RIFF");
  data.setUint32(4, size + 36, true);
  tag(8, "WAVEfmt ");
  data.setUint32(16, 16, true);
  data.setUint16(20, 1, true);
  data.setUint16(22, 1, true);
  data.setUint32(24, rate, true);
  data.setUint32(28, rate * 2, true);
  data.setUint16(32, 2, true);
  data.setUint16(34, 16, true);
  tag(36, "data");
  data.setUint32(40, size, true);
  for (let i = 0; i < samples.length; i++) {
    data.setInt16(44 + i * 2, Math.round(Math.max(-1, Math.min(1, samples[i])) * 32767), true);
  }
  return { blob: new Blob([data.buffer], { type: "audio/wav" }), filename: "turn.wav" };
}
