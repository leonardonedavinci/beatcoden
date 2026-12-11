import assert from "node:assert/strict";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as delay } from "node:timers/promises";

const [origin, endpoint, downloads] = process.argv.slice(2);
const socket = new WebSocket(endpoint);
const pending = new Map();
const paused = new Map();
let sequence = 0;
socket.addEventListener("message", ({data}) => {
  const message = JSON.parse(data);
  if (message.method === "Fetch.requestPaused") {
    paused.get(message.sessionId).push(message.params);
  } else if (pending.has(message.id)) {
    const {resolve, reject} = pending.get(message.id);
    pending.delete(message.id);
    if (message.error) reject(new Error(message.error.message));
    else resolve(message.result);
  }
});
await new Promise((resolve, reject) => {
  socket.addEventListener("open", resolve, {once: true});
  socket.addEventListener("error", reject, {once: true});
});

function command(method, params = {}, sessionId) {
  const id = ++sequence;
  return new Promise((resolve, reject) => {
    pending.set(id, {resolve, reject});
    socket.send(JSON.stringify({id, method, params, sessionId}));
  });
}

async function until(check, label) {
  for (let attempt = 0; attempt < 160; attempt++) {
    if (await check()) return;
    await delay(50);
  }
  assert.fail(label);
}

async function tab() {
  const {targetId} = await command("Target.createTarget", {url: "about:blank"});
  const {sessionId} = await command("Target.attachToTarget", {targetId, flatten: true});
  const send = (method, params) => command(method, params, sessionId);
  const evaluate = async (expression) => {
    const {result, exceptionDetails} = await send("Runtime.evaluate", {
      expression, returnByValue: true, awaitPromise: true, userGesture: true,
    });
    assert.ok(!exceptionDetails, exceptionDetails?.exception?.description);
    return result.value;
  };
  const requests = [];
  paused.set(sessionId, requests);
  await send("Page.enable");
  await send("Fetch.enable", {patterns: [
    {urlPattern: "*/api/v1/tracks"}, {urlPattern: "*/api/v1/tracks?*"},
  ]});
  await send("Page.navigate", {url: origin});
  await until(() => evaluate(`document.readyState !== 'loading' &&
    !!document.querySelector('#track-form')`), "Form never appeared");
  return {send, evaluate, requests};
}

const value = "document.querySelector('#source-text').value";
const hidden = "document.querySelector('#track-result').hidden";
const enablement = "!document.querySelector('#generate-track').disabled";
const error = "document.querySelector('#track-error').textContent";
const label = "document.querySelector('#track-label').textContent";
const shared = "document.querySelector('#track-player').src";
const submit = "document.querySelector('#track-form').requestSubmit()";
const starter = readFileSync("tests/fixtures/starter.txt", "utf8").replace(/\r\n/g, "\n");

async function acceptRequest(page) {
  await until(() => page.requests.length, "Browser did not submit the form");
  const [request] = page.requests.splice(0, 1);
  await page.send("Fetch.continueRequest", {requestId: request.requestId});
  return request;
}

try {
  await command("Browser.setDownloadBehavior", {behavior: "allow", downloadPath: downloads});
  const page = await tab();
  const other = await tab();
  await page.send("Page.bringToFront");
  const exampleValue = "document.querySelector('#load-example').value";
  const chooseExample = (name) => `${exampleValue} = '${name}';
    document.querySelector('#load-example').dispatchEvent(new Event('change'))`;
  await until(() => page.evaluate("document.querySelector('#online-count').textContent === '1'"),
    "Online should count both tabs as one browser profile");
  await other.send("Page.bringToFront");
  await until(() => other.evaluate("document.querySelector('#online-count').textContent === '1'"),
    "The second tab should share the same browser identity");
  await page.send("Page.bringToFront");
  assert.ok(await page.evaluate("Boolean(document.querySelector('header .rail-right #online-count'))"));
  for (const width of [360, 390, 481, 540, 720]) {
    await page.send("Emulation.setDeviceMetricsOverride", {width, height: 700, deviceScaleFactor: 1, mobile: false});
    const header = await page.evaluate(`(() => {
      const logo = document.querySelector(".brand-logo").getBoundingClientRect();
      const links = document.querySelector(".rail-right").getBoundingClientRect();
      return {logo: logo.width, gap: links.left - logo.right, wide: document.documentElement.scrollWidth > innerWidth};
    })()`);
    assert.ok(header.logo >= 120, `Logo shrank to ${header.logo}px at ${width}px`);
    assert.ok(header.gap >= 0, `Header links overlap the logo at ${width}px`);
    assert.equal(header.wide, false, `Header overflows at ${width}px`);
  }
  await page.send("Emulation.clearDeviceMetricsOverride");
  assert.ok(await page.evaluate("!document.querySelector('#server-telemetry')"));
  assert.equal(await page.evaluate(value), starter);
  assert.equal(await page.evaluate(exampleValue), "starter");
  assert.ok(await page.evaluate("!document.querySelector('#load-example optgroup, #ab-panel')"));
  assert.ok(await page.evaluate(`(() => {
    const labels = [...document.querySelectorAll('#load-example option:not([disabled])')].map(o => o.text);
    const featured = labels.findIndex(label => !label.startsWith('★ '));
    const rest = labels.slice(featured);
    return featured >= 5 && rest.every(label => !label.startsWith('★ ')) &&
      rest.every((label, i) => i === 0 || rest[i - 1].localeCompare(label) <= 0);
  })()`), "Featured full tracks come first, then every other example A-Z");
  assert.ok(await page.evaluate("Boolean(document.querySelector('.trigger-row #generate-track + .language-picker #language-select'))"));
  assert.deepEqual(await page.evaluate("[...document.querySelectorAll('.trigger-row button, .trigger-row input')].map(control => control.id)"),
    ["generate-track"]);
  assert.equal(await page.evaluate("document.querySelector('#syntax-preview').textContent"), starter);
  assert.ok(await page.evaluate(`[...document.querySelectorAll('#syntax-preview .keyword')]
    .some(token => token.textContent === 'function')`), "Starter JavaScript should be colored before generation");
  assert.equal(await other.evaluate(value), starter);
  assert.equal(await page.evaluate(hidden), true);
  // Local files are linked with their content hash, so a new deploy never meets a stale cache.
  const contentHash = /\?v=[0-9a-f]{12}$/;
  const brand = await page.evaluate(`(async () => {
    const logo = document.querySelector("h1 img");
    await logo.decode();
    return [logo.alt, logo.getAttribute("src"), document.querySelector('link[rel="icon"]').href];
  })()`);
  assert.ok(brand.slice(1).every((url) => contentHash.test(url)), `Unversioned brand files: ${brand}`);
  assert.deepEqual(brand.map((value) => value.replace(contentHash, "")),
    ["beatcoden", "/beatcoden-logo.svg", `${origin}/beatcoden-icon.svg`]);
  // Link previews carry absolute URLs for this origin, and the header links to GitHub.
  const preview = await page.evaluate(`[
    document.querySelector('meta[property="og:image"]').content,
    document.querySelector('meta[property="og:url"]').content,
    document.querySelector('meta[name="twitter:image"]').content,
    document.documentElement.outerHTML.includes('__PUBLIC_ORIGIN__'),
  ]`);
  assert.ok(contentHash.test(preview[0]) && preview[2] === preview[0], `Link preview image: ${preview}`);
  assert.deepEqual(preview.map((value) => typeof value === "string" ? value.replace(contentHash, "") : value),
    [`${origin}/og.png`, `${origin}/`, `${origin}/og.png`, false]);
  assert.equal(await page.evaluate(`fetch(${JSON.stringify(preview[0])}).then(r => r.ok && r.headers.get("content-type"))`), "image/png");
  assert.deepEqual(await page.evaluate(`[...document.scripts].filter((script) => script.src)
    .map((script) => new URL(script.src).pathname + " " + /^\\?v=[0-9a-f]{12}$/.test(new URL(script.src).search))`),
    ["/prism-1.30.0.min.js true", "/syntax.js true", "/examples.js true",
      "/mixer.js true", "/code-dna.js true"]);
  assert.deepEqual(await page.evaluate(`(() => {
    const link = document.querySelector('header .github-link');
    return [link.href, link.target, link.rel, link.getBoundingClientRect().width > 0];
  })()`), ["https://github.com/leonardonedavinci/beatcoden", "_blank", "noopener noreferrer", true]);
  assert.deepEqual(await page.evaluate(`(() => {
    const link = document.querySelector('header .vscode-link');
    return [link.href, link.target, link.rel, link.getBoundingClientRect().width > 0];
  })()`), ["https://marketplace.visualstudio.com/items?itemName=leonardonedavinci.beatcoden",
    "_blank", "noopener noreferrer", true]);
  // The GitHub import row opens and closes from the toolbar (URL handling: github_import.mjs).
  const githubRow = "[document.querySelector('#github-import').hidden, document.querySelector('#btn-github').getAttribute('aria-expanded')]";
  assert.deepEqual(await page.evaluate(githubRow), [true, "false"]);
  await page.evaluate("document.querySelector('#btn-github').click()");
  assert.deepEqual(await page.evaluate(githubRow), [false, "true"]);
  assert.ok(await page.evaluate("document.querySelector('#github-url').getBoundingClientRect().width > 0"));
  await page.evaluate("document.querySelector('#btn-github').click()");
  assert.deepEqual(await page.evaluate(githubRow), [true, "false"]);
  assert.equal(await page.evaluate("document.documentElement.lang"), "en");
  assert.equal(await page.evaluate("document.documentElement.dataset.theme"), "session");
  assert.equal(await page.evaluate("document.querySelector('#theme-select').value"), "session");
  assert.deepEqual(await page.evaluate("[...document.querySelector('#theme-select').options].map(option => option.text)"),
    ["Session", "Grid", "Wavetable", "Spectrum", "Light"]);
  await other.evaluate(chooseExample("js"));
  assert.match(await other.evaluate(value), /function buildGroove/);
  assert.equal(await other.evaluate(exampleValue), "js");
  assert.equal(await other.evaluate("document.querySelector('#syntax-preview').dataset.language"), "javascript");
  await other.evaluate(`editor.value = '/* start\\nend */ const x = "<img>";';
    editor.dispatchEvent(new Event('input'))`);
  assert.deepEqual(await other.evaluate(`[...document.querySelectorAll('#syntax-preview .comment')].map(t => t.textContent)`),
    ["/* start", "end */"]);
  assert.equal(await other.evaluate("document.querySelector('#syntax-preview img')"), null);
  assert.equal(await other.evaluate("document.querySelector('#syntax-preview').textContent"), await other.evaluate(value));
  assert.equal(await other.evaluate("document.querySelector('#language-select').value"), "javascript");
  await other.evaluate(`(() => {
    const language = document.querySelector('#language-select');
    language.value = 'python';
    language.dispatchEvent(new Event('change'));
  })()`);
  assert.equal(await other.evaluate(value), '/* start\nend */ const x = "<img>";');
  assert.equal(await other.evaluate("document.querySelectorAll('#syntax-preview .comment').length"), 0);
  assert.equal(await other.evaluate(exampleValue), "");
  assert.deepEqual(await other.evaluate(`(() => {
    const remaining = new Set([...langSelect.options].map(option => option.value));
    remaining.delete("auto");
    const problems = [];
    for (const option of examples.options) {
      if (option.disabled) continue;
      examples.value = option.value;
      examples.dispatchEvent(new Event("change"));
      remaining.delete(langSelect.value);
      const langOption = langSelect.selectedOptions[0];
      const langName = langOption.dataset.name || langOption.text;
      if (examples.value !== option.value || !editor.value.trim() ||
          !langOption.text.startsWith(langName + " · ") ||
          !option.text.replace(/^★ /, "").startsWith(langName + " · ") ||
          preview.textContent !== editor.value ||
          (langSelect.value !== "text" && !preview.querySelector(".token"))) {
        problems.push(option.text);
      }
    }
    return [...remaining, ...problems];
  })()`), [], "Every supported language must have a selectable, highlighted example");
  assert.deepEqual(await other.evaluate(`(async () => {
    const errors = [];
    langSelect.value = 'auto';
    for (const [id, {source, language}] of Object.entries(codeExamples)) {
      editor.value = source;
      editor.dispatchEvent(new Event('input'));
      if (preview.dataset.language !== language) errors.push([id, 'preview', preview.dataset.language]);
      const response = await fetch('/api/v1/analyze', {
        method: 'POST', headers: {'Content-Type': 'text/plain'}, body: source
      });
      const analysis = await response.json();
      if (analysis.language !== language) errors.push([id, analysis.language]);
    }
    return errors;
  })()`), [], "Pasted catalog examples must select the expected language without hints");
  await other.evaluate(chooseExample("starter"));
  assert.ok(await page.evaluate("document.querySelector('#track-result #btn-transport').disabled"));
  assert.ok(await page.evaluate("!document.querySelector('header .transport')"));
  assert.equal(await page.evaluate("getComputedStyle(document.querySelector('.donate-link')).display"),
    "none");
  assert.equal(await page.evaluate("document.querySelector('#empty-panel') === null"), true);
  assert.equal(await page.evaluate("getComputedStyle(document.querySelector('.track-bay')).display"),
    "none");
  assert.equal(page.requests.length, 0);
  assert.equal(await page.evaluate("codeLineButtons.children.length"), starter.split("\n").length);
  assert.equal(await page.evaluate("codeLineButtons.firstElementChild.textContent"), "1");
  assert.ok(await page.evaluate("!codeLineButtons.querySelector('button') && !document.querySelector('#view-tabs')"));
  const gutterWidth = await page.evaluate("codeLineActions.getBoundingClientRect().width");

  for (const width of [320, 360]) {
    await page.send("Emulation.setDeviceMetricsOverride", {
      width, height: 800, deviceScaleFactor: 1, mobile: true,
    });
    assert.ok(await page.evaluate(`(() => {
      const root = document.documentElement;
      return root.clientWidth === ${width} && root.scrollWidth === root.clientWidth &&
        ['#theme-select', '#language-select', '#generate-track'].every(selector =>
          document.querySelector(selector).getBoundingClientRect().right <= root.clientWidth) &&
        document.querySelector('#generate-track').getBoundingClientRect().bottom <= innerHeight;
    })()`), `Essential mobile controls must fit at ${width}px`);
  }
  if (process.env.CODEMUSIC_BROWSER_ARTIFACTS) {
    const {data} = await page.send("Page.captureScreenshot", {format: "png"});
    writeFileSync(join(process.env.CODEMUSIC_BROWSER_ARTIFACTS, "mobile.png"), Buffer.from(data, "base64"));
  }
  await page.send("Emulation.clearDeviceMetricsOverride");
  await page.send("Emulation.setDeviceMetricsOverride", {
    width: 1440, height: 900, deviceScaleFactor: 1, mobile: false,
  });
  await page.send("Emulation.setEmulatedMedia", {
    features: [{name: "prefers-reduced-motion", value: "no-preference"}],
  });
  await page.evaluate(`window.arrangementMotion = new Set();
    document.addEventListener("animationstart", event => {
      if (event.animationName === "arrangement-in") arrangementMotion.add("panel");
      if (event.animationName === "play-ready" && event.target === btnTransport &&
          event.pseudoElement === "::after") arrangementMotion.add("play");
    });
    document.addEventListener("transitionrun", event => {
      if (event.target.matches(".workbench") && event.propertyName === "grid-template-columns") {
        arrangementMotion.add("editor");
      }
    });`);
  assert.ok(await page.evaluate(`(async () => {
    await document.fonts.ready;
    const resources = performance.getEntriesByType("resource").map((entry) => new URL(entry.name));
    return resources.some((url) => url.pathname.endsWith(".woff2")) &&
      resources.every((url) => url.origin === location.origin);
  })()`));

  const theme = "document.documentElement.dataset.theme";
  const chooseTheme = (name) => `document.querySelector('#theme-select').value = '${name}';
    document.querySelector('#theme-select').dispatchEvent(new Event('change'));`;
  for (const name of ["grid", "session", "wavetable", "spectrum", "field"]) {
    await page.evaluate(chooseTheme(name));
    assert.equal(await page.evaluate(theme), name);
  }

  await page.evaluate(submit);
  await until(() => page.requests.length, "Initial submission did not start");
  const first = page.requests[0];
  assert.equal(first.request.postData, starter);
  assert.match(header(first.request, "X-Beatcoden-Browser"), /^[a-f0-9-]{36}$/);
  assert.equal(new URL(first.request.url).searchParams.has("repeat"), false);
  assert.equal(await page.evaluate(enablement), false);
  assert.equal(await page.evaluate("document.querySelector('#status').textContent"),
    "Generating track…");
  await page.evaluate(submit);
  assert.equal(page.requests.length, 1);
  await acceptRequest(page);
  await until(() => page.evaluate(enablement), "The WAV did not arrive");
  assert.equal(await page.evaluate(value), starter);
  assert.equal(await page.evaluate(hidden), false);
  await until(() => page.evaluate("emptyArrangement.hidden && Boolean(noteRects.length)"),
    "The note timeline did not appear after analysis");
  await until(() => page.evaluate("arrangementMotion.has('panel') && arrangementMotion.has('editor')"),
    "First track must animate the arrangement and resize the editor smoothly");
  await until(() => page.evaluate("arrangementMotion.has('play')"), "Ready audio must draw attention to Play");
  assert.ok(await page.evaluate(`(async () => {
    const angle = () => parseFloat(getComputedStyle(btnTransport, "::after")
      .getPropertyValue("--play-cue-angle"));
    const first = angle();
    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    return angle() > first;
  })()`), "The ready highlight must travel around the Play button");
  await page.send("Emulation.setEmulatedMedia", {
    features: [{name: "prefers-reduced-motion", value: "reduce"}],
  });
  assert.equal(await page.evaluate("getComputedStyle(btnTransport, '::after').animationName"), "none");
  await page.send("Emulation.setEmulatedMedia", {
    features: [{name: "prefers-reduced-motion", value: "no-preference"}],
  });
  await until(() => page.evaluate("!trackAnalysis.hidden"), "Note analysis did not finish");
  const verdict = await page.evaluate("document.querySelector('#sound-verdict').textContent");
  assert.ok(verdict.trim());
  assert.doesNotMatch(verdict, /\p{Script=Cyrillic}/u);
  assert.equal(await page.evaluate(label), "");
  // The code verdict shows the same deterministic verdict the API returns for this source.
  const apiVerdict = await page.evaluate(`fetch("/api/v1/analyze", {method: "POST",
    headers: {"Content-Type": "text/plain; charset=UTF-8"}, body: editor.value})
    .then(response => response.json()).then(body => body.quality.verdict)`);
  assert.match(apiVerdict.code, /^[a-z_]+$/);
  assert.deepEqual(await page.evaluate(`({
    hidden: document.querySelector('#code-verdict').hidden,
    title: document.querySelector('#code-verdict-title').textContent,
    line: document.querySelector('#code-verdict-line').textContent,
    height: document.querySelector('#code-verdict').getBoundingClientRect().height > 0,
  })`), {hidden: false, title: apiVerdict.title, line: apiVerdict.line, height: true});
  await until(() => page.evaluate("document.querySelector('.workbench').getAnimations().length === 0"),
    "Arrangement did not finish opening");
  assert.ok(await page.evaluate("!trackAnalysis.hidden && verdictBox.getBoundingClientRect().height > 0 && noteInspector.hidden"),
    "Track analysis must be visible as soon as the track is ready");
  assert.ok(await page.evaluate(`(() => {
    const heading = document.querySelector('#track-heading').getBoundingClientRect();
    const exports = document.querySelector('#track-result .export-strip').getBoundingClientRect();
    return exports.top >= heading.top - 10 && exports.bottom <= btnTransport.getBoundingClientRect().top &&
      document.querySelector("#mixer").getBoundingClientRect().top > dnaCanvas.getBoundingClientRect().bottom &&
      document.querySelector("#metrics").getBoundingClientRect().height > 0;
  })()`), "Export controls belong in the header, with the mixer and analysis visible below the timeline");
  assert.ok(await page.evaluate(`(() => {
    const transport = document.querySelector('#track-result .transport');
    return transport.getBoundingClientRect().bottom <= dnaCanvas.getBoundingClientRect().top;
  })()`), "Playback controls must be above the note timeline");
  await page.send("Emulation.setDeviceMetricsOverride", {
    width: 320, height: 900, deviceScaleFactor: 1, mobile: true,
  });
  assert.ok(await page.evaluate(`(() => {
    const heading = document.querySelector('#track-heading').getBoundingClientRect();
    const exports = [...document.querySelector('.export-strip').children].map(el => el.getBoundingClientRect());
    const timeline = dnaCanvas.getBoundingClientRect();
    return document.documentElement.scrollWidth === 320 && verdictBox.getBoundingClientRect().height > 0 &&
      exports.every(bounds => bounds.top >= heading.bottom && bounds.top === exports[0].top &&
        bounds.right <= 320 && bounds.bottom < timeline.top) &&
      btnTransport.getBoundingClientRect().bottom <= innerHeight;
  })()`), "At 320px, all export buttons must fit together below Arrangement and above the timeline");
  await page.send("Emulation.setDeviceMetricsOverride", {
    width: 1440, height: 900, deviceScaleFactor: 1, mobile: false,
  });
  await until(() => page.evaluate("document.querySelector('.workbench').getAnimations().length === 0"),
    "Arrangement did not settle after the viewport change");
  assert.equal(await other.evaluate(hidden), true);
  const previous = await page.evaluate(shared);
  assert.equal(previous, await page.evaluate("document.querySelector('#track-download').href"));

  const filename = await page.evaluate("document.querySelector('#track-download').download");
  assert.equal(filename, "beatcoden-track.wav");
  await page.evaluate("document.querySelector('#track-download').click()");
  const saved = join(downloads, filename);
  await until(() => existsSync(saved), "WAV was not downloaded");
  const bytesEqual = await page.evaluate(`(async () => {
    const bytes = new Uint8Array(await (await fetch(${JSON.stringify(previous)})).arrayBuffer());
    const expected = Uint8Array.from(atob("${readFileSync(saved).subarray(0, 52).toString("base64")}"),
      c => c.charCodeAt(0));
    const hash = [...new Uint8Array(await crypto.subtle.digest("SHA-256", bytes))]
      .map(value => value.toString(16).padStart(2, "0")).join("");
    return {hash, sameHeader: expected.every((value, i) => value === bytes[i])};
  })()`);
  const {createHash} = await import("node:crypto");
  assert.ok(bytesEqual.sameHeader);
  assert.equal(bytesEqual.hash, createHash("sha256").update(readFileSync(saved)).digest("hex"));
  const pngName = await page.evaluate("`beatcoden-${currentAnalysis.language}-${currentAnalysis.quality.score}.png`");
  await page.evaluate("shareCardButton.click()");
  const pngPath = join(downloads, pngName);
  await until(() => existsSync(pngPath), "Export PNG was not downloaded");
  assert.equal(readFileSync(pngPath).subarray(0, 8).toString("hex"), "89504e470d0a1a0a");
  await until(() => page.evaluate("!document.querySelector('#coverBtn').disabled"), "Code DNA is missing");
  const dnaName = await page.evaluate("'beatcoden-' + currentAnalysis.language + '-dna.png'");
  await page.evaluate("document.querySelector('#coverBtn').click()");
  assert.ok(await page.evaluate("document.querySelector('#coverDialog').open"));
  await page.evaluate("document.querySelector('#save-cover').click(); document.querySelector('#close-cover').click()");
  const dnaPath = join(downloads, dnaName);
  await until(() => existsSync(dnaPath), "Code DNA export missing");
  const coverBytes = readFileSync(dnaPath);
  assert.deepEqual([coverBytes.readUInt32BE(16), coverBytes.readUInt32BE(20)], [1200, 1200]);
  assert.ok(await page.evaluate(`(async () => {
    const canvas = document.querySelector('#art');
    const before = canvas.toDataURL();
    await cover.render(currentAnalysis, finishedTrack.submittedText);
    return before === canvas.toDataURL();
  })()`), "The same input must reproduce the cover");
  assert.equal(page.requests.length, 0, "Opening the cover must not request mixer audio");

  await page.evaluate("document.querySelector('[aria-label=\"Solo Melody\"]').click()");
  const stems = await acceptRequest(page);
  assert.equal(new URL(stems.request.url).searchParams.get("stems"), "true");
  assert.equal(stems.request.postData, first.request.postData);
  await until(() => page.evaluate("originalGain?.gain.value === 0"), "Mixer never took over from stereo");
  await page.evaluate("player.currentTime = currentAnalysis.timeline[0].time_s; btnTransport.click()");
  await until(() => page.evaluate("!player.paused && audioCtx.state === 'running'"), "Mixer playback failed");
  await page.evaluate("player.currentTime = currentAnalysis.timeline.at(-1).time_s");
  await until(() => page.evaluate("!player.seeking && !player.paused"), "Mixer did not resume after seeking");
  await page.evaluate("player.pause(); download.click()");
  const mixPath = join(downloads, "beatcoden-mix.wav");
  await until(() => existsSync(mixPath), "Mix WAV missing");
  const mix = readFileSync(mixPath);
  assert.equal(mix.readUInt16LE(22), 2);
  assert.equal(mix.length, readFileSync(saved).length);
  assert.ok(mix.subarray(44).some(Boolean) && !mix.equals(readFileSync(saved)));
  await page.evaluate(`document.querySelector('[aria-label="Mute Melody"]').click();
    document.querySelector('#mix-reset').click()`);
  assert.ok(await page.evaluate("originalGain.gain.value === 1 && download.href === player.src"));
  assert.equal(page.requests.length, 0, "The same mix must reuse its channels");
  await page.evaluate("document.querySelector('#track-player').load()");
  await until(async () => {
    const state = await page.evaluate(`(() => {
      const audio = document.querySelector("#track-player");
      return {duration: audio.duration, error: audio.error?.message};
    })()`);
    assert.ok(!state.error, state.error);
    return Number.isFinite(state.duration);
  }, "Player could not decode WAV metadata");
  const duration = await page.evaluate("document.querySelector('#track-player').duration");
  assert.ok(duration >= 6 && duration <= 90);
  await until(() => page.evaluate("!document.querySelector('#scrub-track').disabled"),
    "Playback slider did not become available");
  await page.evaluate("document.querySelector('#scrub-track').focus()");
  await page.send("Input.dispatchKeyEvent", {type: "keyDown", key: "ArrowRight", code: "ArrowRight"});
  await page.send("Input.dispatchKeyEvent", {type: "keyUp", key: "ArrowRight", code: "ArrowRight"});
  await until(() => page.evaluate("document.querySelector('#track-player').currentTime > 0"),
    "Keyboard seeking did not advance playback");
  assert.equal(await page.evaluate("document.querySelector('#transport-tempo').textContent"),
    await page.evaluate("currentAnalysis.bpm + ' BPM'"));
  const selectedNote = await page.evaluate(`(() => {
    const index = Math.floor(noteRects.length / 2);
    const note = noteRects[index];
    const canvas = document.querySelector('#dna-canvas');
    canvas.scrollIntoView({block: 'center'});
    const bounds = canvas.getBoundingClientRect();
    return {index, x: bounds.left + canvas.clientLeft + note.x + note.width / 2,
      y: bounds.top + canvas.clientTop + note.y + 3, time: note.time,
      line: currentAnalysis.timeline[index].line};
  })()`);
  for (const type of ["mousePressed", "mouseReleased"]) {
    await page.send("Input.dispatchMouseEvent", {type, x: selectedNote.x, y: selectedNote.y,
      button: "left", clickCount: 1});
  }
  await until(() => page.evaluate(`!player.paused && Math.abs(player.currentTime - ${selectedNote.time}) < 0.3 &&
    dnaNow.textContent.startsWith("Line ${selectedNote.line} ·") &&
    Number(activeGutterRow?.dataset.line) === ${selectedNote.line}`),
    "Selecting a note must play it and highlight its source line");
  assert.ok(await page.evaluate(`!noteInspector.hidden && !noteSelection.hidden && !noteLine.disabled &&
    selectedNoteIndex === ${selectedNote.index} && noteLine.textContent === "Line ${selectedNote.line}" &&
    noteEffect.textContent.includes("Indent depth " + currentAnalysis.lines[${selectedNote.line - 1}].depth)`));
  assert.equal(await page.evaluate("noteSource.textContent"), starter.split("\n")[selectedNote.line - 1].trim());
  const inspectedPitch = await page.evaluate("noteValues.textContent");
  await page.evaluate("player.pause()");
  await page.evaluate("document.querySelector('#btn-transport').click()");
  await until(() => page.evaluate("!player.paused && !editor.hidden"), "Arrangement Play did not start");
  await page.evaluate("btnTransport.click()");
  await until(() => page.evaluate("player.paused && !editor.hidden"), "Pause did not stop the transport");
  assert.equal(await page.evaluate("noteValues.textContent"), inspectedPitch);
  assert.ok(await page.evaluate("!noteLine.disabled"));
  await page.evaluate("noteLine.click()");
  assert.ok(await page.evaluate("document.activeElement === editor && player.paused"));
  assert.equal(await page.evaluate("editor.value.slice(editor.selectionStart, editor.selectionEnd)"),
    starter.split("\n")[selectedNote.line - 1]);
  await page.evaluate("dnaCanvas.focus({preventScroll: true})");
  await page.send("Input.dispatchKeyEvent", {type: "keyDown", key: "ArrowRight", code: "ArrowRight"});
  await page.send("Input.dispatchKeyEvent", {type: "keyUp", key: "ArrowRight", code: "ArrowRight"});
  assert.ok(await page.evaluate(`selectedNoteIndex === ${selectedNote.index + 1} && player.paused`));
  await page.send("Input.dispatchKeyEvent", {type: "keyDown", key: "Enter", code: "Enter"});
  await page.send("Input.dispatchKeyEvent", {type: "keyUp", key: "Enter", code: "Enter"});
  await until(() => page.evaluate("!player.paused"), "Enter on the timeline did not play the selected note");
  await page.evaluate("player.pause()");
  assert.equal(await page.evaluate("codeLineActions.getBoundingClientRect().width"), gutterWidth);
  // Gutter markers follow the analysis exactly: complex or faulty lines are marked, clean lines are not.
  assert.ok(await page.evaluate(`(() => {
    const expected = currentAnalysis.lines.filter(meta => meta.error || meta.heat >= 0.2).map(meta => meta.line);
    const marked = [...codeLineButtons.querySelectorAll('.complex, .fault')].map(row => Number(row.textContent));
    return JSON.stringify(expected.sort((a, b) => a - b)) === JSON.stringify(marked.sort((a, b) => a - b));
  })()`), "Analysis markers in the numbered editor gutter must match the analysis");
  const codeLine = await page.evaluate(`(() => {
    const note = currentAnalysis.timeline.find(event => event.time_s > 0 && event.line > 2);
    const button = document.querySelector('#code-line-actions button[data-line="' + note.line + '"]');
    if (!button) return null;
    button.scrollIntoView({block: "nearest"});
    const bounds = button.getBoundingClientRect();
    return {line: note.line, time: currentAnalysis.timeline.find(event => event.line === note.line).time_s,
      x: bounds.left + bounds.width / 2, y: bounds.top + bounds.height / 2};
  })()`);
  assert.ok(codeLine, "Code needs a Play control on each source line with a note");
  for (const type of ["mousePressed", "mouseReleased"]) {
    await page.send("Input.dispatchMouseEvent", {type, x: codeLine.x, y: codeLine.y,
      button: "left", clickCount: 1});
  }
  await until(() => page.evaluate(`!editor.hidden && !player.paused &&
    Math.abs(player.currentTime - ${codeLine.time}) < 0.3 &&
    Number(activeGutterRow?.dataset.line) === ${codeLine.line} && noteLine.textContent === "Line ${codeLine.line}" &&
    preview.children[${codeLine.line - 1}].classList.contains("is-active")`),
    "Clicking a Code line must play and highlight it in the editor");
  await page.evaluate("btnTransport.click()");
  await until(() => page.evaluate(`player.paused && activeCodeRow === preview.children[${codeLine.line - 1}]`),
    "Pausing must keep the selected Code line visible");
  const trackBeforeTheme = await page.evaluate(shared);
  const backgrounds = [];
  for (const name of ["field", "grid", "session", "wavetable", "spectrum"]) {
    await page.evaluate(chooseTheme(name));
    assert.equal(await page.evaluate(shared), trackBeforeTheme, "Changing theme replaced the generated audio");
    assert.ok(await page.evaluate(`!editor.hidden && player.paused &&
      activeCodeRow === preview.children[${codeLine.line - 1}]`),
      "Changing theme affected the selected line or playback");
    backgrounds.push(await page.evaluate(`Array.from(dnaCanvas.getContext('2d')
      .getImageData(dnaCanvas.width - 1, dnaCanvas.height - 1, 1, 1).data).join(",")`));
  }
  assert.equal(new Set(backgrounds).size, 5, "Each theme must repaint the timeline with its own palette");
  await page.evaluate(`(async () => {
    document.querySelector("#btn-loop").click();
    player.muted = true;
    player.currentTime = player.duration - 0.18;
    await player.play();
  })()`);
  assert.equal(await page.evaluate("document.querySelector('#btn-loop').getAttribute('aria-pressed')"), "true");
  await until(() => page.evaluate("!player.paused && player.currentTime < 1"),
    "Loop must restart the existing WAV without pausing");
  assert.equal(page.requests.length, 0, "Loop must not generate a replacement track");
  await page.evaluate("document.querySelector('#btn-loop').click()");
  assert.equal(await page.evaluate("player.loop"), false);
  await page.evaluate(`(async () => {
    const audio = document.querySelector("#track-player");
    const ended = new Promise(resolve => audio.addEventListener("ended", resolve, {once: true}));
    audio.muted = true;
    audio.playbackRate = 8;
    await audio.play();
    await ended;
  })()`);
  assert.ok(await page.evaluate("!editor.hidden && btnTransport.textContent === 'Play'"),
    "Finishing the track must preserve the editor and restore the Play label");

  await page.evaluate(submit);
  await until(() => page.requests.length, "Replacement request did not start");
  const [failed] = page.requests.splice(0, 1);
  await page.send("Fetch.fulfillRequest", {
    requestId: failed.requestId, responseCode: 500,
    responseHeaders: [{name: "Content-Type", value: "application/json"}],
    body: Buffer.from(JSON.stringify({error: {
      code: "generation_failed", message: "Не вдалося згенерувати трек. Спробуйте ще раз.",
    }})).toString("base64"),
  });
  await until(() => page.evaluate(enablement), "Failed request did not restore the button");
  assert.match(await page.evaluate(error), /Try again/);
  assert.match(await page.evaluate(label), /previous generation/);
  assert.equal(await page.evaluate(shared), previous);

  await page.evaluate(submit);
  await until(() => page.requests.length, "Network failure request did not start");
  const [disconnected] = page.requests.splice(0, 1);
  await page.send("Fetch.failRequest", {requestId: disconnected.requestId, errorReason: "Aborted"});
  await until(() => page.evaluate(enablement), "Network failure did not restore the button");
  assert.match(await page.evaluate(error), /Try again/);
  assert.equal(await page.evaluate(shared), previous);

  await page.evaluate(`${value} = " "; ${submit}`);
  await acceptRequest(page);
  await until(() => page.evaluate(enablement), "Blank input request did not finish");
  assert.match(await page.evaluate(error), /Enter some code or text/);
  assert.equal(await page.evaluate(value), " ");
  await page.evaluate(`${value} = "x".repeat(100001) + "\\n".repeat(2001); ${submit}`);
  await acceptRequest(page);
  await until(() => page.evaluate(enablement), "Overlimit request did not finish");
  assert.match(await page.evaluate(error), /100,000.*2,000/);
  assert.equal(await page.evaluate(`${value}.length`), 102002);

  await page.evaluate(`${value} = ("x".repeat(49) + "\\n").repeat(2000); ${submit}`);
  await acceptRequest(page);
  await until(() => page.evaluate(enablement), "Boundary input did not finish");
  assert.notEqual(await page.evaluate(shared), previous);
  assert.equal(await page.evaluate(error), "");
  const screenshotDir = process.env.CODEMUSIC_BROWSER_ARTIFACTS;
  if (screenshotDir) {
    const {data} = await page.send("Page.captureScreenshot", {format: "png"});
    writeFileSync(join(screenshotDir, "generated-track.png"), Buffer.from(data, "base64"));
  }

  const tryFile = contents => `(() => {
    const transfer = new DataTransfer();
    transfer.items.add(new File([${contents}], "private sample.py"));
    const picker = document.querySelector("#file-picker");
    picker.files = transfer.files;
    picker.dispatchEvent(new Event("change"));
  })()`;
  const beforeUpload = await page.evaluate(value);
  for (const contents of ['"a".repeat(103000)', '"é".repeat(50001)', '"x\\n".repeat(2001)']) {
    await page.evaluate(tryFile(contents));
    await until(() => page.evaluate(`${error}.includes("100,000")`), "Oversized file must show a local error");
    assert.equal(await page.evaluate(value), beforeUpload);
    await page.evaluate("clearError()");
  }
  await page.evaluate(tryFile("new Uint8Array([255])"));
  await until(() => page.evaluate(`${error}.includes("UTF-8")`), "Invalid UTF-8 must show a local error");
  assert.equal(await page.evaluate(value), beforeUpload);
  await page.evaluate(tryFile(`("x".repeat(49) + "\\r\\n").repeat(2000)`));
  await until(() => page.evaluate("uploadedFilename === 'private sample.py' && errorMessage.hidden"),
    "A valid CRLF file at the normalized byte limit must load");
  assert.equal(await page.evaluate(`${value}.length`), 100000);
  await page.evaluate(tryFile('"total = 0\\r\\nprint(total)\\r\\n"'));
  await until(() => page.evaluate(`${value}.startsWith("total = 0")`), "File did not load");
  assert.equal(await page.evaluate(value), "total = 0\nprint(total)\n");
  assert.equal(await page.evaluate("document.querySelector('#file-picker').value"), "");
  await page.evaluate(submit);
  const uploaded = await acceptRequest(page);
  function header(request, name) {
    return Object.entries(request.headers).find(([key]) => key.toLowerCase() === name.toLowerCase())?.[1];
  }
  assert.equal(new URL(uploaded.request.url).searchParams.has("filename"), false);
  assert.equal(header(uploaded.request, "x-source-filename"), "private%20sample.py");
  await until(() => page.evaluate(enablement), "File generation did not finish");
  assert.deepEqual(await page.evaluate(`(() => {
    const line = preview.firstElementChild;
    return [line.textContent, line.querySelector(".token.number").textContent];
  })()`), ["total = 0", "0"]);

  await page.send("Fetch.enable", {patterns: [
    {urlPattern: "*/api/v1/tracks*"}, {urlPattern: "*/api/v1/midi*"},
  ]});
  await page.evaluate(`document.querySelector("#language-select").value = "rust";
    document.querySelector("#btn-midi").click();`);
  await until(() => page.requests.length, "MIDI export did not start");
  const [midi] = page.requests.splice(0, 1);
  const midiUrl = new URL(midi.request.url);
  assert.equal(midiUrl.searchParams.has("lang"), false);
  assert.equal(midiUrl.searchParams.has("repeat"), false);
  assert.equal(header(midi.request, "x-source-filename"), "private%20sample.py");
  assert.equal(header(midi.request, "X-Beatcoden-Browser"), header(first.request, "X-Beatcoden-Browser"));
  assert.match(midi.request.postData, /^total = 0/);
  await page.send("Fetch.fulfillRequest", {
    requestId: midi.requestId, responseCode: 500,
    responseHeaders: [{name: "Content-Type", value: "application/json"}],
    body: Buffer.from(JSON.stringify({error: {code: "midi_failed"}})).toString("base64"),
  });
  await until(() => page.evaluate(`${error}.includes("Could not export MIDI")`),
    "MIDI failure was silent");
  await page.evaluate('document.querySelector("#btn-midi").click()');
  await acceptRequest(page);
  const midiPath = join(downloads, "beatcoden-score.mid");
  await until(() => existsSync(midiPath), "MIDI file did not download");
  assert.equal(readFileSync(midiPath).subarray(0, 4).toString(), "MThd");

  const trackBeforeBusy = await page.evaluate(shared);
  await page.evaluate("document.querySelector('[aria-label=\"Mute Drums\"]').click()");
  await until(() => page.requests.length, "A new source must request its own channels");
  const [unavailable] = page.requests.splice(0, 1);
  assert.equal(header(unavailable.request, "X-Source-Filename"), "private%20sample.py");
  await page.send("Fetch.fulfillRequest", {
    requestId: unavailable.requestId, responseCode: 500,
    responseHeaders: [{name: "Content-Type", value: "application/json"}],
    body: Buffer.from(JSON.stringify({error: {code: "generation_failed"}})).toString("base64"),
  });
  await until(() => page.evaluate(`document.querySelector('#mix-reset').disabled &&
    document.querySelector('#mix-status').textContent.includes("Original track restored") &&
    originalGain.gain.value === 1`), "A failed channel request should restore the original mix");
  assert.equal(await page.evaluate(shared), trackBeforeBusy);
  await page.evaluate(submit);
  await until(() => page.requests.length, "Replacement request did not start");
  const [rejected] = page.requests.splice(0, 1);
  await page.send("Fetch.fulfillRequest", {
    requestId: rejected.requestId, responseCode: 429,
    responseHeaders: [{name: "Content-Type", value: "application/json"}],
    body: Buffer.from(JSON.stringify({
      error: {code: "browser_render_in_progress"},
    })).toString("base64"),
  });
  await until(() => page.evaluate(enablement), "Rejected generation left the page busy");
  assert.match(await page.evaluate(error), /already generating in this browser/);
  assert.equal(await page.evaluate(shared), trackBeforeBusy);

  await page.evaluate(submit);
  await until(() => page.requests.length, "Crowded request did not start");
  const [crowded] = page.requests.splice(0, 1);
  await page.send("Fetch.fulfillRequest", {
    requestId: crowded.requestId, responseCode: 429,
    responseHeaders: [{name: "Content-Type", value: "application/json"}, {name: "Retry-After", value: "1"}],
    body: Buffer.from(JSON.stringify({
      error: {code: "render_capacity_exceeded"},
    })).toString("base64"),
  });
  await until(() => page.evaluate("document.querySelector('#status').textContent.includes('Waiting for a free slot')"),
    "A full server should show a wait, not an error");
  assert.equal(await page.evaluate(error), "");
  assert.equal(await page.evaluate(enablement), false);
  const waited = await acceptRequest(page);
  assert.equal(waited.request.postData, crowded.request.postData);
  await until(() => page.evaluate(`${enablement} && document.querySelector('#status').textContent === '' &&
    !btnTransport.disabled && !trackAnalysis.hidden`),
    "The retried generation did not finish");
  assert.equal(await page.evaluate(error), "");

  const clearedTrack = `!${hidden} && !emptyArrangement.hidden && btnTransport.disabled &&
    btnLoop.disabled && midiButton.disabled && shareCardButton.disabled && !player.hasAttribute('src') &&
    !download.hasAttribute('href') && !currentAnalysis && !noteRects.length &&
    !activeCodeRow && !codeLineButtons.querySelector('button') &&
    noteInspector.hidden && noteSelection.hidden && selectedNoteIndex === -1 && trackAnalysis.hidden`;
  const editorAndTimeline = `[editor.getBoundingClientRect().width, dnaCanvas.getBoundingClientRect().left,
    dnaCanvas.getBoundingClientRect().top + scrollY]`;
  const layout = await page.evaluate(editorAndTimeline);
  const outdatedTrack = `!trackAnalysis.hidden && !btnTransport.disabled && !midiButton.disabled &&
    player.src === download.href && player.src === finishedTrack.url && currentAnalysis &&
    trackLabel.textContent.includes('Outdated') && noteLine.disabled && !activeCodeRow &&
    !codeLineButtons.querySelector('button')`;
  await page.evaluate("langSelect.value = 'python'; langSelect.dispatchEvent(new Event('change'))");
  assert.ok(await page.evaluate(outdatedTrack), "Changing language must mark the current track outdated");
  await page.evaluate(chooseExample("ruby"));
  assert.match(await page.evaluate(value), /curate_vinyl_crate/);
  assert.ok(await page.evaluate(clearedTrack), "Selecting a new example must clear the previous track");
  assert.deepEqual(await page.evaluate(editorAndTimeline), layout, "Selecting an example moved the panels");

  await page.evaluate(submit);
  await acceptRequest(page);
  await until(() => page.evaluate("!btnTransport.disabled && emptyArrangement.hidden"),
    "The new example did not produce playable audio and notes");
  assert.deepEqual(await page.evaluate(editorAndTimeline), layout, "The new track moved the panels");
  await page.evaluate("player.play()");
  const beforeEdit = await page.evaluate("[player.src, currentAnalysis.quality.score]");
  await page.evaluate(`editor.value += "\\nputs 7"; editor.dispatchEvent(new Event('input'))`);
  assert.ok(await page.evaluate(outdatedTrack), "Editing must keep the previous track available");
  assert.equal(await page.evaluate("player.paused"), false);
  assert.deepEqual(await page.evaluate("[player.src, currentAnalysis.quality.score]"), beforeEdit);
  await page.evaluate("editor.value = finishedTrack.submittedText; editor.dispatchEvent(new Event('input'))");
  assert.ok(await page.evaluate("!noteLine.disabled && !trackLabel.textContent && !!codeLineButtons.querySelector('button')"));
  await page.evaluate(`editor.value += "\\nputs 7"; editor.dispatchEvent(new Event('input'))`);
  assert.equal(page.requests.length, 0, "Editing the source must wait for a manual generation");
  assert.deepEqual(await page.evaluate(editorAndTimeline), layout, "Editing the source moved the timeline");
  await page.evaluate(submit);
  await until(() => page.requests.length, "Pending render did not reach the server");
  await page.evaluate(`window.editedRequest = activeRequest;
    editor.value += "\\nputs 8"; editor.dispatchEvent(new Event('input'))`);
  assert.ok(await page.evaluate("editedRequest.controller.signal.aborted && !activeRequest && !generateButton.disabled"));
  assert.ok(await page.evaluate(outdatedTrack), "Cancelling a pending render must retain the previous track");
  page.requests.length = 0;
  await page.evaluate(submit);
  await until(() => page.requests.length, "Pending render did not reach the server");
  await page.evaluate("window.clearedRequest = activeRequest; document.querySelector('#btn-clear-code').click()");
  assert.ok(await page.evaluate(clearedTrack), "Clear must empty the Arrangement and stop playback");
  assert.deepEqual(await page.evaluate(editorAndTimeline), layout, "Clear moved the panels");
  assert.equal(await page.evaluate(value), "");
  assert.ok(await page.evaluate("clearedRequest.controller.signal.aborted && !activeRequest && !generateButton.disabled"));
  page.requests.length = 0;

  await page.send("Page.navigate", {url: origin + "/healthz"});
  await until(() => page.evaluate("location.pathname === '/healthz'"), "Navigation did not finish");
  await page.evaluate("history.back()");
  await until(() => page.evaluate("!!document.querySelector('#track-form')"), "Form did not reopen");
  assert.equal(await page.evaluate(theme), "spectrum");
  assert.equal(await page.evaluate(value), starter);
  assert.equal(await page.evaluate(hidden), true);
  assert.equal(await other.evaluate(value), starter);
  assert.equal(await other.evaluate(hidden), true);
  await other.evaluate(`${value} = "a different session"; ${submit}`);
  const otherRequest = await acceptRequest(other);
  assert.equal(header(otherRequest.request, "X-Beatcoden-Browser"),
    header(first.request, "X-Beatcoden-Browser"));
  await until(() => other.evaluate(enablement), "Other tab did not finish");
  assert.equal(await other.evaluate(hidden), false);
  assert.equal(await page.evaluate(hidden), true);
  await other.send("Page.reload");
  await until(() => other.evaluate(`!!document.querySelector('#track-form') && ${hidden}`),
    "Reload did not reset the other tab");
  assert.equal(await other.evaluate(value), starter);

  await page.evaluate(`(() => {
    Object.defineProperty(navigator, "clipboard", {value: undefined, configurable: true});
    const transfer = new DataTransfer();
    transfer.items.add(new File(["value = 42"], "example.rb", {type: "text/plain"}));
    const picker = document.querySelector("#file-picker");
    picker.files = transfer.files;
    picker.dispatchEvent(new Event("change"));
  })()`);
  await until(() => page.evaluate("fileBadge.textContent === 'example.rb'"), "Ruby file did not load");
  assert.match(await page.evaluate("generationPreview.textContent"), /Ruby.*Jazz-Hop/);
  await page.evaluate(submit);
  await acceptRequest(page);
  await until(() => page.evaluate("currentAnalysis?.language === 'ruby' && !currentAnalysis.repeat"),
    "Ruby track did not generate");
  const wavDigest = `(async () => {
    const bytes = await (await fetch(player.src)).arrayBuffer();
    return Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", bytes)));
  })()`;
  const beforeShare = await page.evaluate(wavDigest);
  await page.evaluate("shareLinkButton.click()");
  await until(() => page.evaluate("location.hash.startsWith('#s=')"), "Share link was not created");
  await other.send("Page.bringToFront");
  await other.send("Page.navigate", {url: await page.evaluate("location.href")});
  const replay = await acceptRequest(other);
  assert.equal(header(replay.request, "X-Source-Filename"), "example.rb");
  assert.equal(new URL(replay.request.url).searchParams.has("repeat"), false);
  await until(() => other.evaluate("currentAnalysis?.language === 'ruby' && !currentAnalysis.repeat"),
    "Share replay did not restore the Ruby track");
  assert.deepEqual(await other.evaluate(wavDigest), beforeShare);
  await until(() => other.evaluate(`!btnTransport.disabled &&
    codeLineButtons.querySelectorAll('button[tabindex="0"]').length === 1`),
    "Playable gutter should use one tab stop");

  await page.send("Page.bringToFront");
  await page.send("Fetch.enable", {patterns: [
    {urlPattern: "*/api/v1/tracks"}, {urlPattern: "*/api/v1/tracks?*"},
    {urlPattern: "*/api/v1/analyze"}, {urlPattern: "*/api/v1/analyze?*"},
  ]});
  await page.evaluate(`document.querySelector('#btn-clear-code').click();
    editor.value = 'SELECT 1;'; editor.dispatchEvent(new Event('input'));
    ${submit}`);
  await until(() => page.requests.length >= 2, "WAV and analysis did not start");
  const blockedAnalysis = page.requests.find(item => new URL(item.request.url).pathname.endsWith("/analyze"));
  const readyAudio = page.requests.find(item => new URL(item.request.url).pathname.endsWith("/tracks"));
  page.requests.length = 0;
  await page.send("Fetch.continueRequest", {requestId: readyAudio.requestId});
  await until(() => page.evaluate("!btnTransport.disabled && trackAnalysis.hidden"),
    "Ready WAV must play while analysis is pending");
  const withoutAnalysis = await page.evaluate(shared);
  await page.send("Fetch.fulfillRequest", {
    requestId: blockedAnalysis.requestId, responseCode: 429,
    responseHeaders: [{name: "Content-Type", value: "application/json"}],
    body: Buffer.from('{"error":{"code":"analysis_capacity_exceeded"}}').toString("base64"),
  });
  await until(() => page.evaluate("!retryAnalysis.hidden"), "Analysis error should show retry");
  await page.evaluate("retryAnalysis.click()");
  await until(() => page.requests.length, "Retry did not start analysis");
  const [retry] = page.requests.splice(0, 1);
  assert.match(retry.request.url, /\/analyze$/);
  await page.send("Fetch.continueRequest", {requestId: retry.requestId});
  await until(() => page.evaluate("currentAnalysis?.language === 'sql'"), "Retry did not load SQL notes");
  assert.equal(await page.evaluate(shared), withoutAnalysis);
  await until(() => page.evaluate("/^[1-9][0-9,]*$/.test(document.querySelector('#track-count').textContent)"),
    "The header should show how many tracks were generated");
  assert.ok(await page.evaluate("Boolean(document.querySelector('header .live-stats #track-count + *, header .live-stats .track-count + .online-count'))"),
    "Tracks should sit to the left of Online");
} finally {
  socket.close();
}
