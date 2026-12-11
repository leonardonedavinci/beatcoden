// The original stereo WAV stays in the transport. Only the first adjustment
// requests the four synchronized, pre-master buses for this generation.
function createMixer({player, download, getTrack, getAudio, fetchStems}) {
  const panel = document.getElementById("mixer");
  const message = document.getElementById("mix-status");
  const reset = document.getElementById("mix-reset");
  const names = ["Drums", "Bass", "Melody", "Chords"];
  const levels = [1, 1, 1, 1];
  let pending = null;
  let buffers = null;
  let graph = null;
  let voices = [];
  let startedAt = 0;
  let modified = false;

  const knobs = names.map((name, index) => {
    const el = document.getElementById("mix-channel").content.firstElementChild.cloneNode(true);
    panel.querySelector(".channels").append(el);
    const dial = el.querySelector(".dial");
    const slider = el.querySelector("input");
    const output = el.querySelector("output");
    const label = el.querySelector("label");
    const [mute, solo] = el.querySelectorAll("button");
    slider.id = label.htmlFor = "mix-" + index;
    label.textContent = name;
    output.setAttribute("for", slider.id);
    for (const [button, action] of [[mute, "Mute"], [solo, "Solo"]]) {
      button.title = action + " " + name;
      button.setAttribute("aria-label", button.title);
      button.onclick = () => {
        button.setAttribute("aria-pressed", String(!pressed(button)));
        adjust();
      };
    }
    let drag;
    function set(value) {
      slider.value = Math.round(value);
      adjust();
    }
    slider.oninput = adjust;
    dial.onpointerdown = event => {
      if (event.button !== 0 || drag) return;
      event.preventDefault();
      slider.focus({preventScroll: true});
      dial.setPointerCapture(event.pointerId);
      drag = {id: event.pointerId, x: event.clientX, y: event.clientY, value: +slider.value};
    };
    dial.onpointermove = event => {
      if (drag?.id !== event.pointerId) return;
      const delta = drag.y - event.clientY + event.clientX - drag.x;
      set(drag.value + delta * (event.shiftKey ? 0.2 : 0.8));
    };
    dial.onlostpointercapture = () => { drag = null; };
    dial.ondblclick = () => set(100);
    return {el, dial, slider, output, mute, solo};
  });

  function pressed(button) {
    return button.getAttribute("aria-pressed") === "true";
  }

  function updateLevels() {
    const soloed = knobs.some(k => pressed(k.solo));
    knobs.forEach((k, i) => {
      const silent = pressed(k.mute) || (soloed && !pressed(k.solo));
      k.el.classList.toggle("off", silent);
      k.output.textContent = k.slider.value + "%";
      k.slider.setAttribute("aria-valuetext", k.slider.value + " percent");
      k.dial.style.setProperty("--sweep", +k.slider.value * 2.16 + "deg");
      levels[i] = silent ? 0 : k.slider.value / 100;
    });
    modified = levels.some(value => value !== 1);
    reset.disabled = !knobs.some(k => +k.slider.value !== 100 || pressed(k.solo) || pressed(k.mute));
    document.getElementById("wav-label").textContent = modified ? "Mix WAV" : "WAV";
    download.setAttribute("aria-disabled", String(modified && !buffers));
    download.title = modified ? "Save the current stereo mix" : "Download WAV at 44.1 kHz";
    download.setAttribute("aria-label", download.title);
  }

  // Our own PCM contract, not speaker-layout 5.1. Read the channels directly
  // so browser decoders cannot downmix, reorder, or low-pass a music bus.
  function unpack(bytes, ctx) {
    const h = new DataView(bytes);
    const frames = (bytes.byteLength - 44) / 12;
    if (!Number.isInteger(frames) || frames < 1 || frames > 90 * 44100 ||
        h.getUint32(0) !== 0x52494646 || h.getUint32(8) !== 0x57415645 ||
        h.getUint16(20, true) !== 1 || h.getUint16(22, true) !== 6 ||
        h.getUint32(24, true) !== 44100 || h.getUint16(34, true) !== 16 ||
        h.getUint32(36) !== 0x64617461 || h.getUint32(40, true) !== frames * 12) {
      throw new Error("Unexpected mixer format");
    }
    let channel = 0;
    return [1, 1, 2, 2].map(count => {
      const buffer = ctx.createBuffer(count, frames, 44100);
      for (let side = 0; side < count; side++, channel++) {
        const samples = buffer.getChannelData(side);
        for (let i = 0, at = 44 + 2 * channel; i < frames; i++, at += 12) {
          samples[i] = h.getInt16(at, true) / 32768;
        }
      }
      return buffer;
    });
  }

  function createGraph({ctx, original, analyser}) {
    const master = ctx.createWaveShaper();
    master.curve = Float32Array.from({length: 8193}, (_, i) =>
      Math.tanh((i / 4096 - 1) * 4) * 32000 / 32768);
    const volume = ctx.createGain();
    master.connect(volume).connect(analyser);
    const gains = names.map(() => {
      const gain = ctx.createGain();
      gain.connect(master);
      return gain;
    });
    return {ctx, original, gains, volume};
  }

  function stopVoices() {
    for (const voice of voices) {
      voice.stop();
      voice.disconnect();
    }
    voices = [];
  }

  function sync() {
    stopVoices();
    if (!buffers || !modified || player.paused || player.ended || player.seeking) return;
    const {ctx, gains} = graph;
    const now = ctx.currentTime;
    const offset = player.currentTime;
    startedAt = now - offset;
    voices = buffers.map((buffer, i) => {
      const voice = ctx.createBufferSource();
      voice.buffer = buffer;
      voice.connect(gains[i]);
      voice.start(now, offset);
      return voice;
    });
  }

  function apply() {
    if (!graph) return;
    const {ctx, original, gains} = graph;
    original.gain.value = modified ? 0 : 1;
    graph.volume.gain.value = player.muted ? 0 : player.volume;
    gains.forEach(({gain}, i) => {
      gain.cancelScheduledValues(ctx.currentTime);
      if (voices.length) gain.setTargetAtTime(levels[i], ctx.currentTime, 0.008);
      else gain.value = levels[i];
    });
    if (!modified) stopVoices();
    else if (!voices.length) sync();
  }

  async function adjust() {
    updateLevels();
    if (!modified) {
      pending?.abort();
      pending = null;
      message.textContent = "";
      apply();
      return;
    }
    if (buffers) return apply();
    if (pending) return;
    const track = getTrack();
    if (!track) return;
    const controller = new AbortController();
    pending = controller;
    message.textContent = "Loading channels…";
    try {
      const audio = getAudio();
      if (!audio.ctx || !audio.original || !audio.analyser) throw new Error("No Web Audio");
      if (audio.ctx.state === "suspended") await audio.ctx.resume();
      const bytes = await fetchStems(track, controller.signal);
      if (controller.signal.aborted || track !== getTrack()) return;
      buffers = unpack(bytes, audio.ctx);
      graph ??= createGraph(audio);
      download.setAttribute("aria-disabled", "false");
      message.textContent = "";
      apply();
    } catch (error) {
      if (controller.signal.aborted) return;
      buffers = null;
      clear();
      message.textContent = error.display ? error.message : "Could not load channels. Original track restored.";
    } finally {
      if (pending === controller) pending = null;
    }
  }

  function clear() {
    for (const k of knobs) {
      k.slider.value = 100;
      k.mute.setAttribute("aria-pressed", "false");
      k.solo.setAttribute("aria-pressed", "false");
    }
    adjust();
  }

  // Render the same gain and soft clipping as the live graph, at the source
  // sample rate even when the device is playing back at a different rate.
  function mixWav() {
    const [drums, bass, lead, chords] = buffers;
    const frames = drums.length;
    const data = new ArrayBuffer(44 + frames * 4);
    const h = new DataView(data);
    h.setUint32(0, 0x52494646);
    h.setUint32(4, data.byteLength - 8, true);
    h.setUint32(8, 0x57415645);
    h.setUint32(12, 0x666d7420);
    h.setUint32(16, 16, true);
    h.setUint16(20, 1, true);
    h.setUint16(22, 2, true);
    h.setUint32(24, 44100, true);
    h.setUint32(28, 44100 * 4, true);
    h.setUint16(32, 4, true);
    h.setUint16(34, 16, true);
    h.setUint32(36, 0x64617461);
    h.setUint32(40, frames * 4, true);
    const d = drums.getChannelData(0), b = bass.getChannelData(0);
    const [gd, gb, gl, gc] = levels;
    for (let side = 0; side < 2; side++) {
      const l = lead.getChannelData(side), c = chords.getChannelData(side);
      for (let i = 0; i < frames; i++) {
        const sum = d[i] * gd + b[i] * gb + l[i] * gl + c[i] * gc;
        h.setInt16(44 + i * 4 + side * 2, 32000 * Math.tanh(4 * Math.max(-1, Math.min(1, sum))), true);
      }
    }
    return new Blob([data], {type: "audio/wav"});
  }

  download.addEventListener("click", event => {
    if (!modified) return;
    event.preventDefault();
    if (!buffers) return;
    const link = document.createElement("a");
    link.href = URL.createObjectURL(mixWav());
    link.download = "beatcoden-mix.wav";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 5000);
  });
  reset.onclick = clear;
  player.addEventListener("volumechange", () => {
    if (graph) graph.volume.gain.value = player.muted ? 0 : player.volume;
  });
  player.addEventListener("playing", sync);
  player.addEventListener("seeked", sync);
  for (const event of ["seeking", "waiting", "pause", "ended"]) player.addEventListener(event, stopVoices);
  player.addEventListener("timeupdate", () => {
    if (voices.length && Math.abs(graph.ctx.currentTime - startedAt - player.currentTime) > 0.08) sync();
  });
  return {
    resetTrack() {
      clear();
      buffers = null;
      panel.inert = !getTrack();
    },
  };
}
