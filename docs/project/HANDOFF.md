# HANDOFF

**Session date:** 2026-11-30
**Working on:** walk fixes, twelve photos, the format of a free poster, Carré on the Page, the new composer — verified locally, committed and pushed on the owner's word; not released

## State of the world

`main` is at **`97cc69bc6349555e6af79308b864a22034aef468`**, matching the live remote branch verified with `git ls-remote origin refs/heads/main` on 2026-11-30. The requested work is committed and pushed:

- `b026b24`: Libre primary creation, compact Pas à pas prompt preparation, removal of Message entry points, richer reference/identity/version context.
- `c5194ea`: unified creation delivery handoff.
- `b2fa482`: removal of manual movement/framing controls from saved posters.
- `97cc69b`: follow-up delivery handoff.

No deployment was performed in these sessions; current production revision was not inspected. New posters use the image model for text and identity. **No supplied shop logo means no invented shop logo.** Existing saved product documents remain accessible through their legacy editor.

## Done this session

- Read handoff/TODO, inspected Git status/history and verified live remote HEAD matches local HEAD.
- Reconciled task statuses and rewrote this handoff. T-UNIFIED-01–04 and their push tasks remain complete. Existing T-FB-006 and T-HOST-009 retain their pending-proof notes; their external state was not revalidated.
- No new technical decision: DECISIONS.md already records the agreed behavior and compatibility choices, so it is unchanged.
- Documentation-only refresh: no application edit, test run, paid generation, commit, push or deployment in this handoff session.

## End-user walk of production · 2026-11-30 (later session)

- The owner released `main` himself and granted 40 credits to shop « Ozed » during the walk. Production serves the bundle names of the local build (`app-CeMFMsth.js`).
- T-WALK-20261130 in TODO holds the whole record: 10 real Flare images, all correct at the first try, 10 credits; Libre and Pas à pas with and without photo and model, corrections, photo replacement, confirmation, download, library, credits, legacy editor.
- Not proven: a real Facebook publication (no Page connected to that shop), a refused image, a real phone.
- Four requests of the owner followed the walk, all done locally (TODO, « End-user walk of the released build »): (1) « fix » and the photo limit: T-WALK-F1 to F7, twelve photos (R-UNIFIED-09, 10; D-UNIFIED-05); (2) the format of a free poster: Publication, Carré, Story, chosen before the first image (R-UNIFIED-11, D-UNIFIED-06, T-FORMAT-01, 02); (3) « Allow Carré on the Page too »: the amendments of 2026-11-30 in requirements/ and designs/facebook-post-page.md (T-FORMAT-03), which overturn « publication format only » for Carré; (4) the free composer redone with the design-taste-frontend skill (R-UNIFIED-12, D-UNIFIED-07, T-COMPOSER).
- Source touched: `backend/src/affiche/posters/{free_creation,facebook_posts}.py`; `frontend/src/{FreeCreation.vue,App.vue,ShopPublish.vue,publish.ts,style.css}`. Tests: `backend/tests/{test_free_creation,test_facebook_posts}.py`; `frontend/tests/{unified_creation,free_creation,publish,share}_browser.py`.
- Verified locally on the final code: the whole backend suite `2146 passed, 3 deselected` in one run; build; Vitest 420; the unified, free-creation and publish smokes on the stub and the Facebook stand-in.
- Open: `share_browser.py` stops on a control of the retired Message view (T-SHARE-SMOKE-RETIRED); T-WALK-F8's three minor points; no real image was made from more than three photos, nor in Carré or Story, through the new code; how Facebook shows a post mixing Publication and Carré is unknown until a real one.
- Landmines: the composer's selectors changed (no `.free-options`; « Modèle » and « Boutique » are buttons with panels; `outputs/unified-creation/paid_browser.py`, git-ignored, still names the old ones). The free composer's rules are under `.free-composer`; `ChatView.vue` keeps the shared `.composer` and `.tools`. An image attached without a role is always a photo. Do not set TMPDIR into the workspace for a browser smoke (the download step is cancelled); the backend suite needs it there (`/tmp` is in memory). The smokes that use formats pass `formats_enabled="feed,square,story"`.
- At release (the owner's): `FORMATS_ENABLED=feed,square,story` on production, or the format choice does not show. Six test posters are left in shop « Ozed »; their titles keep the old rule.
- **Committed and pushed** on 2026-11-30, on the owner's « commit and push »: the source, the tests and `docs/project/`. `.impeccable/` stays untracked, untouched. `frontend/dist` is this work's build, not production's.
- **Released by the owner and walked on production on 2026-11-30** (T-WALK-2-20261130 in TODO): five real images, all right; formats, twelve photos, the removed model, the composer and the Carré candidate hold. Its three minor leftovers, T-WALK-2-F1 to F3, are fixed, committed and pushed on the owner's « fix them, then commit and push »; they are not released yet.
- **Next action:** the owner releases the three small fixes when he wishes; then his choice between T-SHARE-SMOKE-RETIRED and T-WALK-F8; a first real post with a Carré poster needs a Page connected to the shop. The handoff text below is the earlier session's; `git log` is the truth for the head.

## In progress — exact resume point

- **Current implementation task:** none. There is no next code edit for the requested UI removal.
- **Stopped at:** source changes and earlier handoff are pushed; this refreshed `HANDOFF.md` and its `TODO.md` entry are local documentation changes.
- **Next action:** on release instruction, read `deploy/README.md` and follow the owner's deployment procedure; then inspect Libre, Pas à pas and a saved legacy poster on the released build. Do not infer release authorization from the completed commit/push requests.
- **Code context:** `frontend/src/FreeCreation.vue` owns both new creation modes. `frontend/src/App.vue` routes old Message links to saved product documents, removes movement/zoom/pan/numeric geometry inputs and redundant scene-only selectors, and opts into `PosterCanvas` read-only mode. Model-based “Ajuster la scène” remains available. Stored crops/layers are unchanged.
- **Model context:** `backend/src/affiche/posters/free_creation.py` retains source attachments, identity, branch context and accepted instruction history. Original brief plus twelve latest instructions are retained; final prompt constraints stop quality anchors from overriding newer facts. Exact retries restore the failed job's server-owned payload. For regressions, inspect the selected base/history before editing prompts.

## Verification already completed

These are recorded results from 2026-11-26, not fresh runs today:

- Latest UI removal: production build; **420 frontend tests**; unified browser at **1366/390 px**, including a **360 px** narrow check, removed controls, read-only preview, unchanged saved document, model-adjustment confirmation/cancellation and refused-image recovery. Four modified browser scripts parsed; diff whitespace passed. Desktop light and phone dark captures inspected at `outputs/unified-creation/legacy-adjustment-{1366,390}.png`.
- Broader unified delivery: backend **2,142 passed**, 3 opt-in deselected, then **9 focused tests**; frontend build/420 tests; free/unified browser scenarios for confirmation/download, simulated publication, no-credit/refusal, attachment replacement, identity/logo removal, version branching, stale tabs and exact retry.
- **22 paid outputs inspected**; four failed iterations retained with successful final repeats. Successful usage USD 1.001507 plus USD 1.20 estimated for three interrupted calls gives ledger USD 2.201507. Earlier research USD 0.374239 is separate. See [acceptance report](reviews/unified-creation-acceptance-2026-11-26.md).

## Landmines / gotchas discovered

- Preserve legacy geometry in storage/rendering. `PosterCanvas.vue` retains capabilities for other callers; only the saved-poster editor uses read-only preview. Existing text-layer typography controls remain for compatibility.
- Older wizard/chat smoke scripts encode retired creation routes. Their affected expectations were updated, but their full suites were not rerun for the controls removal. Use the current free/unified scripts; build first because they run Vite preview.
- Model results require human review of prices, text, contact, product details and logo fidelity. No automatic OCR assurance or model fine-tuning. Quality anchors previously restored old prices; inspect branch/history before changing correction behavior.
- Paid evidence is git-ignored under `outputs/unified-creation/`; do not regenerate merely to inspect it. `/tmp` is memory-backed; large backend regressions previously used a workspace TMPDIR and smaller groups.
- No physical-device performance check, live Facebook post or production verification for this delivery. Pending hosting/Facebook proofs remain in their existing TODO entries and referenced documents.

## Uncommitted / dirty state

Changed by this handoff:

- `docs/project/HANDOFF.md`
- `docs/project/TODO.md`

Pre-existing untracked files, untouched:

- `.impeccable/config.json`
- `.impeccable/design.json`

No application changes remain uncommitted. Ignored evidence stays local. No service was started during this handoff.

## Next session should

1. Read this handoff and the [acceptance report](reviews/unified-creation-acceptance-2026-11-26.md). No unfinished implementation for the current request.
2. Commit the refreshed handoff if requested; exclude unrelated `.impeccable/` and ignored evidence.
3. Release only on instruction using `deploy/README.md`; verify new creation modes and a saved poster afterward.

## Decisions made this session

None. Existing decisions remain: no invented shop logo; model-rendered new posters; immutable saved legacy geometry; no deployment implied by commit/push. Full historical project handoff is preserved in `b026b24:docs/project/HANDOFF.md`.
