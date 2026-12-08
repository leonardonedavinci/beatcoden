import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const page = readFileSync("src/codemusic/web/static/index.html", "utf8");
const script = page.match(/<script>([\s\S]*?)<\/script>/)?.[1];
assert.ok(script, "Submission script is missing");
const elements = new Map();
const requests = [];
const events = new Map();
const urls = [];
const revoked = [];
const starter = "initial";

function element(id) {
  if (!elements.has(id)) {
    elements.set(id, {
      value: starter,
      defaultValue: starter,
      textContent: "",
      hidden: true,
      disabled: true,
      attributes: new Map(),
      setAttribute(name, value) { this.attributes.set(name, value); },
      removeAttribute(name) { this.attributes.delete(name); },
      addEventListener(type, callback) { events.set(id + type, callback); },
      pause() {},
      load() {},
    });
  }
  return elements.get(id);
}

runInNewContext(script, {
  document: { getElementById: element },
  window: { addEventListener(type, callback) { events.set(type, callback); } },
  AbortController,
  Blob,
  URL: {
    createObjectURL(blob) { const url = "blob:" + urls.length; urls.push({url, blob}); return url; },
    revokeObjectURL(url) { revoked.push(url); },
  },
  fetch(url, options) {
    return new Promise((resolve, reject) => requests.push({url, options, resolve, reject}));
  },
});

const submit = () => events.get("track-formsubmit")({preventDefault() {}});
const source = element("source-text");
const status = element("status");
const error = element("track-error");
const button = element("generate-track");

assert.equal(requests.length, 0);
assert.equal(button.disabled, false);
source.value = "  🎵\n\n";
const first = submit();
assert.equal(requests.length, 1);
assert.equal(requests[0].url, "/api/v1/tracks");
assert.equal(requests[0].options.body, "  🎵\n\n");
assert.equal(requests[0].options.headers["Content-Type"], "text/plain; charset=UTF-8");
assert.equal(button.disabled, true);
assert.equal(status.textContent, "Generating track…");
source.value = "draft";
await submit();
assert.equal(requests.length, 1);
requests[0].resolve({ok: false, json: async () => ({error: {
  code: "input_too_many_bytes_and_lines", message: "100 000 байтів і 2 000 рядків",
}})});
await first;
assert.equal(source.value, "draft");
assert.match(error.textContent, /100,000.*2,000/);
assert.equal(source.attributes.get("aria-invalid"), "true");
assert.equal(button.disabled, false);

const retry = submit();
assert.equal(requests[1].options.body, "draft");
requests[1].reject(new Error("network"));
await retry;
assert.match(error.textContent, /Try again/);
assert.equal(source.attributes.has("aria-invalid"), false);
assert.equal(button.disabled, false);

// The page reads audio with arrayBuffer(): Chrome can fail response.blob() for large WAVs.
const wavResponse = (text) => ({ok: true, headers: new Headers({"Content-Type": "audio/wav"}),
  blob: async () => { throw new Error("blob() must not be used for audio"); },
  arrayBuffer: async () => new TextEncoder().encode(text).buffer});

const complete = submit();
requests[2].resolve(wavResponse("test"));
await complete;
assert.equal(source.value, "draft");
assert.equal(status.textContent, "");

const player = element("track-player");
const download = element("track-download");
const label = element("track-label");
const result = element("track-result");
assert.equal(urls.length, 1, "The complete WAV must have one shared local URL");
assert.equal(urls[0].blob.type, "audio/wav");
assert.equal(await urls[0].blob.text(), "test");
assert.equal(player.src, download.href);
assert.equal(result.hidden, false);
assert.equal(label.textContent, "");

const failedReplacement = submit();
assert.match(label.textContent, /previous generation/);
requests[3].reject(new Error("network"));
await failedReplacement;
assert.equal(player.src, urls[0].url);
assert.equal(download.href, urls[0].url);
assert.equal(revoked.length, 0);

const replacement = submit();
requests[4].resolve(wavResponse("new"));
await replacement;
assert.equal(player.src, urls[1].url);
assert.equal(download.href, urls[1].url);
assert.deepEqual(revoked, [urls[0].url]);
assert.equal(label.textContent, "");

const pending = submit();
source.value = "a newer edit";
events.get("source-textinput")();
assert.equal(requests[5].options.signal.aborted, true);
assert.equal(source.value, "a newer edit");
assert.equal(result.hidden, false);
assert.equal(button.disabled, false);
assert.equal(requests.length, 6);
assert.deepEqual(revoked, [urls[0].url]);
assert.equal(player.src, urls[1].url);
assert.match(label.textContent, /Outdated/);
requests[5].resolve(wavResponse("test"));
await pending;
assert.equal(urls.length, 2, "A discarded request must not publish a WAV after an edit");

const navigating = submit();
events.get("pagehide")();
assert.equal(requests[6].options.signal.aborted, true);
assert.equal(source.value, starter);
assert.equal(result.hidden, true);
requests[6].resolve(wavResponse("test"));
await navigating;
events.get("pageshow")({persisted: true});
assert.equal(result.hidden, true);
assert.equal(urls.length, 2);
