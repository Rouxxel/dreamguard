# DreamGuard project audit

Read-only review of the whole project against the documentation set, conducted after
Phase 8 completion (commit `4a5bbe8`). Coverage: PRD, architecture, demo guide, READMEs,
the core library (`guard`, `checks`, `config`, `report`, `adapter`, `events`, `metrics`),
the simulator, all three action sources, backend services and routers, the frontend
stream/API layer, packaging, scripts, and CI. Nothing was changed during the audit.

Findings are grouped by severity: confirmed bugs, correctness/safety gaps, documentation
inconsistencies, test/CI gaps, and optional improvements.

---

## 1. Confirmed bugs / errors

### 1.1 Dead runtime dependencies in the core library — FIXED (Tier 2)

`pyproject.toml` declares `dreamlabs-client>=1.1.3` and `python-dotenv>=1.0` in the core
`dependencies`, but nothing under `src/dreamguard/` imports either of them:

- the live path uses the full `dreamlabs` package (the `live` extra), not `dreamlabs-client`;
- `dotenv` is only used by `scripts/` and `integrations/`.

Consequences: every install of the core library (including CI) pulls in packages that
contradict the "core has no web deps" design, and `dreamlabs-client` is the *wrong* SDK
for live use. Both belong in extras or should be removed.

### 1.2 `scripts/check_dream_sdk.py` gives wrong instructions — FIXED (Tier 2)

Its error message says to install with `".[dev]"`, but the `dream` module is not in the
`dev` extra — it is in `live`. Following its own advice cannot fix the failure it reports.
The script is also mostly superseded by `dream1_attempt.py --preflight`. Fix the message
or delete the script.

### 1.3 Partially-played chunks are recorded as `executed: false` — FIXED

In `GuardedController.submit` (`src/dreamguard/adapter.py`), if `robot.play()` raises or
is interrupted mid-chunk, the event records `executed=False` even though some rows
physically executed. Metrics then count that chunk as "prevented", inflating the
unsafe-prevention numbers. Edge case, but it is safety-reporting data.

### 1.4 `sessions_dir()` docstring lies — FIXED (Tier 1)

`backend/src/resources/session_service.py`: the docstring claims the directory is "read at
call time so it can be reconfigured", but it returns a module-level constant fixed at
import. Tests work around this by monkeypatching the constant. Cosmetic, but misleading.

---

## 2. Correctness / safety gaps

### 2.1 Velocity limits are checked against assumed, not actual, playback rate — FIXED (warning)

`check_velocity` scales joint deltas by `config.action_hz` (20 Hz). If a deployment plays
chunks slower or faster, the velocity check mis-scales proportionally. The sim happens to
match (20 Hz), so nothing is wrong today — but the coupling is invisible: nothing verifies
that the robot's actual `action_hz` equals the profile's. A startup warning comparing the
two, or passing the real rate through, would close this.

### 2.2 Profile arm-name typos are silently dropped — CORRECTED + FIXED (Tier 3)

*Correction: the original audit claim was largely wrong, verified by experiment when fixing.*
In fact `SafetyConfig.from_dict` already *rejected* unknown top-level profile keys, and a
typo'd arm name replacing a correct one already failed validation (because the correctly
named arm is then missing). The only real residual gap: an *extra* unknown key inside
`joint_limits` (alongside correct `right`/`left`) was silently ignored. That residual is
now fixed — unknown arm keys inside `joint_limits` are rejected at construction, with a
test pinning the behavior.

### 2.3 `Decision.MODIFY` would count as approved — FIXED (Tier 3)

`SafetyReport.approved` is implemented as `decision is not Decision.BLOCK`. MODIFY is
reserved/unimplemented so nothing breaks today, but the day someone implements it,
modifications would count as "approved" in metrics and the controller would play the
*original* action unless handled deliberately. Worth an explicit decision branch now
(e.g. raise on MODIFY in the controller until implemented).

### 2.4 Replay is not a faithful reproduction — PARTIALLY CORRECTED

*Partial correction: the compounding-divergence claim was overstated.* Because the sim is
deterministic and every run starts from the same home state, approve/block decisions in a
replay match the original run step for step — including for blocked chunks, which did not
move the arm in either the original or the replay. The real fidelity gaps are narrower:
(1) sessions that started from a non-home state replay from home, and (2) live runs let
physics evolve during network latency while replay runs as fast as possible.
Also note the current semantic is a defensible design, not a bug: replay answers "what
would DreamGuard do with this chunk stream now", evaluating against live sim state.
Evaluating against the recorded `observation_state` instead (exact decision reproduction)
remains a possible enhancement, not a correctness fix.

### 2.5 No operator-reset path in the backend — CORRECTED (was wrong)

*Correction: this finding was wrong.* The backend already implements the full operator-reset
path: a halted run pauses in the `halted` state inside `_wait_for_reset`, the
`POST /api/runs/{run_id}/reset` endpoint calls `controller.reset()` and notifies the run
thread, and the dashboard exposes a reset button in RunControls. Nothing to fix.

### 2.6 `SimRobot._renderers` mutated from multiple threads without synchronization — FIXED (Tier 2)

Appended in `_renderer()` on any rendering thread, removed in `close_thread_renderer`,
cleared in `close()`. Low risk (shutdown path), but a real race.

---

## 3. Documentation inconsistencies

- **Risk-score docs** — FIXED (Tier 1): `compute_risk`'s "violations are at least 70" claim is a property
  of the current weight table, not an invariant — a future low-weight violation would
  silently break the documented contract. Either enforce in code or soften the doc.
- **Gripper tolerance wording** — FIXED (Tier 1): the warning says out-of-range values are "clamped at
  execution". DreamGuard does not clamp anything — the *sim robot* clips to [0, 1] in
  `play()`. On different robot hardware nothing clamps, and within-tolerance out-of-range
  values would be sent verbatim. The wording overstates what is guaranteed.
- **`dream1.py` docstring** — FIXED (Tier 1): cites verification against `dreamlabs-client 1.1.7`; live
  verification actually used `dreamlabs 1.0.37`.
- The PRD and the rest of the documentation set are otherwise in good shape after Phase 8:
  the setup guide, file tree, and metrics match reality as far as verified.

---

## 4. Test / CI gaps

- **No CI job exercises the GL-less path deliberately** — FIXED: The November Windows CI failure
  (`gladLoadGL error`) happened because tests accidentally depended on rendering. Tests
  now stub frames, but nothing in CI *asserts* the backend keeps working with rendering
  unavailable (e.g. a test run with the rendering backend forced off). That coverage
  exists locally, not in CI.
- **Fixture decision pinning is manual** — FIXED: `tests/test_dream1_fixtures.py` pins expected
  decisions per recorded file — when new fixtures are added, someone must hand-update
  expectations. A small generator or documented workflow would prevent silent omission.
- **WebSocket reconnect/backoff has no test** — FIXED: four tests in `eventStream.test.tsx` cover the doubling, the 10 s cap, the reset after a successful connection, and no reconnect after unmount. The exponential backoff logic in
  `frontend/src/api/eventStream.ts` is untested.

---

## 5. Improvements (larger, optional)

1. **Session list performance** — FIXED: summaries are now cached per session file keyed by
   size+mtime (files are append-only, so size alone determines content). Unchanged sessions are
   no longer re-read on every dashboard refresh.
2. **Event broadcaster drops** — FIXED: a `{"type": "notice", "dropped_total": N}` message is
   queued ahead of the next message after drops (cumulative per client), the dashboard parses
   it and shows a warning in the header.
3. **Recording size** — assessed, no action: the embedded chunks are what makes sessions
   self-contained and replayable; at ~1 MB per typical run this is not a real problem. Revisit
   only if long-running sessions appear.
4. **`scripts/` consolidation** — assessed, no action: the overlap is superficial.
   `check_dream_sdk.py` is a zero-dependency setup-time sanity check (SDK importable? key
   present?) documented as such in the PRD setup flow; the preflight validates what a live run
   would send and needs the full simulator. Merging them would make the quick check heavy or
   the deep check shallow.
5. **npm lockfile trap** — assessed, no action needed: CI's frontend job already runs on
   Node 22 / npm 10, so incompatible lockfiles fail CI automatically (which is exactly how the
   incident was caught). The residual risk is local-only and documented in AGENTS.md.

---

## 6. What is in good shape

Confirmed during the audit:

- The core inspection pipeline is genuinely fail-closed: parse failures, missing current
  state, and missing forward kinematics all err toward blocking.
- Budget enforcement for paid calls is solid: counted before sending; failed and refused
  calls count.
- The event bus isolates subscriber failures.
- Session-id path validation in the backend is correct (no path traversal).
- The halt logic now matches its documentation (fault injection resets per-chunk after the
  dashboard-halt fix).
- The test pinning of real Dream-1 decisions against fixture data is a genuinely good
  regression net.
- `json_safe` correctly handles numpy values and non-finite floats; the recorder rejects
  unsafe filenames.

## 7. Suggested priorities

**Quick wins** (small, independent):

- 1.1 dependency cleanup
- 1.2 script fix-or-delete
- 1.4 docstring
- Section 3 documentation touch-ups

**Safety-relevant, worth real thought**:

- 2.2 silent config drop (fail-open on typo)
- 2.3 MODIFY semantics
- 2.1 velocity-rate coupling
