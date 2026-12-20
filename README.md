# Build an event control system

## Decision C

Build an independent application for live event teams. Adopt the separation of order management, message routing and workflow execution seen in OpenWMS.org. Write original domain code. Do not fork OpenWMS, import warehouse modules or require an OpenWMS installation.

## The first release

At 16:45 a photographer reports a 17:30 finish. A coordinator receives a request for another ten-minute speech. Dinner stays at 18:00, the first dance at 21:00. Give the coordinator a feasible revision, explain each move and let them decide before anyone receives new instructions.

## How to use this package

Extract the archive at the root of a fresh project. Open that directory in Claude Code or Codex. Paste START_PROMPT.md. Both agent entry files refer to the same working agreement. Track actual implementation separately in PROGRESS.md. This package specifies the product and supplies a test fixture.

## Assumptions to validate in a pilot

The default scope is a bilingual, event-specific PWA for planners and venues. Use a modular monolith, Python scheduling and human approval. These choices are reversible. Revisit them after five pilot teams have tried live events. Defer billing, generic workflow authoring and native apps.

## Reading order

Start with PRD and ARCHITECTURE. Follow the numbered tasks. The domain and scheduling rules govern conflicts with illustrative UI text. DEMO_WEDDING.json is the reference case. Run python3 verify_demo.py before implementation to check its arithmetic.
