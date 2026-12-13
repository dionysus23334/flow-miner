/* 点阵二十面体：12 个顶点大球。
   整体缓慢旋转，同时绕某个顶点轴把一个球冠拧动 72°（五次对称，点集拧完仍然重合，像旋拧魔方）。
   近处的点深而大，远处的点浅而小。 */
(function () {
  const PHI = (1 + Math.sqrt(5)) / 2;
  const norm = (v) => { const l = Math.hypot(...v); return v.map((x) => x / l); };
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const hex = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
  const mix = (a, b, t) => a.map((v, i) => v + (b[i] - v) * t);
  const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);

  // 顶点
  const V = [];
  for (const a of [-1, 1]) for (const b of [-PHI, PHI]) { V.push(norm([0, a, b])); V.push(norm([a, b, 0])); V.push(norm([b, 0, a])); }
  // 棱中点（相邻顶点：夹角 cos = 1/√5）
  const E = [];
  for (let i = 0; i < V.length; i++) for (let j = i + 1; j < V.length; j++) {
    if (Math.abs(dot(V[i], V[j]) - 1 / Math.sqrt(5)) < 1e-6) E.push(V[i].map((x, k) => (x + V[j][k]) / 2));
  }
  const BASE = V.map((p) => ({ p, k: 0 })); // 只留 12 个顶点大球

  function rotAxis(p, ax, ang) { // 罗德里格斯公式
    const c = Math.cos(ang), s = Math.sin(ang), d = dot(ax, p) * (1 - c);
    return [
      p[0] * c + (ax[1] * p[2] - ax[2] * p[1]) * s + ax[0] * d,
      p[1] * c + (ax[2] * p[0] - ax[0] * p[2]) * s + ax[1] * d,
      p[2] * c + (ax[0] * p[1] - ax[1] * p[0]) * s + ax[2] * d,
    ];
  }
  const rotY = (p, a) => [p[0] * Math.cos(a) + p[2] * Math.sin(a), p[1], -p[0] * Math.sin(a) + p[2] * Math.cos(a)];
  const rotX = (p, a) => [p[0], p[1] * Math.cos(a) - p[2] * Math.sin(a), p[1] * Math.sin(a) + p[2] * Math.cos(a)];

  class DotCube {
    constructor(canvas, opts = {}) {
      this.cv = canvas; this.ctx = canvas.getContext("2d");
      this.o = Object.assign({ twistMs: 760, pauseMs: 220, spin: 0.0005, dot: 0.15, glow: true, size: null }, opts);
      this.pts = BASE.map((b) => ({ p: b.p.slice(), k: b.k, home: b.p }));
      this.twist = null; this.next = 0; this.running = false;
      this._loop = this._loop.bind(this);
      this.resize();
    }
    resize() {
      const dpr = window.devicePixelRatio || 1, r = this.cv.getBoundingClientRect();
      const w = this.o.size || r.width || 120, h = this.o.size || r.height || 120;
      this.cv.width = w * dpr; this.cv.height = h * dpr; this.w = w; this.h = h;
      this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }
    start() { if (!this.running) { this.running = true; requestAnimationFrame(this._loop); } return this; }
    stop() { this.running = false; }
    _newTwist(now) {
      const ax = V[Math.floor(Math.random() * V.length)];
      const sign = Math.random() < 0.5 ? -1 : 1;
      // 球冠：与轴夹角 < 约 70° 的点（含轴顶点、五个邻点及其棱中点），五次对称下整体不变
      this.twist = { ax, sign, t0: now, cap: this.pts.filter((q) => dot(q.p, ax) > 0.28) };
    }
    _snap(q) { // 拧完后吸附到最近的标准点，避免浮点误差累积
      let best = q.home, bd = 9;
      for (const b of BASE) if (b.k === q.k) { const d = Math.hypot(b.p[0] - q.p[0], b.p[1] - q.p[1], b.p[2] - q.p[2]); if (d < bd) { bd = d; best = b.p; } }
      q.p = best.slice();
    }
    _loop(now) {
      if (!this.running) return;
      const o = this.o, ctx = this.ctx;
      if (!this.twist && now >= this.next) this._newTwist(now);
      const tw = this.twist; let ang = 0;
      if (tw) {
        const k = Math.min(1, (now - tw.t0) / o.twistMs);
        ang = tw.sign * (2 * Math.PI / 5) * ease(k);
        if (k >= 1) { tw.cap.forEach((q) => { q.p = rotAxis(q.p, tw.ax, tw.sign * 2 * Math.PI / 5); this._snap(q); }); this.twist = null; ang = 0; this.next = now + o.pauseMs; }
      }
      const dark = document.documentElement.dataset.theme === "dark";
      // 近处深、远处浅：蓝 → 粉随高度渐变
      const nearA = hex(dark ? "#bcd5ff" : "#2c4fb8"), farA = hex(dark ? "#33466b" : "#cfdcf7");
      const nearB = hex(dark ? "#ffc6da" : "#c0316b"), farB = hex(dark ? "#5a3a49" : "#f6d3e0");
      const ry = now * o.spin, rx = 0.5 + Math.sin(now * 0.00031) * 0.25;
      const S = Math.min(this.w, this.h) * 0.37, cx = this.w / 2, cy = this.h / 2;
      const set = this.pts.map((q) => {
        let p = q.p;
        if (tw && tw.cap.includes(q)) p = rotAxis(p, tw.ax, ang);
        p = rotX(rotY(p, ry), rx);
        const persp = 3.4 / (3.4 + p[2]);
        return { x: cx + p[0] * S * persp, y: cy + p[1] * S * persp, z: p[2], s: persp, k: q.k, h: (p[1] + 1) / 2 };
      }).sort((a, b) => b.z - a.z);
      ctx.clearRect(0, 0, this.w, this.h);
      for (const q of set) {
        const near = Math.min(1, Math.max(0, (1 - q.z) / 2));        // 0 远 … 1 近
        const c = mix(mix(farA, farB, q.h), mix(nearA, nearB, q.h), near).map(Math.round);
        const r = Math.max(0.9, S * o.dot * q.s * (0.55 + near * 0.75));
        if (o.glow && near > 0.45) {
          const g = ctx.createRadialGradient(q.x, q.y, 0, q.x, q.y, r * 3);
          g.addColorStop(0, `rgba(${c},${0.22 * near})`); g.addColorStop(1, `rgba(${c},0)`);
          ctx.fillStyle = g; ctx.beginPath(); ctx.arc(q.x, q.y, r * 3, 0, 7); ctx.fill();
        }
        ctx.fillStyle = `rgba(${c},${0.38 + near * 0.62})`;
        ctx.beginPath(); ctx.arc(q.x, q.y, r, 0, 7); ctx.fill();
      }
      requestAnimationFrame(this._loop);
    }
  }
  window.DotCube = DotCube;
})();
