# One interface in two modes

## Visual language

Use warm paper #FAF8F3, ink #102723 and white panels in planning mode. Switch to #102723 canvas, #203E37 panels and ivory #FFF8EC text in live mode. Reserve mint #A5E6C7 and gold #EBC891 for emphasis on dark surfaces. Use dark text on light controls.

## Typography and spacing

Use system sans with tabular numerals. Body 16 px, labels 14 px, headings 24 and 32 px. Use an 8 px spacing rhythm and targets at least 44 px high. Test at 360, 768 and 1440 px. Keep urgent actions reachable with one hand.

## Components

Build TimelineRow, ResourceLane, FixedBadge, ForecastChip, AlertQueue, PlanDiff, ApprovalBar and AckList. Include loading, empty, stale, disconnected, denied and retry states. Pair icons with labels. Never rely on color alone. Restore focus on drawer close and support reduced motion.

## Localization

Ship German and English dictionaries. Persist locale per user. Use local time with explicit date and zone on cross-day views. Keep translation keys independent from order state enums. Localize errors and plurals.

## Copy examples

“Dinner is fixed” / “Das Abendessen ist fix”. “Review changes” / “Änderungen prüfen”. “Publish and notify” / “Veröffentlichen und informieren”. “Plan changed. Review again.” / “Plan geändert. Bitte erneut prüfen.”
