"""Command-line adapter for generating WAV and MIDI files."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from itertools import combinations
from pathlib import Path

from codemusic import __version__
from codemusic.core import CodemusicError
from codemusic.core.analyze import analyze_text
from codemusic.core.ast_parse import SUPPORTED_LANGUAGES, warmup_parsers
from codemusic.core.compose import compose_score
from codemusic.core.midi import render_midi
from codemusic.core.render import render_wav
from codemusic.core.source import MAX_BYTES


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="codemusic",
        description="Turn any source file into music (WAV & MIDI).",
    )
    parser.add_argument("--version", action="version", version=f"codemusic {__version__}")
    parser.add_argument("source", nargs="?", help="Path to source file to render into music.")
    parser.add_argument("-o", "--output", help="Output WAV path (defaults to <source>.wav).")
    parser.add_argument("--midi", help="Optional output MIDI (.mid) path.")
    parser.add_argument(
        "--lang",
        default="auto",
        choices=SUPPORTED_LANGUAGES,
        help="Language override (default: auto).",
    )
    parser.add_argument(
        "--repeat",
        action="store_true",
        help="Loop short code as a repeating riff instead of playing once top-to-bottom.",
    )
    parser.add_argument(
        "--warmup-grammars",
        action="store_true",
        help="Preload all tree-sitter grammars (used during container image build).",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.warmup_grammars:
        try:
            count = warmup_parsers()
        except RuntimeError as error:
            print(f"Error: {error}", file=sys.stderr)
            return 1
        print(f"Preloaded {count} tree-sitter grammars.")
        return 0

    if not args.source:
        parser.print_help()
        return 0

    src_path = Path(args.source)
    if not src_path.is_file():
        print(f"Error: file not found: {src_path}", file=sys.stderr)
        return 1

    wav_path = Path(args.output) if args.output else src_path.with_suffix(".wav")
    midi_path = Path(args.midi) if args.midi else None
    paths = [src_path, wav_path]
    if midi_path is not None:
        paths.append(midi_path)
    try:
        for first, second in combinations(paths, 2):
            if first.resolve() == second.resolve() or (
                first.exists() and second.exists() and first.samefile(second)
            ):
                print("Error: source, WAV and MIDI must use distinct files.", file=sys.stderr)
                return 1
        with src_path.open("rb") as source_file:
            # CRLF normalization can shrink the file by at most half.
            raw = source_file.read(2 * MAX_BYTES + 1)
        raw = raw.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        analysis = analyze_text(raw, language_hint=args.lang, filename=src_path.name)
    except (CodemusicError, OSError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    song = compose_score(analysis, repeat=args.repeat)
    try:
        wav_path.write_bytes(render_wav(song))
        if midi_path is not None:
            midi_path.write_bytes(render_midi(song))
    except OSError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    quality = ""
    if analysis.quality_applicable:
        quality = f", quality {round(analysis.quality.score * 100)}/100"
    print(
        f"Wrote {wav_path} ({song.duration_seconds:.1f}s, {analysis.language} -> "
        f"{song.genre}, {song.bpm} BPM{quality})"
    )
    return 0
