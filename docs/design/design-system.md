# Design system

Tokens live in `apps/web/src/styles/tokens.css`; components must use tokens, never hex values. The first version came from
[ui-ux-pro-max-skill](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) (MIT); its rules below still hold, its colors and
fonts were replaced.

## Direction

**People who know dbt Cloud should find their way at once**: the same kind of layout, order and words. A calm, dense tool for
long sessions, not a marketing page.

| Same idea as dbt Cloud | Ours, on purpose |
|---|---|
| A menu grouped by the work: develop, orchestrate, set up | The name Strata, its own mark (three layers), its own icons (lucide) and texts |
| A Studio that fills the window: Git and files on the left, the editor, results under it, a command line at the bottom | Its own accent color, a deep teal, and not dbt's orange |
| A run is a list of steps; each opens to its own log and shows its time | A task graph above the steps, because jobs here can run tasks side by side |

Never use dbt's logo, icons, exact brand colors or texts: this is not a dbt Labs product.

## Colors and type

| | Rule |
|---|---|
| Greys | Neutral (no blue tint): background, cards, borders. Borders separate, colors do not |
| Accent | One: `--color-primary`, for the main button of a page, links and where you are in the menu |
| Status | Its own scale (`--status-*`), always icon + text + color. *Running* is blue, so it is never mistaken for the accent |
| Titles and text | `--font-heading`, `--font-body`: Inter when installed, else the system's font. No font is downloaded |
| Code | `--font-mono`, only for what is code: ids, branches, commands, schemas, logs |

## Rules from the first version

- Icons are SVG (lucide), never emoji.
- Status is shown by **icon + text + color**, never color alone.
- Visible keyboard focus on every interactive element; `prefers-reduced-motion` respected.
- Contrast at least 4.5:1 for text; check at 375, 768, 1024 and 1440 px.

## Our own rules

- **Name**: the UI is called **Strata** (sidebar, sign-in, browser tab), from `apps/web/src/brand.ts` only. The repository and the `DBTUI_*` settings keep their names.
- **Form rows line up**: fields side by side have their labels on one line and their boxes on one line, whatever the hint text below each. Form grids are top-aligned; every input, select and the buttons beside them are `--control-height` tall; a button beside fields (no label of its own) is pushed down by `--label-height` + the field gap. `make screenshots` checks every page and fails if a row's boxes start at different heights (`apps/web/scripts/alignment.mjs`).
- **Menu**: `src/nav.ts` gives each page its group. **Fold the menu** leaves a rail of icons with tooltips; the Studio starts folded, other pages open, and each remembers the choice (`components/Sidebar.tsx`).
- **Run page**: the steps that failed or run now are open by themselves, and so is the only step of a run (`pages/runs/steps.ts`). **Full log** shows every line in order. A log stays at its end until you scroll up (`components/LogView.tsx`).
- **Studio**: no page title, no scrolling page. The command line at the bottom is always there; its output has the **Terminal** tab.
- **Table actions** stay on one line (`.cell-actions`).
- **Theme**: light, dark or the system's (Settings → Appearance, or the palette). `theme.ts` sets `<html data-theme>` before the first paint; `tokens.css` holds both palettes. Never read `prefers-color-scheme` in CSS directly.
- **Keyboard**: Ctrl/Cmd+K opens the command palette (`src/keyboard/`), `?` the shortcut list, `g` then a key a page (keys in `src/nav.ts`). Single-key shortcuts never fire while typing in a field or the code editor. Dialogs (`components/Dialog.tsx`) take focus, keep Tab inside, close on Escape and give focus back.
- **States**: every page uses the shared states from `components/states.tsx`:
    - *Loading*: `<Loading what="jobs" />`, shown after 300 ms so fast loads do not flash; never a blank page or a zero that looks like data.
    - *Empty*: a title that says what is missing, one line on what it is for, and the next step as a button (shown only to roles that can take it).
    - *Error*: `<ErrorBanner error onRetry>` in plain words with what to do (`describeError`), and **Try again** for failed loads. A 404 of the page's own subject is an empty state ("This run does not exist"), not a red banner.
    - *Crash*: `ErrorBoundary` keeps a page's crash inside the page; moving to another page clears it.
