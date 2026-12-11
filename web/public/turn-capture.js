// One microphone for listening and interruption. Keep a short rolling lead-in
// so the first syllable survives the speech detection window.
class TurnCapture extends AudioWorkletProcessor {
  constructor() {
    super();
    this.frame = new Float32Array(Math.round(sampleRate * 0.02));
    this.at = 0;
    this.noise = 0.003;
    this.reset("mute");
    this.port.onmessage = ({ data }) => this.reset(data);
  }

  reset(mode) {
    this.mode = mode;
    this.frames = [];
    this.active = false;
    this.previewOffset = 0;
    this.voiceLevel = 0;
    this.continuation = 0;
    this.tailNoise = 0;
    this.hits = this.quiet = this.age = this.at = 0;
  }

  finish() {
    const samples = new Float32Array(this.frames.length * this.frame.length);
    this.frames.forEach((frame, i) => samples.set(frame, i * frame.length));
    this.reset("mute");
    this.port.postMessage(samples, [samples.buffer]);
  }

  measure() {
    this.age++;
    let energy = 0;
    for (const sample of this.frame) energy += sample * sample;
    const rms = Math.sqrt(energy / this.frame.length);
    const interrupt = this.mode === "speaking";
    // Let the browser's echo canceller settle when the speaker opens.
    if (interrupt && this.age < 16) return;
    const loud = rms > Math.max(interrupt ? 0.035 : 0.009, this.noise * (interrupt ? 4 : 2.6));
    if (!this.active && !loud) this.noise = 0.97 * this.noise + 0.03 * Math.min(rms, 0.025);
    this.frames.push(this.frame.slice());
    if (!this.active) {
      if (this.frames.length > 18) this.frames.shift();
      this.hits = loud ? this.hits + 1 : Math.max(0, this.hits - 1);
      if (this.hits < (interrupt ? 9 : 5)) return;
      this.active = true;
      this.mode = "listening";
      this.port.postMessage("voice");
    }
    // A fan or distant voices can stay above the initial onset threshold.
    // Compare the tail with recent speech, and ignore isolated clicks.
    const speech = loud && rms >= Math.min(0.04, this.voiceLevel * 0.22);
    this.continuation = speech ? this.continuation + 1 : 0;
    this.quiet++;
    if (this.continuation >= 3) {
      this.voiceLevel = Math.max(this.voiceLevel * 0.97, Math.min(0.18, rms));
      this.quiet = 0;
      this.tailNoise = 0;
    } else if (!speech) {
      this.tailNoise += Math.min(rms, 0.025);
    }
    // Transfer only new audio to the main thread. Retain the original frames
    // for the authoritative full utterance, including any short pauses.
    const count = this.frames.length - this.previewOffset;
    if (count >= (this.previewOffset ? 40 : 30) && this.quiet < 12) {
      const chunk = new Float32Array(count * this.frame.length);
      for (let i = 0; i < count; i++) {
        chunk.set(this.frames[this.previewOffset + i], i * this.frame.length);
      }
      this.previewOffset = this.frames.length;
      this.port.postMessage({ preview: chunk }, [chunk.buffer]);
    }
    // 60 frames of 20 ms each. Carry the room level into the next turn.
    if (this.quiet >= 60) {
      this.noise = this.tailNoise / this.quiet;
      this.finish();
    } else if (this.frames.length >= 1500) this.finish();
  }

  process(inputs) {
    const channel = inputs[0]?.[0];
    if (!channel || this.mode === "mute") return true;
    for (const sample of channel) {
      this.frame[this.at++] = sample;
      if (this.at === this.frame.length) {
        this.at = 0;
        this.measure();
        if (this.mode === "mute") break;
      }
    }
    return true;
  }
}
registerProcessor("turn-capture", TurnCapture);
