# Unified creation — delivery design

2026-11-26. Approved under the owner's explicit instruction to design then implement autonomously. Covers R-UNIFIED-01–08 and R-FREE-07. Replaces D-FREE-05's three-way entry and initial-only attachment restriction for new free posters.

## D-UNIFIED-01 — Durable context and image requests

Extend free JSON documents with optional photos, reference mode, and a typed identity snapshot (name, contact, lines, logo). Defaults read old documents. Retain accepted instruction history in each version (original brief plus twelve most recent requests); correction prompts reiterate chronological precedence so quality anchors cannot silently restore old prices. Legacy documents recover the selected base’s last successful request. Beyond this bound, the current image carries older changes. No SQL schema change: these are additional fields in the existing version JSON contract. The immutable product input remains the initial intake; later free jobs carry their validated photos in their own context. The worker continues shop/role checking each asset; only free jobs bypass the comparison with the original immutable intake's photo list.

Start accepts existing fields plus `use_shop`, `logo` and `reference_mode` (`layout`/`style`). Turn accepts optional replacement `photos`, `reference`, `logo`, `reference_mode`, `use_shop`, and `base_render_id`; omitted fields retain the chosen base's context, explicit null clears optional images. `use_shop=true` snapshots current server-owned profile; false clears identity. A supplied logo overrides the snapshot logo. Client cannot inject profile facts. Reference and logo retain distinct asset roles.

An explicit base render must belong to this same creation/shop. Read its immutable document; enqueue at the creation's current revision with that chosen context. Never roll back current revision or reuse a confirmed render as a newly confirmed result. Job stores `free_document`; only successful finish publishes its context and new source/render, so failures leave current state intact. Idempotency hashing preserves the legacy start defaults and distinguishes omitted correction fields from explicit null removals. Existing If-Match, terms, admission, budget, credit and one-active-job rules remain.

Image order: chosen base, source photos, first-version quality anchor if applicable, explicitly supplied reference (only first generation or reference changed), logo. Prompt numbers follow that order. Role-specific prompt rules prohibit borrowed reference facts/logo and invented shop marks, give exact kit facts, prefer explicit directions, keep broad quality guidance neutral to industry and preserve unrequested content on edits. New reference on edit intentionally replaces the previous visual direction; without it, don't resend an old reference and fight the correction.

A retry accepts only words plus `retry_job_id`, scoped to a failed/interrupted/cancelled scene job of this shop and creation at the same origin revision with unchanged words; it restores that job’s immutable input context. It cannot combine a retry snapshot with new context overrides. Transcript returns job ID and attachment/base context for accurate history; old jobs fall back to existing fields. Review keeps raw history but distinguishes latest instruction; no unreliable automatic extraction or OCR guarantee is introduced.

Failure modes: invalid/foreign asset/base rejected before spending; failed upload remains retryable; stale revision refreshes; dispatch timeout follows existing ambiguous-credit rules; file-read failure propagates or uses existing published-base fallback; failed generation leaves previous successful context; no publishing or deployment in tests.

## D-UNIFIED-02 — One browser workspace

Reuse `FreeCreation.vue` and existing chat CSS, paid dialog, upload API and review. New entry has only Libre / Pas à pas, retained within the mounted component so changing input mode preserves the draft and tray. `#creer`, `#message` redirect to free creation; `#etapes` opens its guided input; old `#message-ID` resolves to the legacy document editor. Remove Message switching UI; keep internal legacy compatibility rather than delete stored-document APIs.

Composer: editable example actions, visible attachment roles (Photo / Modèle / Logo), style-vs-layout choice for references, optional saved reference selection and shop identity summary. Later attachment controls explain replacement/removal; paid confirmation remains mandatory. Saved models supply their existing reference assets (same owner authorization as upload). The kit's logo does not use a photo slot.

Pas à pas is a compact input form in this same component: what to announce, exact text/prices (optional for announcements), visual direction. It assembles a visible editable request and then uses the same generation action. No canvas/layer/identity-position settings. Existing legacy editor remains solely for already saved product documents. Screenshot follow-up (2026-11-26): remove the movement toggle, scene zoom/pan sliders and manual layer position/dimension fields. Use the existing read-only canvas mode to disable drag, transform and keyboard movement. Hide scene-only selectors when no layers exist; keep model-based scene adjustment and compatibility controls for existing text layers. Do not rewrite saved crops or geometry, change APIs, or introduce a migration; generation failures retain their existing recovery and credit handling.

Versions: preview older version with explicit “Repartir de cette version”; correction targets that base and says so. No automatic restoration/charge on selection. Review shows current instruction plus expandable chronological history, originals and identity snapshot; original confirmation and downloads remain unchanged.

## D-UNIFIED-03 — Motion and resilience

Keep existing 160ms press feedback. Switch geometry moves via transform, not inset/size. Reduced motion leaves a static waiting indicator and status text. Preserve reading position; new-result affordance when scrolled up. Short opacity/transform reveal for result, no fake progress or animation dependency. Browser checks at 360/390 and desktop, light/dark, keyboard, reduced motion, upload/generation errors, no credit, reload, stale revision and legacy links.

## D-UNIFIED-04 — Validation

Paid matrix: brief/no image; detailed/no image; brief/photo; brief/photo/reference; reference only; three products/prices; supplied kit logo; no-logo kit and foreign-logo reference; style override; price-only correction; subsequent correction; new attachment; earlier-version branch; service/food/event use case. Use synthetic facts and isolated databases, existing cost ledger/caps. Visually assess every paid output and improve prompts then repeat failing cases. Acceptance requires no wrong supplied prices/contact, no invented claims or shop mark, recognizable products, requested composition and readable hierarchy. Do not fabricate missing facts in underspecified requests. Report residual model limits honestly.

## D-UNIFIED-05 — Twelve photos and the walk's fixes (2026-11-30, R-UNIFIED-09 and 10)

**Photos.** `free_creation.MAX_PHOTOS = 12` bounds `Turn.photos` and `Start.photos`; the page reads the same number as its own constant. The installed `openai` 3.46.0 documents « up to 16 images » for `images.edit`; the largest request is a correction with a new model and a logo: base + 12 photos + quality reference + model + logo = 16. No schema change: `product_inputs.photo_assets` and the document already hold a list. Saved product documents (`models.py`, `admission.py`, the planner) keep three. The reserved estimate stays one scene's (`estimate_scene_usd`); the recorded cost is the provider's usage, which grows with each input image. Failure modes: a thirteenth photo is a 422 before any spend; a foreign or missing asset is refused by `context` as before; a provider refusal of a large request follows the existing failed-image path (credit given back, « Réessayer »). **Not proven without a paid call:** a real generation with more than three photos (time, cost, how many products one poster holds).

**Page.** An image attached without a role is a photo; past twelve the limit's sentence is shown and nothing is attached. The style model comes only from « Ajouter un modèle », « Mes modèles », or the thumbnail's role button. The use of the model (`layout`/`style`) re-sends a kept model only when no model is waiting in the tray: the tray's own model is already sent, and its cross then removes it for good. « Mes modèles » shows « Sans modèle » for a model that is not one of the saved ones.

**Title.** `Start.title` (optional, 100 characters) is the page's reading of the request: the first paragraph that is not the form's « Textes et informations à respecter : » or « Direction visuelle : », without « Contenu à annoncer : ». Without it the server takes the first non-empty line. The request sent to the image model is unchanged.

**Pas à pas.** After « Préparer ma demande » the screen says « Relisez votre demande », hides the Libre examples (they would replace the request) and offers « Modifier les étapes », which shows the three fields again with their values. « Nouvelle affiche » still opens Libre (R-UNIFIED-01).

**Checks.** Backend tests for the limit and the title; `unified_creation_browser.py` gains the removed-model step, twelve photos and the way back to the fields; `publish_browser.py`'s posters are made as free creations.

## D-UNIFIED-06 — The format of a free poster (2026-11-30, R-UNIFIED-11)

**Data.** `Start.primary_format` (`feed`, `square`, `story`; `feed` when absent) is kept in `FreeDocument.primary_format`, which old documents already hold as `feed`: no migration. `Turn` has no such field: a correction, a branch and a retry read the format of the document they start from. The image is asked at `POSTER_SIZES[format]` (1088 × 1360, 1088 × 1088, 1152 × 2048, the sizes the saved posters already use) and published at `FORMATS[format]`; the render row and its confirmation carry the format, as for a saved poster. `transcript` reads the current confirmation in the document's format.

**Refusals, before any spend.** A format that is not in `formats_enabled` is `format_unavailable` at the start and at every later request (the service may turn a format off). An unknown value is a 422.

**Page.** `FreeCreation.vue` receives the formats that are on. With more than one, the composer's tool row shows « Format » (a select: name and ratio) until the first image; after it, the side panel and the review name the poster's format and its pixels. The poster's frames take the format's ratio (`--poster-ratio`), images are shown whole. « Publier sur ma Page » and « Confirmer et préparer la publication » are offered for the formats of `publish.ts` `PAGE_FORMATS` (`feed`, `square`); a Story poster has the download and one sentence.

**Facebook.** A candidate is a confirmation in `feed` or `square` (`facebook_posts.PAGE_FORMATS`); see the amendment of designs/facebook-post-page.md.

**Failure modes.** Format off after the first image: the correction is refused with the service's sentence, the poster and its file stay. Provider refusal of a size: the existing failed-image path. **Not proven without a paid call:** a real Carré and a real Story image from the deployed model through this path.

**Checks.** Backend tests: each format's size, pixels, render and confirmation; a correction keeps the format; a format off is refused with the balance unchanged; a square confirmation is a candidate, a story one is not. Browser: a Carré and a Story poster made on the stub, their frames, the Story poster without « Publier », the Carré poster on the publish page.

## D-UNIFIED-07 — The composer's tools (2026-11-30, R-UNIFIED-12)

Before: a folded « Photos, modèle et identité » inside the composer, 320 px high at most with its own scroll, beside a second tray; open, it pushed the conversation into a sliver with a third scroll (the walk's captures of 2026-11-30). Current practice read first (attachments as a strip above the text, tools as chips in the composer's row, the ratio scoped to the creation): sources in the session's report.

- **One strip** (`.tray`, « Images jointes ») above the text: kept photos, images still to send (their role button, as before), then the model and the logo that will be sent when they are not in the tray. Each has its cross: « Retirer cette photo », « Retirer cette image », « Retirer le modèle », « Ne pas utiliser ce logo ». A desktop wraps it; a phone keeps one row that scrolls sideways.
- **The tool row**: « Photos » (the picker, photos), « Modèle », « Boutique », the format select before the first image, the cost on a desktop. A tool that is in use is tinted. « Modèle » and « Boutique » each open a panel that floats above the composer (`.tool-panel`, absolute in `.free-composer`), over the conversation: nothing is pushed. One panel at a time; Escape, a touch elsewhere or a choice of file puts it away. The panel is the only thing that may scroll, on a short screen.
- **Send**: a child of the form, placed by the composer's own grid: beside the tools on a desktop, beside the text on a phone, where the tools take the row under it.
- The legacy `ChatView.vue` composer is untouched: the rules are under `.free-composer`.
- Design skill: `design-taste-frontend`, its app-screen rules (quiet borders, one control height per context, shadow only on what floats, no gradient). Its source lint passes on `FreeCreation.vue`; its inspector cannot open a signed-in screen, so the look was judged on the smoke's captures at 1366, 390 and 360 px, light and dark.
