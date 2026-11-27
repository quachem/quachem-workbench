// The particle mesh behind the hero and the closing section. Each row of particles is an
// infrared spectrum read from 4000 cm-1 on the left to 400 cm-1 on the right; the rows stack
// into depth, so the peaks form ridges that rise from a calm baseline and drift slowly.
// The script draws with WebGL, or with a 2D canvas when WebGL is unavailable. It draws one
// still frame when the visitor asks for reduced motion, and it stops drawing while the canvas
// is off-screen or the tab is hidden.

// Band centres (cm-1), widths (as a fraction of the axis) and heights, loosely after the
// bands of a small alcohol: O-H stretch, C-H stretches, C-H bends, C-O stretch and below.
const BANDS: [number, number, number][] = [
  [3650, 0.010, 0.38], [2975, 0.006, 0.62], [2930, 0.005, 0.44], [2890, 0.005, 0.36],
  [1455, 0.006, 0.30], [1395, 0.005, 0.22], [1250, 0.006, 0.18], [1065, 0.007, 0.92],
  [1030, 0.006, 0.40], [880, 0.006, 0.34], [810, 0.005, 0.12], [3010, 0.012, 0.10],
];
const PEAKS = BANDS.map(([nu, w, h], i) => [(4000 - nu) / 3600, w * 1.5, h, i * 1.7] as const);
const STILL_TIME = 14;
// The camera, shared by the WebGL shader and the 2D fallback.
const G = { spread: 3.7, hScale: 0.72, hBase: -0.62, depth: 3.0, tilt: 0.36, cam: 2.2, focal: 1.9 };

/** Height of the surface at axis position x (0..1), depth z (0..1) and time t (seconds). */
function height(x: number, z: number, t: number): number {
  let h = 0;
  for (const [p, w, amp, ph] of PEAKS) {
    const d = (x - p - 0.006 * Math.sin(t * 0.15 + ph + z * 3)) / w;
    const a = amp * (0.62 + 0.38 * Math.sin(t * 0.22 + z * 5.2 + ph));
    h += a / (1 + d * d);
  }
  h += 0.012 * Math.sin(x * 37 + t * 0.3 + z * 9) + 0.008 * Math.sin(x * 11 - t * 0.2 + z * 4);
  return h;
}

const VERT = /* glsl */ `
attribute vec2 a_grid;
uniform float u_time;
uniform float u_aspect;
uniform float u_dpr;
uniform float u_yscale;
uniform float u_yshift;
uniform vec4 u_peaks[12];
varying float v_h;
varying float v_fade;
void main() {
  float x = a_grid.x;
  float z = a_grid.y;
  float h = 0.0;
  for (int i = 0; i < 12; i++) {
    vec4 p = u_peaks[i];
    float d = (x - p.x - 0.006 * sin(u_time * 0.15 + p.w + z * 3.0)) / p.y;
    float a = p.z * (0.62 + 0.38 * sin(u_time * 0.22 + z * 5.2 + p.w));
    h += a / (1.0 + d * d);
  }
  h += 0.012 * sin(x * 37.0 + u_time * 0.3 + z * 9.0) + 0.008 * sin(x * 11.0 - u_time * 0.2 + z * 4.0);
  vec3 w = vec3((x - 0.5) * ${G.spread.toFixed(3)}, h * ${G.hScale.toFixed(3)} + ${G.hBase.toFixed(3)}, z * ${G.depth.toFixed(3)});
  float c = cos(${G.tilt.toFixed(3)}), s = sin(${G.tilt.toFixed(3)});
  vec3 r = vec3(w.x, w.y * c + w.z * s, -w.y * s + w.z * c);
  float depth = r.z + ${G.cam.toFixed(3)};
  gl_Position = vec4(r.x / depth * ${G.focal.toFixed(3)} / max(u_aspect, 0.75), (r.y / depth) * ${G.focal.toFixed(3)} * u_yscale + u_yshift, 0.0, 1.0);
  gl_PointSize = (1.5 + h * 2.4) * u_dpr * (2.6 / depth);
  v_h = h;
  v_fade = clamp(1.2 - z * 0.9, 0.0, 1.0) * smoothstep(0.0, 0.06, x) * smoothstep(1.0, 0.94, x);
}`;

const FRAG = `
precision mediump float;
varying float v_h;
varying float v_fade;
void main() {
  vec2 q = gl_PointCoord - 0.5;
  float r = dot(q, q);
  if (r > 0.25) discard;
  vec3 teal = vec3(0.17, 0.70, 0.74);
  vec3 coral = vec3(0.98, 0.47, 0.38);
  float k = smoothstep(0.28, 0.75, v_h);
  vec3 col = mix(teal, coral, k);
  float a = (0.42 + 0.58 * smoothstep(0.02, 0.45, v_h)) * v_fade * (1.0 - r * 3.2);
  gl_FragColor = vec4(col * a, a);
}`;

/** Where the surface sits in the canvas: a vertical scale and shift in clip space. */
interface View { yScale: number; yShift: number }
interface Renderer { draw(t: number): void; resize(w: number, h: number, dpr: number): void }

function webgl(canvas: HTMLCanvasElement, cols: number, rows: number, view: View): Renderer | null {
  const gl = canvas.getContext("webgl", { premultipliedAlpha: true, antialias: false, alpha: true });
  if (!gl) return null;
  const compile = (type: number, src: string) => {
    const sh = gl.createShader(type)!;
    gl.shaderSource(sh, src);
    gl.compileShader(sh);
    if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(sh) ?? "shader");
    return sh;
  };
  let prog: WebGLProgram;
  try {
    prog = gl.createProgram()!;
    gl.attachShader(prog, compile(gl.VERTEX_SHADER, VERT));
    gl.attachShader(prog, compile(gl.FRAGMENT_SHADER, FRAG));
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) return null;
  } catch {
    return null;
  }
  gl.useProgram(prog);
  const grid = new Float32Array(cols * rows * 2);
  let n = 0;
  for (let j = 0; j < rows; j++) for (let i = 0; i < cols; i++) { grid[n++] = i / (cols - 1); grid[n++] = j / (rows - 1); }
  const buf = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, buf);
  gl.bufferData(gl.ARRAY_BUFFER, grid, gl.STATIC_DRAW);
  const loc = gl.getAttribLocation(prog, "a_grid");
  gl.enableVertexAttribArray(loc);
  gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
  gl.uniform4fv(gl.getUniformLocation(prog, "u_peaks"), new Float32Array(PEAKS.flat()));
  const uTime = gl.getUniformLocation(prog, "u_time");
  const uAspect = gl.getUniformLocation(prog, "u_aspect");
  const uDpr = gl.getUniformLocation(prog, "u_dpr");
  gl.uniform1f(gl.getUniformLocation(prog, "u_yscale"), view.yScale);
  gl.uniform1f(gl.getUniformLocation(prog, "u_yshift"), view.yShift);
  gl.enable(gl.BLEND);
  gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
  return {
    resize(w, h, dpr) {
      gl.viewport(0, 0, w, h);
      gl.uniform1f(uAspect, w / h);
      gl.uniform1f(uDpr, dpr);
    },
    draw(t) {
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.uniform1f(uTime, t);
      gl.drawArrays(gl.POINTS, 0, cols * rows);
    },
  };
}

function canvas2d(canvas: HTMLCanvasElement, cols: number, rows: number, view: View): Renderer | null {
  const ctx = canvas.getContext("2d");
  if (!ctx) return null;
  let W = 1, H = 1, dpr = 1;
  const c = Math.cos(G.tilt), s = Math.sin(G.tilt);
  return {
    resize(w, h, d) { W = w; H = h; dpr = d; },
    draw(t) {
      ctx.clearRect(0, 0, W, H);
      const aspect = W / H;
      for (let j = rows - 1; j >= 0; j--) {
        const z = j / (rows - 1);
        for (let i = 0; i < cols; i++) {
          const x = i / (cols - 1);
          const h = height(x, z, t);
          const wy = h * G.hScale + G.hBase, wz = z * G.depth;
          const ry = wy * c + wz * s, rz = -wy * s + wz * c;
          const depth = rz + G.cam;
          const px = ((x - 0.5) * G.spread) / depth * G.focal / Math.max(aspect, 0.75);
          const py = (ry / depth) * G.focal * view.yScale + view.yShift;
          const fade = Math.min(1, Math.max(0, 1.2 - z * 0.9)) * Math.min(1, x / 0.06, (1 - x) / 0.06);
          const k = Math.min(1, Math.max(0, (h - 0.28) / 0.47));
          const a = (0.42 + 0.58 * Math.min(1, Math.max(0, (h - 0.02) / 0.43))) * fade;
          const size = Math.max(1, (1.5 + h * 2.4) * dpr * (2.6 / depth));
          ctx.fillStyle = `rgba(${Math.round(43 + 207 * k)},${Math.round(178 - 58 * k)},${Math.round(189 - 92 * k)},${a.toFixed(3)})`;
          ctx.fillRect((px * 0.5 + 0.5) * W - size / 2, (0.5 - py * 0.5) * H - size / 2, size, size);
        }
      }
    },
  };
}

function start(canvas: HTMLCanvasElement) {
  const small = window.matchMedia("(max-width: 640px)").matches;
  const view: View = { yScale: Number(canvas.dataset.yScale ?? 1), yShift: Number(canvas.dataset.yShift ?? 0) };
  const r = webgl(canvas, small ? 260 : 440, small ? 44 : 64, view) ?? canvas2d(canvas, small ? 150 : 240, small ? 26 : 34, view);
  if (!r) return;
  canvas.dataset.renderer = canvas.getContext("webgl") ? "webgl" : "2d";
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)");
  let visible = false, raf = 0, last = 0, t = STILL_TIME;

  const fit = () => {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = Math.max(1, Math.round(canvas.clientWidth * dpr));
    const h = Math.max(1, Math.round(canvas.clientHeight * dpr));
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
    r.resize(w, h, dpr);
    r.draw(t);
  };
  const frame = (now: number) => {
    if (last) t += Math.min(0.05, (now - last) / 1000);
    last = now;
    r.draw(t);
    raf = requestAnimationFrame(frame);
  };
  const update = () => {
    const run = visible && !document.hidden && !reduce.matches;
    if (run && !raf) { last = 0; raf = requestAnimationFrame(frame); }
    if (!run && raf) { cancelAnimationFrame(raf); raf = 0; }
    if (reduce.matches) { t = STILL_TIME; r.draw(t); }
  };
  new ResizeObserver(fit).observe(canvas);
  new IntersectionObserver((entries) => { visible = entries.some((e) => e.isIntersecting); update(); }).observe(canvas);
  document.addEventListener("visibilitychange", update);
  reduce.addEventListener("change", update);
  fit();
}

document.querySelectorAll<HTMLCanvasElement>("canvas[data-mesh]").forEach(start);
