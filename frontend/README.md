# VECTRA Frontend

Web frontend for VECTRA, the voice-based library assistant for Universitas
Diponegoro. It lives in `frontend/` next to the backend in `backend/`.

Right now the frontend is a visualizer shell: a circular audio visualizer on
the left, and a placeholder workspace panel on the right. It is not wired to
the backend yet — see "Status" below.

## Prerequisites

- Node.js 20.19+ or 22.12+ (required by Vite 8)
- npm

## Running locally

```bash
cd frontend
npm install
npm run dev
```

Vite prints the local URL (usually `http://localhost:5173`). The microphone
visualizer needs a secure context, so use `localhost` or HTTPS — the browser
will block `getUserMedia` on plain HTTP origins other than `localhost`.

## Scripts

| Command           | What it does                          |
| ----------------- | ------------------------------------- |
| `npm run dev`     | Start the Vite dev server             |
| `npm run build`   | Build for production into `dist/`     |
| `npm run preview` | Preview the production build locally  |
| `npm run lint`    | Run ESLint over the project           |

Note: `npm run lint` currently fails because `typescript` and
`typescript-eslint` are referenced by the config but are not in
`devDependencies` yet. The build does not typecheck either — it is plain
`vite build`, so run `tsc` yourself if you need type checking.

## What's in here

- `src/components/` — visualizer canvas, mic button, debug panels
- `src/features/` — `VisualizerProvider` (state + mic handling) and the
  developer debug panel
- `src/hooks/` — `useMicrophoneInput`, `useCircularVisualizer`, `useTheme`
- `src/animations/` — GSAP entrance, pixel-reveal, and theme transition
  animations
- `src/config/` — visualizer states, wave config, debug flag
- `src/types/` — shared TypeScript types
- `src/pages/` / `src/layouts/` — the main page and the two-pane layout

The visualizer has four states (`src/types/visualizer.ts`): `idle`,
`loading`, and `playing` with source `user` (live microphone input via
Web Audio `AnalyserNode`) or `model`. The `model` state is currently only
reachable as a simulation from the debug panel — there is no TTS integration
yet.

Theme (light/dark) is stored in `localStorage`, applied on the root element,
and animated with a circular reveal. The debug panel is toggled by
`DEBUG_MODE` in `src/config/debug.config.ts`, which is currently `true` —
set it to `false` for production builds.

## Status

- Not connected to the backend in `../backend/` yet (no API calls).
- The right-hand workspace panel is still a placeholder.
- No tests yet.
