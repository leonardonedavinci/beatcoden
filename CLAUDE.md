# codemusic

Paste code or upload a file, get a music track. Python + FastAPI; the server renders the audio.

Read first: `docs/idea-brief.md` (what and why), `docs/architecture-map.md` (how the repo is
built), `docs/roadmap.md` (the steps), `docs/adr/` (why the foundation is the way it is).

## Commands

Use `uv` to install the dependencies from `uv.lock` into `.venv`.

- Install with `uv sync --locked --extra dev` and preload grammars with
  `uv run --locked --no-sync codemusic --warmup-grammars`.
- Test with `uv run --locked --no-sync pytest`.
- Lint with `uv run --locked --no-sync ruff check .`.
- Start the site with `uv run --locked --no-sync uvicorn codemusic.api.app:app --no-access-log --reload`
  and open http://127.0.0.1:8000.
- Run the CLI with `uv run --locked --no-sync codemusic`.

## Layout

- `src/codemusic/core/` — all of the "code → track" logic: analysis, composition, audio.
- `src/codemusic/api/` — HTTP adapter. Routes are wired in `create_app()` in `app.py`.
- `src/codemusic/cli.py` — command-line adapter.
- `src/codemusic/web/static/` — the one static page. Plain HTML, CSS and JavaScript, no build step.
- `tests/` — pytest. Mirror the package: `tests/core/`, `tests/api/`.

## Rules

- **Dependencies point one way:** `api → core` and `cli → core`. The core never imports
  `fastapi`, `codemusic.api` or `codemusic.cli`. Adapters parse input, call the core and format
  the result; they hold no music logic. (ADR 0002)
- **User code is data.** Never execute, import, `eval` or `exec` it, and never pass it to a
  subprocess. Check its size before doing any work on it.
- **Same code, same track.** The sha256 of the input is the only source of randomness. No current
  time and no unseeded random generator in the core. Every core feature has a determinism test.
- **No storage.** Nothing is kept between requests: no database, no files written on the server.
  The one exception is the total track count, a single number in `CODEMUSIC_COUNTER_FILE`
  (ADR 0004). A feature that needs history or share links revisits ADR 0003 first.
- **Errors:** the core raises subclasses of `CodemusicError` with a stable `code`. The API returns
  one shape for every error: `{"error": {"code": "...", "message": "..."}}`.
- **Every route that renders audio enforces input-size and track-length limits.**
- **Tests:** test the API with `fastapi.testclient.TestClient`, without starting a server.
- **Language:** code, tests, commit messages and this file are in English. The documents in
  `docs/` are written in Ukrainian, with English headings and machine keys.
