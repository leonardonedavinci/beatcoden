// Editable source examples for beatcoden.
const codeExamples = {
  // Featured: full-length tracks with intro, main, breakdown and drop. Listed first.
  neon: {language: "csharp", title: "Neon highway", featured: true, source: `using System;
using System.Collections.Generic;

namespace Synthwave
{
    record Segment(string Name, int Bars, double Brightness);

    class NeonHighway
    {
        private readonly List<Segment> _segments = new();

        internal NeonHighway Add(string name, int bars, double brightness)
        {
            _segments.Add(new Segment(name, bars, Math.Clamp(brightness, 0.0, 1.0)));
            return this;
        }

        internal int TotalBars()
        {
            int total = 0;
            foreach (Segment segment in _segments)
            {
                total += segment.Bars;
            }
            return total;
        }

        internal IEnumerable<string> Drive(int bpm)
        {
            double secondsPerBar = 240.0 / bpm;
            double clock = 0.0;

            foreach (Segment segment in _segments)
            {
                string glow = new string('*', (int)(segment.Brightness * 10));
                yield return $"{clock,6:F1}s  {segment.Name,-12} {glow}";
                clock += segment.Bars * secondsPerBar;
            }
        }
    }

    static class Program
    {
        static void Main()
        {
            NeonHighway ride = new NeonHighway()
                .Add("Garage", 4, 0.2)
                .Add("On-ramp", 8, 0.5)
                .Add("City lights", 16, 0.8)
                .Add("Sunset strip", 8, 1.0)
                .Add("Exit", 4, 0.3);

            Console.WriteLine($"{ride.TotalBars()} bars of neon");
            foreach (string line in ride.Drive(118))
            {
                Console.WriteLine(line);
            }
        }
    }
}`},
  reactor: {language: "rust", title: "Reactor core", featured: true, source: `use std::fmt;

#[derive(Debug, Clone, Copy, PartialEq)]
enum Phase {
    Idle,
    Charging,
    Overdrive,
    Cooldown,
}

struct Reactor {
    heat: f32,
    phase: Phase,
}

impl Reactor {
    fn new() -> Self {
        Reactor { heat: 0.0, phase: Phase::Idle }
    }

    fn pulse(&mut self, load: f32) {
        self.heat = (self.heat + load * 0.25).min(1.0);
        self.phase = match self.heat {
            h if h < 0.2 => Phase::Idle,
            h if h < 0.6 => Phase::Charging,
            h if h < 0.95 => Phase::Overdrive,
            _ => Phase::Cooldown,
        };
        if self.phase == Phase::Cooldown {
            self.heat *= 0.5;
        }
    }
}

impl fmt::Display for Reactor {
    fn fmt(&self, f: &mut fmt::Formatter) -> fmt::Result {
        let bar = "#".repeat((self.heat * 20.0) as usize);
        write!(f, "{:<10} [{:<20}]", format!("{:?}", self.phase), bar)
    }
}

fn main() {
    let mut core = Reactor::new();
    let loads = [0.4, 0.8, 1.2, 1.6, 2.0, 0.6, 0.3, 1.0];

    for (step, load) in loads.iter().enumerate() {
        core.pulse(*load);
        println!("step {:>2}: {}", step + 1, core);
    }
}`},
  rainy: {language: "python", title: "Rainy cafe", featured: true, source: `from dataclasses import dataclass
from statistics import mean


@dataclass
class Order:
    drink: str
    minutes: int
    cozy: bool = True


MENU = {"latte": 4, "matcha": 5, "cocoa": 3, "espresso": 2}


def brew(drink: str) -> Order:
    minutes = MENU.get(drink, 4)
    return Order(drink=drink, minutes=minutes, cozy=drink != "espresso")


def rainy_afternoon(guests: list[str]) -> list[Order]:
    orders = []
    for guest in guests:
        favourite = "cocoa" if guest.startswith("k") else "latte"
        orders.append(brew(favourite))
    return orders


def playlist_mood(orders: list[Order]) -> str:
    cozy_share = mean(1.0 if order.cozy else 0.0 for order in orders)
    if cozy_share > 0.75:
        return "slow vinyl crackle"
    if cozy_share > 0.4:
        return "warm keys and soft drums"
    return "upbeat jazz-hop"


def wait_time(orders: list[Order]) -> int:
    return sum(order.minutes for order in orders)


def closing_time(orders: list[Order], open_minutes: int = 45) -> bool:
    # The cafe closes once the queue takes longer than the evening has left.
    remaining = open_minutes - wait_time(orders)
    return remaining <= 0


guests = ["kira", "leo", "kai", "mia", "noor"]
orders = rainy_afternoon(guests)
print(f"{len(orders)} orders, {wait_time(orders)} minutes at the counter")
print(f"Tonight's soundtrack: {playlist_mood(orders)}")
if closing_time(orders):
    print("Last call: the rain plays the outro.")`},
  nightbus: {language: "bash", title: "Night bus", featured: true, source: `#!/usr/bin/env bash
# Count the stops of a night bus route and announce each one with a beat.
set -euo pipefail

route_name="N47"
tempo=172
stops=(Depot Riverside "Old Market" Station Harbour Uptown "Last Stop")

beat_length() {
  local bpm=$1
  echo "scale=3; 60 / $bpm" | bc
}

announce() {
  local index=$1 stop=$2
  if (( index == 0 )); then
    printf '%s departs from %s\\n' "$route_name" "$stop"
  elif (( index == \${#stops[@]} - 1 )); then
    printf 'Final stop: %s\\n' "$stop"
  else
    printf 'Next stop %d: %s\\n' "$index" "$stop"
  fi
}

beat=$(beat_length "$tempo")
echo "Route $route_name at $tempo BPM, one beat every \${beat}s"

for index in "\${!stops[@]}"; do
  announce "$index" "\${stops[$index]}"
  for step in 1 2 3 4; do
    if (( step % 2 == 0 )); then
      printf '  snare\\n'
    else
      printf '  kick\\n'
    fi
  done
done

echo "Lights off. See you tomorrow night."`},
  night: {language: "python", title: "Night drive", source: `ROOTS = (45, 45, 41, 43)
MOTIF = (0, 7, 12, 3, 10, 7, 5, 3)

def night_drive(bars=8):
    score = []
    for bar in range(bars):
        root = ROOTS[bar % len(ROOTS)]
        for step in range(16):
            if step % 4 == 0:
                score.append((bar, step, "kick", 36))
            elif step % 4 == 2:
                score.append((bar, step, "hat", 42))

            if step % 2:
                index = (step // 2 + bar) % len(MOTIF)
                pitch = root + MOTIF[index]
                if bar % 4 == 3 and step >= 11:
                    pitch += 12
                score.append((bar, step, "lead", pitch))
    return score

pattern = night_drive()
for bar, step, voice, pitch in pattern:
    if voice == "lead":
        print(f"{bar}:{step} {pitch}")`},
  clean: {language: "python", title: "Discount calculator", source: `def calculate_discount(prices, member_level):
    # Apply tiered discount to positive item prices
    rates = {"silver": 0.05, "gold": 0.15, "platinum": 0.25}
    rate = rates.get(member_level, 0.0)

    subtotal = 0.0
    for price in prices:
        if price > 0:
            subtotal += price * (1.0 - rate)

    tax = subtotal * 0.20
    return round(subtotal + tax, 2)


order_prices = [120.0, 45.5, 89.0, 15.0]
final_price = calculate_discount(order_prices, "gold")
print(f"Total: {final_price}")`},
  bad: {language: "python", title: "Spaghetti code", source: `def f(a,b,c,d,e):
\tif a:
\t  if b:
\t    if c:
\t      if d:
\t        if e:
\t          try: tmp=a+b+c;foo=d+e;x=tmp+foo;y=x*999;z=y-123;print(x,y,z,tmp,foo,a,b,c,d,e,x,y,z,tmp,foo,a,b,c,d,e)
\t          except: pass # HACK TODO FIXME
\ttmp = foo + 1
\ttmp = foo + 1
\ttmp = foo + 1
\ttmp = foo + 1
\tasdf = ((( [1, 2 ;;; "broken`},
  js: {language: "javascript", title: "Groove builder", source: `export function buildGroove(tracks, minBpm = 120) {
  const active = [];
  for (const track of tracks) {
    if (track.bpm >= minBpm && track.rating >= 4) {
      active.push({ title: track.title, bpm: track.bpm });
    }
  }
  return active.sort((a, b) => a.bpm - b.bpm);
}

const clubSet = buildGroove([
  { title: "Around The World", bpm: 121, rating: 5 },
  { title: "One More Time", bpm: 123, rating: 5 },
]);
console.log(clubSet);`},
  rust: {language: "rust", title: "Reactor pulse", source: `struct CoreReactor {
    voltage: f64,
    threshold: f64,
}

impl CoreReactor {
    fn pulse(&self, cycle: usize) -> f64 {
        match cycle % 4 {
            0 => self.voltage * 1.8,
            2 => self.voltage * 1.35,
            _ => self.voltage - self.threshold,
        }
    }
}

fn main() {
    let reactor = CoreReactor { voltage: 240.0, threshold: 45.0 };
    for step in 0..8 {
        println!("{}", reactor.pulse(step));
    }
}`},
  asm: {language: "asm", title: "Shift loop", source: `section .text
global _start

_start:
    mov ecx, 8
    xor eax, eax

loop_step:
    add eax, ecx
    shl eax, 1
    dec ecx
    jnz loop_step

    mov ebx, eax
    mov eax, 1
    int 0x80`},
  bash: {language: "bash", title: "Log rotation", source: `#!/bin/bash
set -euo pipefail

for logfile in /var/log/*.log; do
  if [ -f "$logfile" ]; then
    lines=$(wc -l < "$logfile")
    if [ "$lines" -gt 100 ]; then
      echo "Rotating $logfile ($lines lines)"
    fi
  fi
done`},
  ruby: {language: "ruby", title: "Vinyl crate", source: `def curate_vinyl_crate(records, mood: :chill)
  selected = records.select do |album|
    album[:year] >= 1978 && album[:mood] == mood
  end

  selected.map do |album|
    "#{album[:artist]} - #{album[:title]}"
  end
end

crate = [
  { artist: "Nujabes", title: "Feather", year: 2005, mood: :chill },
  { artist: "Casiopea", title: "Mint Jams", year: 1982, mood: :chill }
]
puts curate_vinyl_crate(crate)`},
  kotlin: {language: "kotlin", title: "Normalize gain", source: `data class WaveNode(val title: String, val gain: Double)

fun normalizeChain(nodes: List<WaveNode>): List<WaveNode> {
    val active = nodes.filter { it.gain > 0.15 }
    return active.map { node ->
        node.copy(gain = (node.gain * 1.25).coerceAtMost(1.0))
    }
}

fun main() {
    val result = normalizeChain(listOf(WaveNode("Pluck", 0.65), WaveNode("Bell", 0.8)))
    println(result)
}`},
  typescript: {language: "typescript", title: "Beat grid", source: `type Hit = { step: number; voice: "kick" | "hat"; velocity: number };

function beatGrid(steps: number): Hit[] {
  return Array.from({ length: steps }, (_, step) => ({
    step,
    voice: step % 4 === 0 ? "kick" : "hat",
    velocity: step % 2 === 0 ? 96 : 56,
  }));
}

const pattern = beatGrid(16);
console.log(pattern.filter(hit => hit.velocity > 80));`},
  tsx: {language: "tsx", title: "Set list", source: `type Track = { title: string; bpm: number };

export function SetList({ tracks }: { tracks: Track[] }) {
  return (
    <ul className="set-list">
      {tracks.map(({ title, bpm }) => (
        <li key={title}>
          <strong>{title}</strong>
          <span>{bpm} BPM</span>
        </li>
      ))}
    </ul>
  );
}`},
  c: {language: "c", title: "Pulse accents", source: `#include <stdio.h>

int velocity(int step) {
    if (step % 4 == 0) {
        return 112;
    }
    return step % 2 == 0 ? 80 : 48;
}

int main(void) {
    for (int step = 0; step < 16; ++step) {
        printf("%d: %d\\n", step, velocity(step));
    }
    return 0;
}`},
  cpp: {language: "cpp", title: "Major arpeggio", source: `#include <array>
#include <iostream>

constexpr std::array<int, 4> intervals{0, 4, 7, 12};

void play_arpeggio(int root) {
    for (const int offset : intervals) {
        std::cout << root + offset << '\\n';
    }
}

int main() {
    play_arpeggio(60);
}`},
  csharp: {language: "csharp", title: "Fade envelope", source: `using System;

class FadeEnvelope
{
    static double Level(int frame, int totalFrames)
    {
        return 1.0 - (double)frame / totalFrames;
    }

    static void Main()
    {
        for (int frame = 0; frame <= 8; frame++)
            Console.WriteLine(Level(frame, 8));
    }
}`},
  java: {language: "java", title: "Measure counter", source: `public class MeasureCounter {
    static boolean downbeat(int beat) {
        return beat % 4 == 0;
    }

    public static void main(String[] args) {
        for (int beat = 0; beat < 16; beat++) {
            if (downbeat(beat)) {
                System.out.println("Bar " + (beat / 4 + 1));
            }
        }
    }
}`},
  go: {language: "go", title: "Accent steps", source: `package main

import "fmt"

func accents(steps int) []int {
    var strong []int
    for step := 0; step < steps; step++ {
        if step%4 == 0 {
            strong = append(strong, step)
        }
    }
    return strong
}

func main() {
    fmt.Println(accents(16))
}`},
  swift: {language: "swift", title: "MIDI transposition", source: `func transpose(_ notes: [Int], by interval: Int) -> [Int] {
    return notes
        .map { $0 + interval }
        .filter { (0...127).contains($0) }
}

let melody = [60, 64, 67, 72]
let harmony = transpose(melody, by: 7)

for note in harmony {
    print(note)
}`},
  dart: {language: "dart", title: "Tempo range", source: `List<int> tempoRange(int start, int end, int step) {
  final values = <int>[];
  for (var bpm = start; bpm <= end; bpm += step) {
    values.add(bpm);
  }
  return values;
}

void main() {
  final tempos = tempoRange(96, 128, 8);
  print(tempos.join(', '));
}`},
  php: {language: "php", title: "Set duration", source: `<?php
function setDuration(array $tracks): int {
    $seconds = 0;
    foreach ($tracks as $track) {
        $seconds += $track['seconds'];
    }
    return $seconds;
}

$set = [
    ['title' => 'Signal', 'seconds' => 135],
    ['title' => 'Open air', 'seconds' => 168],
];
echo setDuration($set);`},
  fortran: {language: "fortran", title: "Beat duration", source: `program beat_duration
  implicit none
  integer :: bpm, beat
  real :: seconds

  bpm = 120
  seconds = 60.0 / real(bpm)
  do beat = 1, 8
    print *, beat, real(beat - 1) * seconds
  end do
end program beat_duration`},
  abap: {language: "abap", title: "Go-live rave", source: `REPORT zgo_live_rave.

" The release weekend set, slowest first
TYPES: BEGIN OF ty_track,
         title TYPE string,
         bpm   TYPE i,
       END OF ty_track.

DATA lt_set TYPE STANDARD TABLE OF ty_track WITH EMPTY KEY.

lt_set = VALUE #(
  ( title = 'Batch Job Fever' bpm = 132 )
  ( title = 'Ledger of Love'  bpm = 134 )
  ( title = 'Go-Live Anthem'  bpm = 136 ) ).

SORT lt_set BY bpm ASCENDING.

LOOP AT lt_set INTO DATA(ls_track).
  IF ls_track-bpm > 135.
    WRITE: / ls_track-title, 'peak time'.
  ELSE.
    WRITE: / ls_track-title, ls_track-bpm.
  ENDIF.
ENDLOOP.`},
  cobol: {language: "cobol", title: "Track counter", source: `       IDENTIFICATION DIVISION.
       PROGRAM-ID. TRACK-COUNTER.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 TRACK-NO PIC 99 VALUE 1.
       01 TRACK-COUNT PIC 99 VALUE 8.
       PROCEDURE DIVISION.
           PERFORM UNTIL TRACK-NO > TRACK-COUNT
               DISPLAY "Track " TRACK-NO
               ADD 1 TO TRACK-NO
           END-PERFORM
           STOP RUN.`},
  powershell: {language: "powershell", title: "Mix queue", source: `$tracks = @(
    @{ Title = 'Signal'; Bpm = 112 }
    @{ Title = 'Open Air'; Bpm = 124 }
    @{ Title = 'Night Train'; Bpm = 128 }
)

$tracks |
    Where-Object { $_.Bpm -ge 120 } |
    Sort-Object -Property Bpm |
    ForEach-Object { '{0}: {1} BPM' -f $_.Title, $_.Bpm }`},
  dockerfile: {language: "dockerfile", title: "Audio worker", source: `FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY worker.py .
USER 10001
CMD ["python", "worker.py"]`},
  hcl: {language: "hcl", title: "Mix bus settings", source: `locals {
  buses = {
    drums   = { gain = -3, muted = false }
    bass   = { gain = -6, muted = false }
    vocals = { gain = -4, muted = true }
  }

  active_buses = {
    for name, bus in local.buses : name => bus.gain
    if !bus.muted
  }
}`},
  haskell: {language: "haskell", title: "Accent map", source: `module Main where

accent :: Int -> Int
accent step
  | step \`mod\` 4 == 0 = 112
  | even step = 80
  | otherwise = 48

main :: IO ()
main = print (map accent [0..15])`},
  clojure: {language: "clojure", title: "Accent cycle", source: `(ns studio.accent)

(defn velocity [step]
  (cond
    (zero? (mod step 4)) 112
    (even? step) 80
    :else 48))

(def pattern (mapv velocity (range 16)))

(println pattern)`},
  elixir: {language: "elixir", title: "Track shortlist", source: `defmodule SetList do
  def fast_tracks(tracks, bpm) do
    tracks
    |> Enum.filter(fn track -> track.bpm >= bpm end)
    |> Enum.sort_by(& &1.bpm)
  end
end

tracks = [%{title: "Signal", bpm: 112}, %{title: "Open Air", bpm: 124}]
IO.inspect(SetList.fast_tracks(tracks, 120))`},
  scala: {language: "scala", title: "Even beats", source: `object BeatPreview {
  def accents(steps: Int): Seq[Int] = {
    (0 until steps).filter(step => step % 4 == 0)
  }

  def main(args: Array[String]): Unit = {
    val steps = 16
    val beats = accents(steps)
    println(beats.mkString(", "))
  }
}`},
  lua: {language: "lua", title: "Step sequencer", source: `local function velocity(step)
  if step % 4 == 0 then
    return 112
  elseif step % 2 == 0 then
    return 80
  end
  return 48
end

for step = 0, 15 do
  print(step, velocity(step))
end`},
  zig: {language: "zig", title: "Soft clip", source: `pub fn softClip(samples: []f32, limit: f32) void {
    for (samples) |*sample| {
        if (sample.* > limit) {
            sample.* = limit;
        } else if (sample.* < -limit) {
            sample.* = -limit;
        }
    }
}

test "limit samples" {
    var buffer = [_]f32{ -1.0, 0.4, 1.0 };
    softClip(&buffer, 0.8);
}`},
  solidity: {language: "solidity", title: "Tempo preset", source: `// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract TempoPreset {
    uint16 public bpm = 120;

    function setTempo(uint16 nextBpm) external {
        require(nextBpm >= 40 && nextBpm <= 240, "Tempo out of range");
        bpm = nextBpm;
    }
}`},
  sql: {language: "sql", title: "Playlist filter", source: `SELECT
    artist,
    title,
    bpm
FROM tracks
WHERE bpm BETWEEN 116 AND 132
  AND rating >= 4
ORDER BY bpm, title
LIMIT 12;`},
  r: {language: "r", title: "Normalize levels", source: `normalize <- function(samples) {
  peak <- max(abs(samples))
  if (peak == 0) {
    return(samples)
  }
  samples / peak
}

wave <- c(-0.4, 0.1, 0.8, 0.3)
print(normalize(wave))`},
  julia: {language: "julia", title: "Track offsets", source: `function offsets(bpm, beats)
    step = 60 / bpm
    times = Float64[]
    for beat in 0:(beats - 1)
        push!(times, beat * step)
    end
    return times
end

for time in offsets(120, 8)
    println(time)
end`},
  json: {language: "json", title: "Track recipe", source: `{
  "title": "After Hours",
  "bpm": 120,
  "tracks": [
    { "voice": "kick", "steps": [0, 4, 8, 12] },
    { "voice": "hat", "steps": [2, 6, 10, 14] },
    { "voice": "bass", "notes": [36, 43, 41, 38] }
  ]
}`},
  yaml: {language: "yaml", title: "Rehearsal settings", source: `session:
  title: Evening rehearsal
  tempo: 104
  songs:
    - title: After Hours
      bars: 16
      loop: true
    - title: Signal
      bars: 8
      loop: false`},
  toml: {language: "toml", title: "Render preset", source: `[project]
name = "After Hours"
tempo = 120

[render]
sample_rate = 44100
channels = 2

[render.preview]
bars = 8
normalize = true`},
  ini: {language: "ini", title: "Mixer settings", source: `[session]
name = After Hours
tempo = 120

[drums]
gain = -3
enabled = true

[bass]
gain = -6
enabled = true`},
  perl: {language: "perl", title: "Cue counter", source: `use strict;
use warnings;

my @cues = ("Opening", "Chorus", "Bridge");
my $count = 0;

for my $cue (@cues) {
    $count++;
    printf "%02d %s\\n", $count, $cue;
}`},
  html: {language: "html", title: "Rehearsal card", source: `<!doctype html>
<html lang="en">
  <head>
    <title>Rehearsal</title>
  </head>
  <body>
    <main>
      <h1>After Hours</h1>
      <p>Tempo: 120 BPM</p>
      <button type="button">Play preview</button>
    </main>
  </body>
</html>`},
  css: {language: "css", title: "Meter scale", source: `.meter {
  display: grid;
  gap: 4px;
  padding: 8px;
  background: #18212b;
}

.meter__level {
  height: 6px;
  width: 72%;
  background: #62c8aa;
}`},
  scss: {language: "scss", title: "Mixer accents", source: `$meter-bg: #18212b;
$meter-green: #62c8aa;

.mixer {
  background: $meter-bg;
  padding: 1rem;

  .meter {
    border: 1px solid $meter-green;
    color: $meter-green;
  }
}`},
  markdown: {language: "markdown", title: "Rehearsal notes", source: `# Evening rehearsal

## Set list

1. After Hours at 104 BPM
2. Signal at 120 BPM
3. Night Train at 128 BPM

**Cue:** bring the bass in after eight bars.`},
  text: {language: "text", title: "Set notes", source: `Evening rehearsal

Start with After Hours at 104 BPM.
Bring in the bass after eight bars.
Leave a short pause before Signal.
Finish with Night Train at 128 BPM.`},
};
