<div align="center">

<h1><a href="docs/branding/README.md"><img src="docs/branding/backgrounds/beatcoden-black-3840-compact.png" alt="beatcoden" width="384"></a></h1>

**Paste code, hear it as a track.**

Every language gets its own genre. The shape of your code writes the melody,<br>
and its quality decides how clean it sounds.

### [▶ Try it at beatcoden.com](https://beatcoden.com)

[![CI](https://github.com/leonardonedavinci/beatcoden/actions/workflows/ci.yml/badge.svg)](https://github.com/leonardonedavinci/beatcoden/actions/workflows/ci.yml)
[![License: all rights reserved](https://img.shields.io/badge/license-all%20rights%20reserved-lightgrey.svg)](LICENSE)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776ab.svg)
![Languages: 42 + plain text](https://img.shields.io/badge/languages-42%20%2B%20plain%20text-orange.svg)

**English** · [Українська](README.uk.md)

<br>

<img src="docs/images/studio.jpg" alt="The studio: Python code on the left; the arrangement, player, export buttons, note timeline and code verdict on the right" width="900">

</div>

## Listen to sample tracks

These full-length MP3s come from the studio's built-in code examples. To change the code and make your own version, load the same example from **Examples** at [beatcoden.com](https://beatcoden.com).

| Track | Language | Genre | Listen |
|---|---|---|---|
| Rainy cafe | Python | Lo-Fi Beats | [MP3 · 42 s](docs/tracks/rainy-cafe.mp3?raw=true) |
| Neon highway | C# | Outrun Synthwave | [MP3 · 33 s](docs/tracks/neon-highway.mp3?raw=true) |
| Reactor core | Rust | Industrial DarkSynth | [MP3 · 33 s](docs/tracks/reactor-core.mp3?raw=true) |

## What it does

- **Any code becomes a track.** Paste it, open a file, drop it on the editor, or load one from a public GitHub repo or gist.
- **Every language has its own sound.** Python plays Lo-Fi Beats, Rust plays Cyberpunk DarkSynth, Assembly plays 8-bit Chiptune, SQL plays Berlin Ambient. [See all of them.](#languages-and-genres)
- **Same code, same track.** The SHA-256 of your input is the only source of randomness, so a file always sounds the same.
- **Code quality changes the sound.** Clean code grooves. Tangled branches, deep nesting and syntax errors detune the instruments, add dissonance and make the beat stumble. You also get a one-line verdict. It is a joke about the code, never about the person who wrote it.
- **A small studio around it.** A note timeline where you can click a note to play from its line, five themes, looping, and export to **WAV**, **MIDI** and a **PNG** card. Share links rebuild the same track.
- **Mix below the timeline.** Drag the drums, bass, melody and chords knobs. Hold Shift for finer control or double-click to return to 100%. M mutes a channel and S solos it. The first adjustment requests separate channels for the generated source. Further changes happen in your browser. **Mix WAV** saves your mix and **Reset mix** restores the original. MIDI and Share use the original arrangement.
- **Code DNA.** Click the artwork next to Track analysis to open it and save a 1200×1200 PNG. Your browser draws the cover from code structure and notes. The image contains no source text or filename.
- **Your code stays data.** It is never executed and never stored. [Details below.](#privacy)

## How code becomes music

The lead melody walks through your file line by line. Everything around it comes from the language and the code's hash.

| Musical element | Comes from |
|---|---|
| Genre, sound kit, tempo range | The language, chosen by you or auto-detected |
| Key, scale, chord progression, groove | The SHA-256 of the code |
| Exact tempo | The hash plus how dense the code is with symbols |
| Lead melody | Each non-blank line, in order, becomes a note |
| Pitch | Nesting depth on top of the bar's chord |
| Note length | Line length |
| Accents | Keywords and definitions |
| Softer, lower notes | Comments |
| Stereo position | The line's hash, wider for branches |
| Bassline, percussion | The code's vocabulary of identifiers |
| Track length, 8 to 90 seconds | The number of non-blank lines |
| Detune, dissonance, stumbling beat | Low quality: cognitive complexity, hot spots and syntax errors |

Code is parsed with [tree-sitter](https://tree-sitter.github.io/) and never run. The quality score combines SonarSource-style cognitive complexity, syntax errors, and naming and code-smell heuristics. Audio is rendered on the server by a NumPy and SciPy synthesizer, with sample kits for drums and acoustic instruments. Output is 44.1 kHz, 16-bit stereo.

## Languages and genres

42 languages plus plain text, grouped by mood. Pick a language yourself, or let the studio detect it.

<table>
<tr><th colspan="4" align="left">🌙 Chill and ambient</th></tr>
<tr><td><img src="https://cdn.simpleicons.org/python/FF7536" width="14" height="14" alt=""> Python</td><td>Lo-Fi Beats</td><td><img src="https://cdn.simpleicons.org/ruby/FF7536" width="14" height="14" alt=""> Ruby</td><td>Jazz-Hop / City Pop</td></tr>
<tr><td><img src="https://cdn.simpleicons.org/markdown/FF7536" width="14" height="14" alt=""> Markdown</td><td>Vapor-Chill</td><td>SQL</td><td>Berlin Ambient</td></tr>
<tr><td><img src="https://cdn.simpleicons.org/r/FF7536" width="14" height="14" alt=""> R</td><td>Generative Ambient</td><td><img src="https://cdn.simpleicons.org/json/FF7536" width="14" height="14" alt=""> JSON</td><td>Data Ambient</td></tr>
<tr><td><img src="https://cdn.simpleicons.org/yaml/FF7536" width="14" height="14" alt=""> YAML</td><td>Data Ambient</td><td><img src="https://cdn.simpleicons.org/toml/FF7536" width="14" height="14" alt=""> TOML</td><td>Data Ambient</td></tr>
<tr><td>INI</td><td>Minimal Dub</td><td><img src="https://cdn.simpleicons.org/html5/FF7536" width="14" height="14" alt=""> HTML</td><td>Ambient Pulse</td></tr>
<tr><th colspan="4" align="left">🪩 House, techno and disco</th></tr>
<tr><td><img src="https://cdn.simpleicons.org/javascript/FF7536" width="14" height="14" alt=""> JavaScript</td><td>French House</td><td><img src="https://cdn.simpleicons.org/typescript/FF7536" width="14" height="14" alt=""> TypeScript</td><td>Melodic Techno</td></tr>
<tr><td><img src="https://cdn.simpleicons.org/react/FF7536" width="14" height="14" alt=""> TSX</td><td>Melodic Techno</td><td><img src="https://cdn.simpleicons.org/go/FF7536" width="14" height="14" alt=""> Go</td><td>Minimal Techno</td></tr>
<tr><td><img src="https://cdn.simpleicons.org/php/FF7536" width="14" height="14" alt=""> PHP</td><td>Italo-Disco</td><td><img src="https://cdn.simpleicons.org/css/FF7536" width="14" height="14" alt=""> CSS</td><td>Nu-Disco / Synth-Pop</td></tr>
<tr><td><img src="https://cdn.simpleicons.org/sass/FF7536" width="14" height="14" alt=""> SCSS</td><td>Nu-Disco / Synthwave</td><td>Plain text</td><td>Melodic Techno</td></tr>
<tr><td><img src="https://cdn.simpleicons.org/sap/FF7536" width="14" height="14" alt=""> ABAP</td><td>90s Eurodance</td><td></td><td></td></tr>
<tr><th colspan="4" align="left">🌆 Synthwave and dark synth</th></tr>
<tr><td><img src="https://cdn.simpleicons.org/rust/FF7536" width="14" height="14" alt=""> Rust</td><td>Cyberpunk DarkSynth</td><td><img src="https://cdn.simpleicons.org/dotnet/FF7536" width="14" height="14" alt=""> C#</td><td>Outrun Synthwave</td></tr>
<tr><td><img src="https://cdn.simpleicons.org/lua/FF7536" width="14" height="14" alt=""> Lua</td><td>16-bit Synthwave</td><td><img src="https://cdn.simpleicons.org/solidity/FF7536" width="14" height="14" alt=""> Solidity</td><td>Crypto DarkSynth</td></tr>
<tr><td><img src="https://cdn.simpleicons.org/c/FF7536" width="14" height="14" alt=""> C</td><td>80s Electro</td><td><img src="https://cdn.simpleicons.org/zig/FF7536" width="14" height="14" alt=""> Zig</td><td>Industrial Electro</td></tr>
<tr><th colspan="4" align="left">🎻 Cinematic and symphonic</th></tr>
<tr><td><img src="https://cdn.simpleicons.org/openjdk/FF7536" width="14" height="14" alt=""> Java</td><td>Cinematic Synth</td><td><img src="https://cdn.simpleicons.org/cplusplus/FF7536" width="14" height="14" alt=""> C++</td><td>Symphonic Prog</td></tr>
<tr><td><img src="https://cdn.simpleicons.org/scala/FF7536" width="14" height="14" alt=""> Scala</td><td>Symphonic Synth</td><td><img src="https://cdn.simpleicons.org/fortran/FF7536" width="14" height="14" alt=""> Fortran</td><td>Retro Sci-Fi Synth</td></tr>
<tr><td><img src="https://cdn.simpleicons.org/julia/FF7536" width="14" height="14" alt=""> Julia</td><td>Cosmic Data Arp</td><td></td><td></td></tr>
<tr><th colspan="4" align="left">🕹️ Chiptune</th></tr>
<tr><td>Assembly</td><td>8-bit Chiptune</td><td>COBOL</td><td>Mainframe Chiptune</td></tr>
<tr><th colspan="4" align="left">🥁 Breaks and drum and bass</th></tr>
<tr><td><img src="https://cdn.simpleicons.org/gnubash/FF7536" width="14" height="14" alt=""> Bash / Shell</td><td>Liquid DnB</td><td><img src="https://cdn.simpleicons.org/docker/FF7536" width="14" height="14" alt=""> Dockerfile</td><td>Liquid DnB</td></tr>
<tr><td><img src="https://cdn.simpleicons.org/terraform/FF7536" width="14" height="14" alt=""> Terraform / HCL</td><td>Atmospheric DnB</td><td>PowerShell</td><td>Tech Breakbeat</td></tr>
<tr><td><img src="https://cdn.simpleicons.org/perl/FF7536" width="14" height="14" alt=""> Perl</td><td>90s Acid Breakbeat</td><td></td><td></td></tr>
<tr><th colspan="4" align="left">🧠 IDM and future garage</th></tr>
<tr><td><img src="https://cdn.simpleicons.org/haskell/FF7536" width="14" height="14" alt=""> Haskell</td><td>IDM Counterpoint</td><td><img src="https://cdn.simpleicons.org/clojure/FF7536" width="14" height="14" alt=""> Clojure / Lisp</td><td>IDM Pluck</td></tr>
<tr><td><img src="https://cdn.simpleicons.org/elixir/FF7536" width="14" height="14" alt=""> Elixir</td><td>IDM Crystal Pluck</td><td><img src="https://cdn.simpleicons.org/kotlin/FF7536" width="14" height="14" alt=""> Kotlin</td><td>Future Garage</td></tr>
<tr><td><img src="https://cdn.simpleicons.org/swift/FF7536" width="14" height="14" alt=""> Swift</td><td>Future Garage</td><td><img src="https://cdn.simpleicons.org/dart/FF7536" width="14" height="14" alt=""> Dart</td><td>Future Garage</td></tr>
</table>

## Privacy

- **Your code is never executed.** It is not imported, evaluated or passed to a subprocess. It is only read as text.
- **Nothing is stored.** There is no database and the server writes no files. Your code and the track exist only while the request is being handled. Server logs record events and timings, not code.
- **Share links carry the code in the URL fragment** (after `#`). Browsers do not send that part to the server.
- **GitHub import runs in your browser.** The file comes straight from GitHub to your browser and is then sent like pasted code.
- **The "Online" counter** uses a random ID kept in your browser. The server holds it in memory for 90 seconds.

## Development

These notes are for the maintainers and for anyone with written permission.

```bash
uv sync --locked --extra dev
uv run --locked --no-sync codemusic --warmup-grammars     # one-time grammar download
uv run --locked --no-sync uvicorn codemusic.api.app:app --no-access-log --reload
uv run --locked --no-sync pytest
uv run --locked --no-sync ruff check .
```

The browser tests need Node 22 and Chrome. Point `CODEMUSIC_CHROME` at the Chrome executable to run them.

The core in `src/codemusic/core/` turns text into music and knows nothing about HTTP. The API and CLI are thin adapters around it. A few rules keep the project honest: user code is data, the same input gives the same track, and nothing is stored. The HTTP contract is in [`docs/openapi.yaml`](docs/openapi.yaml), and deployment is described in [`deploy/README.md`](deploy/README.md). The design notes in [`docs/`](docs/) are written in Ukrainian:

- [`docs/architecture-map.md`](docs/architecture-map.md) shows how the repository is built
- [`docs/roadmap.md`](docs/roadmap.md) lists the steps and what is next
- [`docs/adr/`](docs/adr/) records the architecture decisions
- [Primary logo](docs/branding/README.md) includes the approved artwork, colors and spacing

## Feedback

Bug reports and ideas are welcome in [Issues](https://github.com/leonardonedavinci/beatcoden/issues). Please report security problems privately through [GitHub's vulnerability reporting](https://github.com/leonardonedavinci/beatcoden/security/advisories/new), not in a public issue.

Want to work on beatcoden? Open a [collaboration request](https://github.com/leonardonedavinci/beatcoden/issues/new?template=collaboration_request.yml). Only invited collaborators can open pull requests.

Enjoying beatcoden? [Buy it a synth on Ko-fi](https://ko-fi.com/beatcoden) 🎹 It pays for the servers.

## License

Copyright (c) 2026 leonardonedavinci. **All rights reserved.**

The code is published so you can read it. Copying, installing, running, hosting, modifying or distributing it, in whole or in part, needs written permission. To use beatcoden, open [beatcoden.com](https://beatcoden.com).

[`LICENSE`](LICENSE) has the exact terms. Third-party components keep their own licenses: the samples are [CC0 1.0](src/codemusic/core/samples/NOTICE.txt), the fonts (IBM Plex Sans, JetBrains Mono, Space Grotesk) use the SIL Open Font License 1.1, and Prism is MIT.
