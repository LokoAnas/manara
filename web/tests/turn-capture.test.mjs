import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

function microphone() {
  let Capture;
  const messages = [];
  const previews = [];
  runInNewContext(readFileSync(new URL("../public/turn-capture.js", import.meta.url), "utf8"), {
    sampleRate: 16000,
    AudioWorkletProcessor: class {
      port = { postMessage: (data) => data.preview ? previews.push(data.preview) : messages.push(data) };
    },
    registerProcessor: (_, processor) => { Capture = processor; },
  });
  const capture = new Capture();
  const mode = (data) => capture.port.onmessage({ data });
  const feed = (seconds, level) => {
    const samples = new Float32Array(Math.round(seconds * 16000)).fill(level);
    for (let i = 0; i < samples.length; i += 128) capture.process([[samples.subarray(i, i + 128)]]);
  };
  return { messages, previews, mode, feed };
}

test("silence and brief noise never submit a question", () => {
  const { mode, feed, messages } = microphone();
  mode("listening");
  feed(1, 0.001);
  feed(0.06, 0.09);
  feed(3, 0.001);
  assert.deepEqual(messages, []);
});

test("pause submits one complete turn and mutes until rearmed", () => {
  const { mode, feed, messages } = microphone();
  mode("listening");
  feed(0.4, 0.1);
  feed(0.7, 0);
  feed(0.4, 0.1);
  assert.deepEqual(messages, ["voice"]);
  feed(1.4, 0);
  assert.equal(messages[1].length, 2.7 * 16000);
  feed(2, 0.1);
  feed(2, 0);
  assert.equal(messages.length, 2);
  mode("listening");
  feed(0.3, 0.1);
  feed(1.2, 0);
  assert.equal(messages.length, 4);
});

test("ignore early speaker echo, keep first syllable of sustained interruption", () => {
  const { mode, feed, messages } = microphone();
  mode("speaking");
  feed(0.25, 0.2);
  feed(0.55, 0.01);
  assert.equal(messages.length, 0);
  feed(0.3, 0.15);
  feed(1.5, 0);
  assert.equal(messages[0], "voice");
  assert.equal(messages[1].filter((x) => x > 0.1).length, 4800);
});

test("cap long turns at 30 seconds", () => {
  const { mode, feed, messages } = microphone();
  mode("listening");
  feed(31, 0.2);
  assert.equal(messages[1].length, 480000);
});

test("steady background sound and brief clicks do not hold the turn open", () => {
  const { mode, feed, messages } = microphone();
  mode("listening");
  feed(0.8, 0.1);
  feed(0.6, 0.015);
  feed(0.04, 0.12);
  feed(0.56, 0.015);
  assert.equal(messages.length, 2);
  mode("listening");
  feed(2, 0.015);
  assert.equal(messages.length, 2);
  feed(0.6, 0.1);
  feed(1.2, 0.015);
  assert.equal(messages.length, 4);
});

test("draft audio arrives before the pause and resets between turns", () => {
  const { mode, feed, messages, previews } = microphone();
  mode("listening");
  feed(0.6, 0.1);
  assert.equal(previews.length, 1);
  assert.equal(previews[0].length, 9600);
  feed(0.8, 0.2);
  assert.equal(previews.length, 2);
  assert.equal(previews[1].length, 12800);
  assert.deepEqual(messages, ["voice"]);
  feed(1.2, 0);
  assert.equal(messages[1].length, 41600);
  assert.equal(messages[1][9600], previews[1][0]);
  mode("listening");
  feed(0.6, 0.3);
  assert.equal(previews.length, 3);
  assert.equal(previews[2].length, 9600);
  assert.ok(previews[2].every((v) => v > 0.29));
});
