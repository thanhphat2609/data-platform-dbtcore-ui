# Design system

Generated with [ui-ux-pro-max-skill](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) (MIT), then adjusted by us. Tokens live in `apps/web/src/styles/tokens.css`; components must use tokens, never hex values.

Regenerate or explore alternatives (from a checkout of that repo):

```bash
python3 .claude/skills/ui-ux-pro-max/scripts/search.py \
  "developer data platform dbt job orchestration dashboard lineage" \
  --design-system -p "data-platform-dbtcore-ui" --density 7 --motion 3 --variance 3
```

## Direction

An internal operations tool used for long sessions: **dense, calm, keyboard-friendly**. App shell (sidebar, filterable table, detail panel), not a marketing page. Light and dark; dark follows the OS setting.

## Where we deviate from the generated output

| Generated | Ours | Why |
|---|---|---|
| Body text `#1E3A8A` (deep blue) | `#0F172A` slate | Blue body text is tiring over long sessions |
| Light palette only | Added dark palette and run-status colors | Data tools are used all day; status needs its own scale |
| Scroll-reveal GSAP motion | Not used | It is a marketing pattern; an ops UI should not animate content in |
| Heading font Fira Code everywhere | Mono for headings, IDs, branches and numbers; Fira Sans for body | Keeps code-like data scannable |

## Rules we adopt from the skill's checklist

- Icons are SVG (lucide), never emoji.
- Status is shown by **icon + text + color**, never color alone.
- Visible keyboard focus on every interactive element; `prefers-reduced-motion` respected.
- Contrast at least 4.5:1 for text; check at 375, 768, 1024 and 1440 px.

## Our own rules

- **Name**: the UI is called **Strata** (sidebar, sign-in, browser tab), from `apps/web/src/brand.ts` only. The repository and the `DBTUI_*` settings keep their names.
- **Form rows line up**: fields side by side have their labels on one line and their boxes on one line, whatever the hint text below each. Form grids are top-aligned; every input, select and the buttons beside them are `--control-height` tall; a button beside fields (no label of its own) is pushed down by `--label-height` + the field gap. `make screenshots` checks every page and fails if a row's boxes start at different heights (`apps/web/scripts/alignment.mjs`).
- **Table actions** stay on one line (`.cell-actions`).
- **Theme**: light, dark or the system's (Settings → Appearance, or the palette). `theme.ts` sets `<html data-theme>` before the first paint; `tokens.css` holds both palettes. Never read `prefers-color-scheme` in CSS directly.
- **Keyboard**: Ctrl/Cmd+K opens the command palette (`src/keyboard/`), `?` the shortcut list, `g` then a key a page (keys in `src/nav.ts`). Single-key shortcuts never fire while typing in a field or the code editor. Dialogs (`components/Dialog.tsx`) take focus, keep Tab inside, close on Escape and give focus back.
- **States**: every page uses the shared states from `components/states.tsx`:
    - *Loading*: `<Loading what="jobs" />`, shown after 300 ms so fast loads do not flash; never a blank page or a zero that looks like data.
    - *Empty*: a title that says what is missing, one line on what it is for, and the next step as a button (shown only to roles that can take it).
    - *Error*: `<ErrorBanner error onRetry>` in plain words with what to do (`describeError`), and **Try again** for failed loads. A 404 of the page's own subject is an empty state ("This run does not exist"), not a red banner.
    - *Crash*: `ErrorBoundary` keeps a page's crash inside the page; moving to another page clears it.

## Generated reference (unedited)

#### Design System: data-platform-dbtcore-ui

#### Design Dials
- **Variance:** 3/10 — Centered / Minimal
- **Motion:** 3/10 — Subtle
- **Density:** 7/10 — Standard

#### Pattern
- **Name:** App Shell (Sidebar + Filterable Data Table + Detail Panel)
- **Conversion Focus:** Internal application workflow — optimize for scan speed, keyboard navigation, and data density rather than marketing conversion.
- **CTA Placement:** Toolbar action buttons (no marketing hero or trial CTA)
- **Color Strategy:** High-contrast neutral surfaces, crisp 1px borders, semantic status badges
- **Sections:** Sidebar / Top Navigation > Filter & Search Bar > KPI / Status Strip > Primary Data Table > Detail Panel

#### Style
- **Name:** Minimalism & Swiss Style
- **Mode Support:** Light supported | Dark supported
- **Keywords:** Clean, simple, spacious, functional, white space, high contrast, geometric, sans-serif, grid-based, essential
- **Best For:** Enterprise apps, dashboards, documentation sites, SaaS platforms, professional tools
- **Performance:** cost:low|drivers:none | **Accessibility:** risk:low|requires:contrast-text-4.5,keyboard,visible-focus,reduced-motion

#### Colors
| Role | Hex | CSS Variable |
|------|-----|--------------|
| Primary | `#1E40AF` | `--color-primary` |
| On Primary | `#FFFFFF` | `--color-on-primary` |
| Secondary | `#3B82F6` | `--color-secondary` |
| On Secondary | `#000000` | `--color-on-secondary` |
| Accent/CTA | `#D97706` | `--color-accent` |
| On Accent/CTA | `#000000` | `--color-on-accent` |
| Background | `#F8FAFC` | `--color-background` |
| Foreground | `#1E3A8A` | `--color-foreground` |
| Card | `#FFFFFF` | `--color-card` |
| Card Foreground | `#1E3A8A` | `--color-card-foreground` |
| Muted | `#E9EEF6` | `--color-muted` |
| Muted Foreground | `#475569` | `--color-muted-foreground` |
| Border | `#DBEAFE` | `--color-border` |
| Destructive | `#DC2626` | `--color-destructive` |
| On Destructive | `#FFFFFF` | `--color-on-destructive` |
| Ring | `#1E40AF` | `--color-ring` |

*Notes: Blue data + amber highlights [Accent adjusted from #F59E0B]*

#### Typography
- **Heading:** Fira Code
- **Body:** Fira Sans
- **Mood:** dashboard, data, analytics, code, technical, precise
- **Best For:** Dashboards, analytics, data visualization, admin panels
- **Google Fonts:** https://fonts.googleapis.com/css2?family=Fira+Code:wght@400;500;600;700&family=Fira+Sans:wght@300;400;500;600;700&display=swap
- **CSS Import:**
```css
@import url('https://fonts.googleapis.com/css2?family=Fira+Code:wght@400;500;600;700&family=Fira+Sans:wght@300;400;500;600;700&display=swap');
```

#### Key Effects
Subtle hover (200-250ms), smooth transitions, sharp shadows if any, clear type hierarchy, fast loading

#### Motion
**Scroll Reveal** (Subtle) — Trigger: scroll (viewport enter) | Duration: 300-400ms | Easing: `power1.out`
```js
gsap.from(el, { opacity: 0, y: 12, duration: 0.35, ease: 'power1.out', scrollTrigger: { trigger: el, start: 'top 90%', toggleActions: 'play none none reverse' } });
```
*Framework notes: Requires the ScrollTrigger plugin registered once via gsap.registerPlugin(ScrollTrigger); Use matchMedia('(prefers-reduced-motion: reduce)') to skip non-essential motion and render the final state immediately*
- ✅ Keep the y offset small (8-16px) so it reads as a fade, not a slide
- ❌ Don't reveal below-the-fold content needed for SEO/crawlers as invisible-by-default without a no-JS fallback

#### Avoid (Anti-patterns)
- Ornate design
- No filtering

#### Pre-Delivery Checklist
- [ ] No emojis as icons (use SVG: Heroicons/Lucide)
- [ ] cursor-pointer on all clickable elements
- [ ] Hover states with smooth transitions (150-300ms)
- [ ] Light mode: text contrast 4.5:1 minimum
- [ ] Focus states visible for keyboard nav
- [ ] prefers-reduced-motion respected
- [ ] Responsive: 375px, 768px, 1024px, 1440px

