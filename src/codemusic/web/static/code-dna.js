// Code DNA is drawn locally. The exported image never includes source text,
// identifiers, a file name or a repository URL.
function createCodeDNA() {
  const button = document.getElementById("coverBtn");
  const dialog = document.getElementById("coverDialog");
  const canvas = document.getElementById("art");
  const preview = document.getElementById("mini");
  const save = document.getElementById("save-cover");
  const palettes = {
    javascript: ["#ff7536", "#ffc28d", "#fff4e4"],
    python: ["#7bc6ab", "#f4e3a8", "#fff4e4"],
    rust: ["#ef664f", "#df8ea7", "#ffe1b9"],
    sql: ["#b2cc65", "#87d6b1", "#f5eede"],
    abap: ["#bf93eb", "#ec7c92", "#ffe4a8"],
  };
  let current = null;

  function colors(language) {
    if (Object.hasOwn(palettes, language)) return palettes[language];
    let hue = 0;
    for (const char of language) hue = (31 * hue + char.charCodeAt(0)) % 360;
    return [`hsl(${hue} 85% 63%)`, `hsl(${hue + 36} 78% 76%)`, "#fff4e4"];
  }

  function draw(analysis, seed) {
    const g = canvas.getContext("2d");
    const {language, lines, timeline, stats, bpm, root, scale} = analysis;
    const palette = colors(language);
    const lobes = 3 + (lines.length + stats.functions) % 6;
    const branches = 7 + stats.branches % 5;
    const phase = seed[0] * Math.PI / 128;
    const twist = (seed[1] / 255 - 0.5) * 0.045;
    g.fillStyle = "#141416";
    g.fillRect(0, 0, 1200, 1200);
    g.save();
    g.translate(600, 600);
    for (let j = 0; j < 160; j++) {
      g.beginPath();
      g.strokeStyle = palette[Math.floor(j / 54)];
      g.globalAlpha = 0.45 + 0.4 * seed[j % seed.length] / 255;
      g.lineWidth = 1.8;
      for (let k = 0; k <= 720; k++) {
        const t = k * Math.PI / 360;
        const radius = 125 + j * 1.88
          + (28 + 22 * Math.sin(j / 29)) * Math.sin(t * lobes + j * twist)
          + 24 * Math.cos(branches * t - j * 0.044 + phase)
          + 15 * Math.sin(t * (14 + stats.loops % 8) + j * 0.033);
        g.lineTo(radius * Math.cos(t), radius * Math.sin(t));
      }
      g.stroke();
    }
    g.globalAlpha = 1;
    for (let i = 0; i < 360; i++) {
      const line = lines[Math.floor(i * lines.length / 360)];
      const note = timeline[Math.floor(i * timeline.length / 360)];
      g.rotate(Math.PI / 180);
      g.fillStyle = line?.error ? "#ff453a" : palette[(line?.depth || 0) % 3];
      g.fillRect(0, 491, 2.5, i % 10 === 0 ? 37 : 5 + (note?.midi || 0) % 24);
    }
    g.restore();
    const mini = preview.getContext("2d");
    mini.imageSmoothingQuality = "high";
    mini.drawImage(canvas, 40, 40, 1120, 1120, 0, 0, preview.width, preview.height);

    g.textAlign = "left";
    g.fillStyle = "#fff4e4";
    g.font = '600 42px "Space Grotesk", sans-serif';
    g.fillText(analysis.genre, 46, 74, 1060);
    g.font = '500 27px "JetBrains Mono", monospace';
    g.fillText(`${language.toUpperCase()}  /  ${bpm} BPM  /  ${root} ${scale}`, 48, 1150, 815);
    g.textAlign = "right";
    g.fillStyle = palette[0];
    g.font = '600 38px "Space Grotesk", sans-serif';
    g.fillText("beatcoden", 1152, 1150);
  }

  button.onclick = () => dialog.showModal();
  document.getElementById("close-cover").onclick = () => dialog.close();
  dialog.addEventListener("click", event => {
    if (event.target !== dialog) return;
    const rect = dialog.getBoundingClientRect();
    if (event.clientX < rect.left || event.clientX > rect.right ||
        event.clientY < rect.top || event.clientY > rect.bottom) dialog.close();
  });
  save.onclick = () => {
    const analysis = current;
    canvas.toBlob(blob => {
      if (!blob || !analysis || analysis !== current) return;
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = `beatcoden-${analysis.language}-dna.png`;
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 5000);
    });
  };
  return {
    clear() {
      current = null;
      dialog.close();
      button.disabled = true;
      preview.getContext("2d").clearRect(0, 0, preview.width, preview.height);
    },
    async render(analysis, text) {
      current = analysis;
      const normalized = text.replace(/\r\n/g, "\n").replace(/\n+$/, "");
      const digest = globalThis.crypto?.subtle
        ? await crypto.subtle.digest("SHA-256", new TextEncoder().encode(normalized)) : null;
      await document.fonts.ready;
      if (current !== analysis) return;
      // Plain HTTP on a LAN may not provide SubtleCrypto.
      const seed = digest ? new Uint8Array(digest) : [analysis.bpm, analysis.bars, ...analysis.timeline.map(n => n.midi)];
      draw(analysis, seed);
      button.disabled = false;
    },
  };
}
