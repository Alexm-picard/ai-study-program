# demo

The launch/demo video for StudyForesight and everything used to build it.

| Path | What it is |
|------|------------|
| `demo.mp4` | The rendered video — 1920×1080, H.264/AAC, 21.6s. |
| `demo.jpg` | Poster frame, used as the thumbnail in the root `README.md`. |
| `composition-brief.md` | The build brief handed to the composition. |
| `composition/` | The [HyperFrames](https://hyperframes.heygen.com) project that renders `demo.mp4`. |

Every frame is built from the real app's own design tokens
(`frontend/src/features/shared/retroTokens.ts` and `frontend/src/index.css`), so the
video matches the product rather than approximating it.

## Re-rendering

```bash
cd composition
npm run check     # validate the composition
npm run dev       # live preview
npm run render    # re-render to MP4
```

The CLI version is pinned in `composition/package.json` so the render stays reproducible.

## Third-party assets

`composition/assets/` bundles media that StudyForesight did not create — a background
music track, UI/impact/keyboard sound effects, and the Kalam and Patrick Hand fonts.
They are vendored so the render is reproducible. Their original licences and
attribution requirements apply and are **not** covered by this repository's licence;
check each source before reusing them outside this video.
