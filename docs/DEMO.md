# Five-minute demo

Shows the reference wedding (`DEMO_WEDDING.json`): a delay and an extra request become one reviewed revision,
published once, with fixed starts kept and one instruction per changed assignment. Everything runs locally
with synthetic users; no message leaves the machine.

## Before the audience arrives (about 3 minutes, once)

```bash
make up                                     # build and start; waits until healthy
set -a; . ./.env; set +a
EVENT=$(docker compose exec -T -e SEED_PASSWORD api eventflow-seed --force | grep -oE '[0-9a-f-]{36}' | tail -1)
EVENTFLOW_PASSWORD="$SEED_PASSWORD" scripts/ops.py clock "$EVENT" 2027-06-12T16:45 0   # freeze at 16:45
echo "http://localhost:3000/events/$EVENT"; echo "password: $SEED_PASSWORD"
```

Open three browser windows, each in its own private/incognito session so the logins stay separate:

| Window | Size | Sign in as |
|---|---|---|
| A, coordinator | full screen | `coordinator@eventflow.test` |
| B, photographer | phone (DevTools device mode, e.g. 390 × 844) | `photographer@eventflow.test` |
| C, kitchen | phone | `kitchen@eventflow.test`, then switch the language to Deutsch in the header |

Open the event link in all three. For the request in step 2 use a fourth window as `bestman@eventflow.test`,
or do it in B after signing out.

## Script

**0:00 Control room (A).** Dark live view: local time 16:45, revision 1, portrait shoot running, next fixed
start Dinner 18:00, connection "Live". "Everyone sees the same published plan. Nothing changes without me."

**0:40 Report a delay (B).** The photographer taps **+30 min**. The view shows the resulting end, 17:30,
before anything is sent; tap **Confirm**. In A the shoot immediately shows the new forecast and an overrun
chip. "A report is a fact. It does not change anyone's plan yet."

**1:20 Ask for an extra item (best man).** **Request an item** → title "Additional speech", 10 minutes, after
*Speech*, before *Wedding game*, resources Couple and DJ → **Send request**. The best man is told it stays
pending until the coordinator approves. C (kitchen) still shows no instruction.

**2:00 Review (A).** After a moment **Review changes** appears. The drawer lists the consequences in plain language:
*Dinner stays at 18:00. First dance stays at 21:00. 5 minutes remain before First dance.* It shows the
side-by-side changes (group photos 17:30–18:00, the new speech 19:30–19:45 … cake 20:25) and who is affected.
"The solver proposes; it never publishes. Fixed starts are hard rules."

**3:00 Publish (A).** **Publish and notify** → "Revision 2 published." Point out: one publish, even if two coordinators
click at once (tested); nothing changed for people whose times are unchanged.

**3:30 Instructions (C).** The kitchen sees exactly one instruction in German: *Cake cutting 20:00 → 20:25*.
Dinner stays at 18:00, so there is no instruction for it. Tap **Bestätigen**; A shows the acknowledgement.

**4:10 When it cannot work (optional, new seed).** Seed again and freeze the clock as above. As the
photographer enter **Remaining minutes 50** (17:35) and confirm. A shows **Blocked** instead of Review:
"Dinner has a fixed start at 18:00; Portrait shoot runs until its forecast" with a rule-change form, and
revision 1 stays published. "If there is no valid plan, the system says why and changes nothing."

**4:40 Fallbacks.** Plan view → **Print run sheet** (paper plan of record), **Export CSV**. Mention the runbook:
pause dispatch, replay parked messages, worker restart without loss (`docs/RUNBOOK.md`).

## Reset

`make seed` adds another copy; `make clean && make up` starts from an empty database.

The same flow is automated in `tests/e2e/specs/walkthrough.spec.ts` (`make e2e`).
