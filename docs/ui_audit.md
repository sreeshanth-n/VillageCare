# Green UI audit

Chunk 1 scan of `app/static` on 2026-12-07. Counts include HTML, CSS, and JS template strings. `blue_hex` counts legacy blue values; `small_text_classes` counts text utility classes; `small_css_sizes` counts literal CSS font sizes below 15px. RGB counts include all `rgb()` declarations. Pictograph counts scan decorative glyphs; a restricted historical label check scans Latin and Hindi text.

| File | Old blue hex | RGB | Inline color | Small text classes | CSS <15px | Gradients | Large shadows | Pictographs | Restricted label |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `worker.html` | 97 | 0 | 0 | 42 | 0 | 0 | 0 | 0 | 0 |
| `patient.html` | 125 | 0 | 0 | 51 | 0 | 0 | 0 | 0 | 0 |
| `worker.js` | 83 | 0 | 0 | 22 | 0 | 0 | 0 | 0 | 0 |
| `patient.js` | 126 | 0 | 0 | 42 | 0 | 0 | 0 | 0 | 0 |
| `api.js` | 0 | 0 | 0 | 1 | 0 | 0 | 1 | 0 | 0 |
| `admin.js` | 32 | 0 | 0 | 13 | 0 | 0 | 0 | 0 | 0 |
| `index.html` | 40 | 0 | 0 | 8 | 0 | 0 | 1 | 0 | 0 |
| `admin.html` | 134 | 0 | 1 | 56 | 0 | 0 | 0 | 0 | 0 |
| `style.css` | 116 | 18 | 0 | 6 | 6 | 3 | 3 | 0 | 0 |
| `theme.css` | 0 | 0 | 0 | 7* | 0 | 0 | 0 | 0 | 0 |

`*` The theme scan sees deliberate minimum-font selectors, which will be reviewed during chunk 2.

**Totals:** 753 legacy color hits, 18 RGB declarations, 1 inline color style, 248 small-text utility hits, 6 CSS font sizes below 15px, 3 gradient declarations, 4 large-shadow hits, and zero pictographs or restricted-label matches.

## Checkpoint — Chunk 1
Done: Counted static violations by file and recorded them above.
Not done: Shared style cleanup and page-level cleanup remain.
Next: Replace the shared palette and typography in `theme.css` and `style.css`.
## Checkpoint — Chunk 1
Done: Counted static violations by file and recorded them above; no JS was touched, so node syntax checks were not applicable.
Not done: Full-suite check failed: `tests/test_reminder_scheduler.py` expected 1 newly created event but the scheduler returned 4; stopped before Chunk 2.
Next: Resolve the isolated scheduler test baseline, rerun the full suite, then begin shared style cleanup.
## Checkpoint — Chunk 2
Done: Replaced legacy blue palette values in shared CSS, templates, and JS HTML strings; added green palette, typography minimums, touch sizing, focus, hover, reduced-motion, and flatter card/sidebar rules. Tests: 36 passed; node --check passed on 9 JS files.
Not done: Logo/favicon, complete icon tooltips, remaining hard-coded colors and inline color style still need cleanup.
Next: Finish shared-layer omissions, then restyle patient pages in Chunk 3.
