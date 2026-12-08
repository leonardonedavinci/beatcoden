import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInContext, runInNewContext } from "node:vm";

const page = readFileSync("src/codemusic/web/static/index.html", "utf8");
const script = page.match(/<script>([\s\S]*?)<\/script>/)?.[1];
assert.ok(script, "Page script is missing");

function element() {
  return {
    value: "", defaultValue: "", textContent: "", hidden: true, disabled: true,
    setAttribute() {}, removeAttribute() {}, addEventListener() {}, pause() {}, load() {},
  };
}

const requests = [];
let respond = () => { throw new Error("Unexpected request"); };
const context = {
  document: { getElementById: element },
  window: { addEventListener() {} },
  AbortController, URL, Headers, TextEncoder, TextDecoder,
  fetch(url, options) {
    requests.push({url, options});
    return respond(url, options);
  },
};
runInNewContext(script, context);
const {parseGithubSource, fetchGithubSource, resolveGithubPin, githubShareFragment,
  parseGithubShareHash} = context;
const githubMessages = runInContext("githubMessages", context);
const plain = value => JSON.parse(JSON.stringify(value));
const sha = "0123456789abcdef0123456789abcdef01234567";
const otherSha = "fedcba9876543210fedcba9876543210fedcba98";

// URL parsing
const appPy = {kind: "repo", owner: "octo-cat", repo: "hello.world", ref: "main",
  path: "src/app.py", filename: "app.py"};
for (const url of [
  "https://github.com/octo-cat/hello.world/blob/main/src/app.py",
  "  https://github.com/octo-cat/hello.world/blob/main/src/app.py?plain=1#L10-L20  ",
  "github.com/octo-cat/hello.world/blob/main/src/app.py",
  "https://www.github.com/octo-cat/hello.world/raw/main/src/app.py",
  "https://raw.githubusercontent.com/octo-cat/hello.world/main/src/app.py",
  "https://raw.githubusercontent.com/octo-cat/hello.world/refs/heads/main/src/app.py",
]) {
  assert.deepEqual(plain(parseGithubSource(url)), appPy, url);
}
assert.equal(parseGithubSource("https://github.com/o/r/blob/v1.0/my%20file.rb").filename, "my file.rb");
assert.equal(parseGithubSource(`https://github.com/o/r/blob/${sha}/a.go`).ref, sha);

const gist = {kind: "gist", id: "aa5a315d61ae9438b18d", revision: "", file: "", anchor: ""};
assert.deepEqual(plain(parseGithubSource("https://gist.github.com/someone/aa5a315d61ae9438b18d")), gist);
assert.deepEqual(plain(parseGithubSource("gist.github.com/aa5a315d61ae9438b18d")), gist);
assert.deepEqual(plain(parseGithubSource("AA5A315D61AE9438B18D")), gist);
assert.deepEqual(plain(parseGithubSource("https://gist.github.com/someone/aa5a315d61ae9438b18d#file-hello_world-py")),
  {...gist, anchor: "hello_world-py"});
assert.deepEqual(plain(parseGithubSource(`https://gist.github.com/someone/aa5a315d61ae9438b18d/${sha}`)),
  {...gist, revision: sha});
assert.deepEqual(plain(parseGithubSource(
  `https://gist.githubusercontent.com/someone/aa5a315d61ae9438b18d/raw/${sha}/hello.py`)),
  {...gist, revision: sha, file: "hello.py"});

for (const url of [
  "", "not a link", "javascript:alert(1)", "ftp://github.com/o/r/blob/main/a.py",
  "https://example.com/o/r/blob/main/a.py", "https://github.com.evil.test/o/r/blob/main/a.py",
  "https://user:secret@github.com/o/r/blob/main/a.py", "https://github.com:8443/o/r/blob/main/a.py",
  "https://github.com/o/r", "https://github.com/o/r/tree/main/src", "https://github.com/o/r/blob/main",
  "https://github.com/-o/r/blob/main/a.py", "https://github.com/o/r/blob/main/%2e%2e/secret",
  "https://github.com/o/r/blob/main/a%2Fb.py", "https://raw.githubusercontent.com/o/r/main",
  "https://gist.github.com/someone", "https://gist.github.com/someone/aa5a315d61ae9438b18d/not-a-sha",
  "https://api.github.com/gists/aa5a315d61ae9438b18d",
]) {
  assert.equal(parseGithubSource(url), null, url);
}

// Short share links carry the pinned file plus the same settings as #s= links.
const ghHash = githubShareFragment({scheme: "gh", path: `octo-cat/hello.world/${sha}/src/my%20app.py`},
  {lang: "python", repeat: true});
assert.equal(ghHash, `#gh=1.python.1.octo-cat/hello.world/${sha}/src/my%20app.py`);
assert.deepEqual(plain(parseGithubShareHash(ghHash)), {
  target: {kind: "repo", owner: "octo-cat", repo: "hello.world", ref: sha, path: "src/my app.py",
    filename: "my app.py"},
  lang: "python", repeat: true,
});
const gistHash = githubShareFragment({scheme: "gist", path: `aa5a315d61ae9438b18d/${sha}/hello.py`},
  {lang: "auto", repeat: false});
assert.deepEqual(plain(parseGithubShareHash(gistHash)), {
  target: {kind: "gist", id: "aa5a315d61ae9438b18d", revision: sha, file: "hello.py", anchor: ""},
  lang: "auto", repeat: false,
});
for (const hash of [
  "#gh=1.auto.0.o/r/main/a.py", "#gh=2.auto.0.o/r/" + sha + "/a.py", "#gh=1.auto.2.o/r/" + sha + "/a.py",
  "#gh=1.auto.0.o/r/" + sha, "#gh=1.auto.0.o/r/" + sha + "//a.py", "#gh=1.auto.0.o/r/" + sha + "/%2e%2e/a",
  "#gist=1.auto.0.aa5a315d61ae9438b18d/hello.py", "#gist=1.auto.0.nothex!/" + sha + "/a.py",
  "#s=3.auto.0..abc",
]) {
  assert.equal(parseGithubShareHash(hash), null, hash);
}

// Fetching enforces the limits before any text reaches the editor.
function streamResponse(chunks, init = {}) {
  let pulled = 0;
  let cancelled = false;
  const body = new ReadableStream({
    pull(controller) {
      const chunk = typeof chunks === "function" ? chunks(pulled) : chunks[pulled];
      pulled++;
      if (chunk === undefined) controller.close();
      else controller.enqueue(new TextEncoder().encode(chunk));
    },
    cancel() { cancelled = true; },
  }, {highWaterMark: 0});
  const response = new Response(body, init);
  return {response, stats: () => ({pulled, cancelled})};
}

async function rejectsWith(promise, message) {
  await assert.rejects(promise, error => error.message === message && error.display === true);
}

const target = parseGithubSource("https://github.com/octo-cat/hello.world/blob/main/src/app.py");
respond = async () => new Response("﻿print(1)\r\nprint(2)\r\n");
const loaded = await fetchGithubSource(target);
assert.equal(loaded.text, "print(1)\nprint(2)\n");
assert.equal(loaded.filename, "app.py");
assert.deepEqual(plain(loaded.origin),
  {kind: "repo", owner: "octo-cat", repo: "hello.world", ref: "main", path: "src/app.py"});
assert.equal(requests.at(-1).url, "https://raw.githubusercontent.com/octo-cat/hello.world/main/src/app.py");
assert.equal(requests.at(-1).options.credentials, "omit");

const declared = streamResponse(["x"], {headers: {"Content-Length": "500000"}});
respond = async () => declared.response;
await rejectsWith(fetchGithubSource(target), githubMessages.tooLarge);
assert.equal(declared.stats().pulled, 0, "A declared oversize body must not be read");
assert.equal(declared.stats().cancelled, true);

const endless = streamResponse(() => "x".repeat(16384));
respond = async () => endless.response;
await rejectsWith(fetchGithubSource(target), githubMessages.tooLarge);
assert.ok(endless.stats().pulled <= 8, "Reading must stop right after the byte limit");
assert.equal(endless.stats().cancelled, true, "An oversize download must be cancelled");

respond = async () => new Response("x\n".repeat(2001));
await rejectsWith(fetchGithubSource(target), githubMessages.tooLarge);
respond = async () => new Response(("x".repeat(48) + "\r\n").repeat(2000));
assert.equal((await fetchGithubSource(target)).text.length, 98000);
respond = async () => new Response("é".repeat(50001));
await rejectsWith(fetchGithubSource(target), githubMessages.tooLarge);
respond = async () => new Response(new Uint8Array([0x70, 0xff, 0x70]));
await rejectsWith(fetchGithubSource(target), githubMessages.notText);

for (const [status, message] of [[404, githubMessages.notFound], [403, githubMessages.rateLimited],
  [429, githubMessages.rateLimited], [500, "GitHub answered with HTTP 500. Try again."]]) {
  respond = async () => new Response("{}", {status});
  await rejectsWith(fetchGithubSource(target), message);
}
respond = async () => { throw new TypeError("Failed to fetch"); };
await rejectsWith(fetchGithubSource(target), githubMessages.network);
respond = async () => ({ok: true, status: 200, url: "https://evil.test/a.py", headers: new Headers(),
  body: null, arrayBuffer: async () => new ArrayBuffer(0)});
await rejectsWith(fetchGithubSource(target), githubMessages.network);
const aborted = new AbortController();
aborted.abort();
respond = async (url, options) => { throw options.signal.reason; };
await assert.rejects(fetchGithubSource(target, aborted.signal), error => error.display !== true);

// Gists come from the API; the first file, a named file or the #file- anchor is used.
const gistBody = (files, extra = {}) => new Response(JSON.stringify({
  id: "aa5a315d61ae9438b18d", files, history: [{version: sha}, {version: otherSha}], ...extra,
}));
const gistFiles = {
  "a.py": {filename: "a.py", size: 9, truncated: false, content: "print(1)\n"},
  "hello_world.rb": {filename: "hello_world.rb", size: 7, truncated: false, content: "puts 1\n"},
};
respond = async () => gistBody(gistFiles);
const firstFile = await fetchGithubSource(parseGithubSource("https://gist.github.com/u/aa5a315d61ae9438b18d"));
assert.equal(requests.at(-1).url, "https://api.github.com/gists/aa5a315d61ae9438b18d");
assert.equal(requests.at(-1).options.headers.Accept, "application/vnd.github+json");
assert.deepEqual(plain(firstFile), {text: "print(1)\n", filename: "a.py",
  origin: {kind: "gist", id: "aa5a315d61ae9438b18d", revision: sha, file: "a.py"}});
for (const anchor of ["#file-hello_world-rb", "#file-hello_world-rb-L1", "#file-hello_world-rb-L1-L2"]) {
  const picked = await fetchGithubSource(parseGithubSource(
    "https://gist.github.com/u/aa5a315d61ae9438b18d" + anchor));
  assert.equal(picked.filename, "hello_world.rb", anchor);
}
await rejectsWith(fetchGithubSource(parseGithubSource(
  "https://gist.github.com/u/aa5a315d61ae9438b18d#file-missing-py")), githubMessages.gistNoFile);
const pinnedGist = parseGithubShareHash(gistHash).target;
await fetchGithubSource({...pinnedGist, file: "hello_world.rb"});
assert.equal(requests.at(-1).url, `https://api.github.com/gists/aa5a315d61ae9438b18d/${sha}`);
respond = async () => gistBody({"big.py": {filename: "big.py", size: 2000000, truncated: true, content: ""}});
await rejectsWith(fetchGithubSource(parseGithubSource("aa5a315d61ae9438b18d")), githubMessages.tooLarge);
respond = async () => gistBody({"lines.py": {filename: "lines.py", size: 4002, content: "x\n".repeat(2001)}});
await rejectsWith(fetchGithubSource(parseGithubSource("aa5a315d61ae9438b18d")), githubMessages.tooLarge);
respond = async () => gistBody({}, {});
await rejectsWith(fetchGithubSource(parseGithubSource("aa5a315d61ae9438b18d")), githubMessages.gistNoFile);

// Pinning a share link resolves the branch to a commit and checks the file did not change.
requests.length = 0;
assert.deepEqual(plain(await resolveGithubPin({...appPy, ref: sha}, "same")),
  {scheme: "gh", path: `octo-cat/hello.world/${sha}/src/app.py`});
assert.equal(requests.length, 0, "A commit SHA needs no lookup");

respond = async (url) => new Response(url.startsWith("https://api.github.com/") ? sha + "\n" : "same");
assert.deepEqual(plain(await resolveGithubPin(appPy, "same")),
  {scheme: "gh", path: `octo-cat/hello.world/${sha}/src/app.py`});
assert.deepEqual(requests.map(request => request.url), [
  "https://api.github.com/repos/octo-cat/hello.world/commits/main",
  `https://raw.githubusercontent.com/octo-cat/hello.world/${sha}/src/app.py`,
]);
assert.equal(requests[0].options.headers.Accept, "application/vnd.github.sha");
assert.equal(await resolveGithubPin(appPy, "edited upstream"), null, "A moved branch must not be pinned");
respond = async () => new Response("{}", {status: 422});
await assert.rejects(resolveGithubPin(appPy, "same"));

assert.deepEqual(plain(await resolveGithubPin(firstFile.origin, firstFile.text)),
  {scheme: "gist", path: `aa5a315d61ae9438b18d/${sha}/a.py`});
assert.equal(await resolveGithubPin({...firstFile.origin, revision: ""}, firstFile.text), null);

assert.ok(requests.every(({url}) => ["raw.githubusercontent.com", "api.github.com"].includes(new URL(url).hostname)),
  "Only GitHub's raw and API hosts may be fetched");
