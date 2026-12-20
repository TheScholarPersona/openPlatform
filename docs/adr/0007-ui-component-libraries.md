# ADR 0007: UI component libraries

Status: accepted (follow-up to Task 06)

## Context

The pilot web client (ADR 0006) used hand-written CSS classes. The project owner asked to use popular UI
libraries. The design tokens from DESIGN_SYSTEM.md (light planning mode, dark live mode, 44 px touch
targets, visible focus, reduced motion, print) and every E2E contract (test ids, accessible names, labels)
must stay unchanged. Only freely accessible dependencies may be used.

## Decision

* **Tailwind CSS v4** (`tailwindcss`, `@tailwindcss/postcss`, `tw-animate-css`) for styling. The design
  tokens remain CSS variables in `:root` (planning) and `.live` (live mode); `@theme inline` maps them to
  Tailwind colors. A custom variant `live:` covers the dark live mode.
* **shadcn/ui pattern on Radix UI** (`radix-ui`, `class-variance-authority`, `clsx`, `tailwind-merge`). The
  components under `apps/web/src/components/ui/` (button, badge, card, input, label, checkbox, sheet, tabs,
  table, alert, toaster) are written in the shadcn/ui style and are owned by this repository. The shadcn CLI
  was not used because its registry is not reachable from the build environment.
* **lucide-react** for icons. Icons are decorative (`aria-hidden`) unless they carry meaning on their own,
  for example the lock on fixed slots, which has an `aria-label`.
* **sonner** for transient confirmations (computing, published, request sent). Errors and blockers stay as
  inline alerts with `role="alert"`, because a toast disappears and must not be the only place for a
  failure.
* **The decision drawer is a Radix Dialog (Sheet).** Radix provides the focus trap, Escape and focus
  return; on open, focus moves to the drawer title. The drawer portals outside the page, so it gets the
  `live` class when opened from the control room.
* **Automated accessibility audit:** `tests/e2e/specs/a11y.spec.ts` checks every view with axe-core
  (WCAG 2.0/2.1 A and AA) as part of `make verify`.
* **Native `<select>` stays** (styled as `NativeSelect`). It is accessible on phones without extra code, and
  the E2E tests select options by label.

## Licenses

| Package | Version | License |
| --- | --- | --- |
| tailwindcss, @tailwindcss/postcss | 4.3.5 | MIT |
| tw-animate-css | 1.5.0 | MIT |
| radix-ui | 1.9.1 | MIT |
| class-variance-authority | 0.7.1 | Apache-2.0 |
| clsx | 2.1.1 | MIT |
| tailwind-merge | 3.7.3 | MIT |
| lucide-react | 1.94.0 | ISC |
| sonner | 2.0.8 | MIT |
| @axe-core/playwright (E2E tests only, not shipped) | 4.14.1 | MPL-2.0 |

## Consequences

* The look is consistent and easier to extend; new screens reuse the `ui` components.
* The bundle grows by the Radix primitives in use and the icons imported; Tailwind emits only used classes.
* The migration surfaced a race: a language chosen while the session was still loading was overwritten
  by the stored locale. The session provider now keeps that choice and stores it once the session arrives.
