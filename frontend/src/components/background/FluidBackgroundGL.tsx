import { useEffect, useRef } from "react";
import { Renderer, Program, Mesh, Triangle, RenderTarget, Color } from "ogl";
import "@/styles/fluid-background-gl.css";

export interface FluidGLTheme {
  col1: string;
  col2: string;
  col3: string;
  col4: string;
  scale: number;
  warp: number;
  speed: number;
  detail: number;
  contrast: number;
  saturation: number;
  vignette: number;
  grain: number;
  blur: number;
}

export const GL_PRESETS: Record<"idle" | "unsure" | "confident", FluidGLTheme> = {
  idle: {
    col1: "#FBFCFF",
    col2: "#E5ECFF",
    col3: "#4E7BEA",
    col4: "#DCE9FF",
    scale: 1.9,
    warp: 0.35,
    speed: 0.12,
    detail: 0.8,
    contrast: 1,
    saturation: 1.05,
    vignette: 0.12,
    grain: 0.02,
    blur: 1,
  },
  unsure: {
    col1: "#EDEDED",
    col2: "#FFFFFF",
    col3: "#FFCCCC",
    col4: "#FE7171",
    scale: 1.5,
    warp: 0.85,
    speed: 0.08,
    detail: 0.75,
    contrast: 0.95,
    saturation: 0.35,
    vignette: 0.22,
    grain: 0.03,
    blur: 0.32,
  },
  confident: {
    col1: "#B8D2FF",
    col2: "#E0E2FF",
    col3: "#CDF7FE",
    col4: "#D0C2FF",
    scale: 1.65,
    warp: 1.35,
    speed: 0.11,
    detail: 0.8,
    contrast: 1,
    saturation: 0.95,
    vignette: 0,
    grain: 0.015,
    blur: 0.31,
  },
};

const VERT = /* glsl */ `
attribute vec2 uv;
attribute vec2 position;
varying vec2 vUv;
void main() {
  vUv = uv;
  gl_Position = vec4(position, 0.0, 1.0);
}
`;

const FRAG = /* glsl */ `
precision highp float;

varying vec2 vUv;

uniform vec2 uRes;
uniform float uTime;
uniform float uScale;
uniform float uWarp;
uniform float uDetail;
uniform float uContrast;
uniform float uSat;
uniform float uVignette;
uniform float uGrain;
uniform vec3 uC1;
uniform vec3 uC2;
uniform vec3 uC3;
uniform vec3 uC4;

float hash(vec2 p) {
  return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123);
}

float noise(vec2 p) {
  vec2 i = floor(p);
  vec2 f = fract(p);
  vec2 u = f * f * (3.0 - 2.0 * f);
  return mix(
    mix(hash(i), hash(i + vec2(1.0, 0.0)), u.x),
    mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), u.x),
    u.y
  );
}

float fbm(vec2 p) {
  float v = 0.0;
  float a = 0.5;
  for (int i = 0; i < 4; i++) {
    v += a * noise(p);
    p = p * 2.03 + 11.7;
    a *= 0.5;
  }
  return v;
}

void main() {
  vec2 uv = vUv;
  float aspect = uRes.x / uRes.y;
  vec2 p = (uv - 0.5) * vec2(aspect, 1.0) * uScale;
  float t = uTime;

  vec2 q = vec2(
    fbm(p + t * 0.25),
    fbm(p + vec2(5.2, 1.3) - t * 0.2)
  );
  vec2 r = vec2(
    fbm(p + uWarp * q * uDetail + vec2(1.7, 9.2) + t * 0.18),
    fbm(p + uWarp * q * uDetail + vec2(8.3, 2.8) - t * 0.15)
  );
  float f = fbm(p + uWarp * r);
  // normalise + sharpen so the bands read as liquid, not haze
  f = smoothstep(0.2, 0.78, f);

  vec3 col = mix(uC1, uC2, smoothstep(0.05, 0.55, f));
  col = mix(col, uC3, smoothstep(0.45, 0.92, f) * smoothstep(0.15, 0.85, r.x));
  col = mix(col, uC4, smoothstep(0.62, 1.0, f) * smoothstep(0.2, 0.9, r.y));
  // thin specular ridge where the field folds, gives the liquid sheen
  col += vec3(0.05) * smoothstep(0.42, 0.5, abs(f - 0.5)) * uContrast;

  col = (col - 0.5) * uContrast + 0.5;

  float luma = dot(col, vec3(0.2126, 0.7152, 0.0722));
  col = mix(vec3(luma), col, uSat);

  col *= 1.0 - uVignette * smoothstep(0.25, 0.85, length(uv - 0.5) * 1.45);
  col += (hash(uv * uRes + fract(uTime)) - 0.5) * uGrain;

  gl_FragColor = vec4(col, 1.0);
}
`;

const GAUSS_FRAG = /* glsl */ `
precision highp float;

varying vec2 vUv;

uniform sampler2D tMap;
uniform vec2 uDir;
uniform float uRadius;

// Separable Gaussian, 25 taps. uRadius is in texels of the blur target.
void main() {
  vec3 sum = texture2D(tMap, vUv).rgb;
  float wsum = 1.0;
  float sigma = 4.0;

  for (int i = 1; i <= 12; i++) {
    float x = float(i);
    float w = exp(-(x * x) / (2.0 * sigma * sigma));
    vec2 o = uDir * (x * uRadius / 12.0);
    sum += (texture2D(tMap, vUv + o).rgb + texture2D(tMap, vUv - o).rgb) * w;
    wsum += 2.0 * w;
  }

  gl_FragColor = vec4(sum / wsum, 1.0);
}
`;

const MIX_FRAG = /* glsl */ `
precision highp float;

varying vec2 vUv;

uniform sampler2D tA;
uniform sampler2D tB;
uniform float uMix;

void main() {
  gl_FragColor = vec4(mix(texture2D(tA, vUv).rgb, texture2D(tB, vUv).rgb, uMix), 1.0);
}
`;

const toRgb = (hex: string): [number, number, number] => {
  const c = new Color(hex);
  return [c.r, c.g, c.b];
};

export function FluidBackgroundGL({
  theme,
  duration = 1.6,
}: {
  theme: FluidGLTheme;
  duration?: number;
}) {
  const hostRef = useRef<HTMLDivElement | null>(null);
  const targetRef = useRef(theme);
  const durationRef = useRef(duration);

  targetRef.current = theme;
  durationRef.current = duration;

  useEffect(() => {
    const host = hostRef.current;
    if (!host) return;

    const renderer = new Renderer({
      dpr: Math.min(window.devicePixelRatio || 1, 2),
      alpha: false,
      // lab: keep the frame readable so screenshots/pixel checks work
      preserveDrawingBuffer: true,
    });
    const gl = renderer.gl;
    const canvas = gl.canvas as HTMLCanvasElement;
    canvas.className = "fluid-bg-gl__canvas";
    host.appendChild(canvas);

    const start = targetRef.current;
    const uniforms = {
      uRes: { value: [1, 1] },
      uTime: { value: 0 },
      uScale: { value: start.scale },
      uWarp: { value: start.warp },
      uDetail: { value: start.detail },
      uContrast: { value: start.contrast },
      uSat: { value: start.saturation },
      uVignette: { value: start.vignette },
      uGrain: { value: start.grain },
      uC1: { value: toRgb(start.col1) },
      uC2: { value: toRgb(start.col2) },
      uC3: { value: toRgb(start.col3) },
      uC4: { value: toRgb(start.col4) },
    };

    const program = new Program(gl, { vertex: VERT, fragment: FRAG, uniforms });
    const scene = new Mesh(gl, { geometry: new Triangle(gl), program });

    // Blur = separable Gaussian (H then V) run down a 4-level cascade
    // (half, quarter, eighth, sixteenth res). Each level doubles the effective
    // sigma; the deep result is mixed over the shallow one so small blur
    // values stay crisp instead of being softened by the upscale.
    const makeTarget = () => new RenderTarget(gl, { width: 1, height: 1, depth: false });
    const rtA = makeTarget(); // half
    const rtB = makeTarget(); // half (ping-pong)
    const rtC = makeTarget(); // quarter
    const rtD = makeTarget(); // quarter (ping-pong)
    const rtE = makeTarget(); // eighth
    const rtF = makeTarget(); // eighth (ping-pong)
    const rtG = makeTarget(); // sixteenth
    const rtH = makeTarget(); // sixteenth (ping-pong)

    const gaussProgram = new Program(gl, {
      vertex: VERT,
      fragment: GAUSS_FRAG,
      uniforms: {
        tMap: { value: rtA.texture },
        uDir: { value: [0, 0] },
        uRadius: { value: 0 },
      },
    });
    const gaussScene = new Mesh(gl, { geometry: new Triangle(gl), program: gaussProgram });

    const mixProgram = new Program(gl, {
      vertex: VERT,
      fragment: MIX_FRAG,
      uniforms: {
        tA: { value: rtA.texture },
        tB: { value: rtH.texture },
        uMix: { value: 0 },
      },
    });
    const mixScene = new Mesh(gl, { geometry: new Triangle(gl), program: mixProgram });

    let texel: [number, number][] = [];

    const resize = () => {
      renderer.setSize(host.clientWidth, host.clientHeight);
      uniforms.uRes.value = [gl.canvas.width, gl.canvas.height];
      const levels = [2, 4, 8, 16];
      const dims = levels.map((d) => [
        Math.max(2, Math.floor(gl.canvas.width / d)),
        Math.max(2, Math.floor(gl.canvas.height / d)),
      ]);
      const targets = [rtA, rtB, rtC, rtD, rtE, rtF, rtG, rtH];
      targets.forEach((t, i) => t.setSize(dims[Math.floor(i / 2)][0], dims[Math.floor(i / 2)][1]));
      texel = dims.map(([w, h]): [number, number] => [1 / w, 1 / h]);
    };
    window.addEventListener("resize", resize);

    const gaussPass = (
      src: typeof rtA["texture"],
      target: typeof rtA | undefined,
      dir: [number, number],
      radius: number,
    ) => {
      gaussProgram.uniforms.tMap.value = src;
      gaussProgram.uniforms.uDir.value = dir;
      gaussProgram.uniforms.uRadius.value = radius;
      renderer.render({ scene: gaussScene, target });
    };

    const current = {
      scale: start.scale,
      warp: start.warp,
      speed: start.speed,
      detail: start.detail,
      contrast: start.contrast,
      saturation: start.saturation,
      vignette: start.vignette,
      grain: start.grain,
      blur: start.blur,
      colors: [toRgb(start.col1), toRgb(start.col2), toRgb(start.col3), toRgb(start.col4)],
    };

    resize();

    let raf = 0;
    let last = performance.now();
    let time = 0;

    const frame = (now: number) => {
      const dt = Math.min((now - last) / 1000, 0.05);
      last = now;

      const target = targetRef.current;
      const k = 1 - Math.exp(-dt / Math.max(durationRef.current / 3, 0.05));

      current.scale += (target.scale - current.scale) * k;
      current.warp += (target.warp - current.warp) * k;
      current.speed += (target.speed - current.speed) * k;
      current.detail += (target.detail - current.detail) * k;
      current.contrast += (target.contrast - current.contrast) * k;
      current.saturation += (target.saturation - current.saturation) * k;
      current.vignette += (target.vignette - current.vignette) * k;
      current.grain += (target.grain - current.grain) * k;
      current.blur += (target.blur - current.blur) * k;

      const tColors = [target.col1, target.col2, target.col3, target.col4].map(toRgb);
      for (let i = 0; i < 4; i++) {
        for (let c = 0; c < 3; c++) {
          current.colors[i][c] += (tColors[i][c] - current.colors[i][c]) * k;
        }
      }

      uniforms.uScale.value = current.scale;
      uniforms.uWarp.value = current.warp;
      uniforms.uDetail.value = current.detail;
      uniforms.uContrast.value = current.contrast;
      uniforms.uSat.value = current.saturation;
      uniforms.uVignette.value = current.vignette;
      uniforms.uGrain.value = current.grain;
      uniforms.uC1.value = current.colors[0];
      uniforms.uC2.value = current.colors[1];
      uniforms.uC3.value = current.colors[2];
      uniforms.uC4.value = current.colors[3];

      time += dt * current.speed;
      uniforms.uTime.value = time;

      // radius in the source level's texels; 0 collapses the kernel to a copy
      const radius = current.blur * 36;

      renderer.render({ scene, target: rtA });

      // half res: the crisp end of the range
      gaussPass(rtA.texture, rtB, [texel[0][0], 0], radius);
      gaussPass(rtB.texture, rtA, [0, texel[0][1]], radius);
      // quarter res
      gaussPass(rtA.texture, rtC, [texel[0][0], 0], radius);
      gaussPass(rtC.texture, rtD, [0, texel[1][1]], radius);
      // eighth res
      gaussPass(rtD.texture, rtE, [texel[1][0], 0], radius);
      gaussPass(rtE.texture, rtF, [0, texel[2][1]], radius);
      // sixteenth res: the wide end of the range
      gaussPass(rtF.texture, rtG, [texel[2][0], 0], radius);
      gaussPass(rtG.texture, rtH, [0, texel[3][1]], radius);

      // fade the deep blur in as blur grows, so low values stay sharp
      mixProgram.uniforms.uMix.value = Math.min(1, Math.max(0, (current.blur - 0.2) / 0.6));
      renderer.render({ scene: mixScene });
      raf = requestAnimationFrame(frame);
    };

    raf = requestAnimationFrame(frame);

    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", resize);
      canvas.remove();
    };
  }, []);

  return <div ref={hostRef} aria-hidden className="fluid-bg-gl" />;
}
