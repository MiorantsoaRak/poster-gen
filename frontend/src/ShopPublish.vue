<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { api, ApiError, bound, mutation, shopKey, shopStorage, state, type Terms } from './api'
import { manualReturnLine, startFacebook } from './facebook'
import { captionFault, readCaption } from './share'
import { retryDelay } from './generation'
import {
  aloneLine, alreadyLine, answered, atLimit, codePoints, crossed, describe, dropIndex, emptyDraft, faultLine, helpOnly, inFlight, isCandidate,
  keptForSending, limitLine, LOST, move, moveTo, placeLine, postLine, posterCount, putFirst, reorder, SLACK, publishAction, readStored, refusalOf, remove,
  requestOf, seenOf, takenOut, toggle, whyNot, without, type Candidate, type Candidates, type Draft, type ExcludedPoster, type Item, type LeftOut,
  type Page, type Post, type PostBody,
  onPage,
} from './publish'

// « Publier sur Facebook » (D-FB-POST-005): `#publier`, the draft of a post of one or several posters, or with `poster`
// (`#publier-<id>`) the page for that poster alone, whose description is its caption. What it keeps on the device is the
// draft (`post-draft`), whose stamp is the request's key, and for one poster its caption: nothing else.
// `first`: the poster comes from « Publier plusieurs affiches » and goes first in the post (D-KIT-008).
interface ReturnedPoster { id: string; download_url: string; first?: boolean }
const props = defineProps<{ poster: string | null; terms: Terms | null; handed?: { poster: string; text: string } | null; addPoster?: ReturnedPoster | null
  // `@several`, declared as a prop rather than an emit so that the page knows whether anyone listens: without a listener,
  // « Publier plusieurs affiches » opens the page of several as before.
  onSeveral?: (poster: ReturnedPoster) => void }>()
const emit = defineEmits<{ terms: []; poster: [id: string]; repair: [id: string, mayLeave: () => boolean]; handed: []; consumed: []; guide: [event: MouseEvent] }>()
const TIMEOUT = 20_000, DRAFT = 'post-draft', POSTS = '/api/facebook/posts'
const UNKEPT = 'Cet appareil n’a pas pu garder votre publication : rien n’a été envoyé. Libérez de la place ou quittez la navigation privée, puis réessayez.'
const UNREAD = 'Votre publication gardée sur cet appareil n’a pas pu être lue.'
const DRAFT_UNKEPT = 'Votre publication reste dans cet onglet, sans être gardée sur cet appareil.'
const CAPTION_UNKEPT = 'La légende reste dans cet onglet, sans être gardée sur cet appareil.'
const RULE = '2 000 caractères au plus. Les retours à la ligne et les émojis sont gardés. Les caractères de contrôle sont refusés, sauf les retours à la ligne et les tabulations.'
const RUNNING = 'Une publication est en cours : attendez son résultat.'
const message = (reason: unknown) => reason instanceof Error ? reason.message : 'La demande a échoué.'
const format = (stamp: string, options: Intl.DateTimeFormatOptions) => { const date = new Date(stamp); return Number.isNaN(date.getTime()) ? '' : new Intl.DateTimeFormat('fr-FR', options).format(date) }
const moment = (stamp: string) => format(stamp, { dateStyle: 'medium', timeStyle: 'short' })
const day = (stamp: string) => format(stamp, { dateStyle: 'long' })
const titleOf = (item: Candidate) => item.title || item.name

// ── one tab at a time holds the page, as « Par message » holds the chat (ChatView.vue) ────────────────────────────
// null until the lock is answered; false: the page is open in another tab of this device, and this one reads, writes,
// polls and sends nothing. Each hold has its own token: what began under an earlier one stays stopped. Without Web Locks
// there is no page, as there is no chat: two tabs would race on the draft.
const owner = ref<boolean | null>(null), lockless = !navigator.locks
let release: (() => void) | undefined, closed = false, token = 0
const holding = (at = token) => !closed && owner.value === true && at === token
function discardAdd() {
  retryAdd.value = null; addLine.value = ''; adding.value = false
  if (props.addPoster) emit('consumed')
}
function lost() { owner.value = false; discardAdd(); clearTimeout(pollTimer); clearTimeout(checkTimer); sheet.value = null; absent.value = null; settle() }
const hold = (options: LockOptions) => navigator.locks.request('affiche-publish', options, lock => {
  if (closed) return
  if (!lock) { owner.value = false; discardAdd(); return }
  token++; owner.value = true; begin()
  return new Promise<void>(done => { release = done })
}).catch(() => { if (!closed) lost() })  // taken over by another tab
function takeOver() { void hold({ steal: true }) }

// ── the draft: read three ways apart; written at each change; a write refused is said ─────────────────────────
const draft = shallowRef<Draft>(emptyDraft()), draftLine = ref(''), takenLines = ref<string[]>([])
// '': read (or nothing kept); otherwise the draft kept here could not be read: nothing is removed, written over or sent.
const unread = ref<'' | 'unreadable' | 'damaged'>(''), unreadLine = ref('')
const draftCount = ref(0)  // the page for one poster only says that a draft is kept
function readKept() {
  const found = readStored(() => shopStorage.getItem(shopKey(DRAFT)))
  if (props.poster) { draftCount.value = found.state === 'read' ? found.draft.items.length : 0; unread.value = ''; return }
  unread.value = found.state === 'unreadable' || found.state === 'damaged' ? found.state : ''
  draft.value = found.state === 'read' ? found.draft : emptyDraft()
}
function keep(next: Draft) {
  if (!holding() || unread.value) return
  draft.value = next
  try {
    if (next.items.length || next.description || next.post) shopStorage.setItem(shopKey(DRAFT), JSON.stringify(next))
    else shopStorage.removeItem(shopKey(DRAFT))
    draftLine.value = ''
  } catch { draftLine.value = DRAFT_UNKEPT }
}
// « Réessayer »: the draft read again. « Vider », for a damaged one only: the owner's own choice to drop it.
function readAgain() { readKept(); if (!unread.value) void readCandidates() }
function dropDamaged() {
  if (!holding() || unread.value !== 'damaged') return
  try { shopStorage.removeItem(shopKey(DRAFT)); unreadLine.value = '' } catch { unreadLine.value = DRAFT_UNKEPT; return }
  readAgain()
}
// The page for one poster keeps no draft: its stamp and its post live in the tab.
const alone = shallowRef<Candidate | LeftOut | null>(null)
const single = ref({ stamp: crypto.randomUUID(), post: null as string | null })

// ── the candidates: the Page, the shop's limit, the grid, the draft's posters resolved by id ─────────────────────
const page = shallowRef<Page | undefined>(), limit = ref<number | null>(null), leftOut = shallowRef<Candidates['left_out'] | null>(null)
const known = shallowRef<Record<string, Candidate>>({}), grid = shallowRef<Candidate[]>([]), gridNext = ref<string | null>(null)
const readError = ref(''), reading = ref(false), gridLoading = ref(false)
// `stale`: a post settled, or the server refused what the page saw, since the marks (each poster's `last`) were read:
// « Publier… » stays off until they are read again.
const stale = ref(false)
const candidates = (query: string) => api<Candidates>(`/api/facebook/posts/candidates?${query}`, { quiet: true, timeout: TIMEOUT })
function learn(answer: Candidates) {
  page.value = answer.page; limit.value = answer.post_image_limit; leftOut.value = answer.left_out
  const found = answer.items.filter(isCandidate)
  if (found.length) known.value = { ...known.value, ...Object.fromEntries(found.map(item => [item.id, item])) }
  return answer
}
let readTurn = 0, excludedTurn = 0
async function readCandidates(addId?: string) {
  const at = token, turn = ++readTurn, counts = () => holding(at) && turn === readTurn
  excludedTurn++; excludedLoading.value = false
  reading.value = true; readError.value = ''
  try {
    if (props.poster) {
      const answer = await candidates(`ids=${props.poster}`)
      if (counts()) { alone.value = learn(answer).items[0] ?? { id: props.poster, reason: 'gone' }; stale.value = false }
      return
    }
    const ids = [...new Set([...draft.value.items, ...(addId ? [addId] : [])])], chunks: string[][] = []
    for (let start = 0; start < ids.length; start += 200) chunks.push(ids.slice(start, start + 200))  // 200 ids a request at most
    const [first, ...resolved] = await Promise.all([candidates('limit=20'), ...chunks.map(chunk => candidates(`ids=${chunk.join(',')}`))])
    if (!counts()) return
    learn(first); grid.value = first.items.filter(isCandidate); gridNext.value = first.next_cursor; stale.value = false
    const items = resolved.flatMap(answer => learn(answer).items)
    const gone = items.filter((item): item is LeftOut => !isCandidate(item))
      .filter(item => draft.value.items.includes(item.id))
    if (gone.length && !draft.value.post && !checking.value && !sending.value) {
      takenLines.value = gone.map(item => takenOut(draft.value.items.indexOf(item.id), item.reason))
      keep(without(draft.value, new Set(gone.map(item => item.id))))
    }
    return items
  } catch (reason) { if (counts()) readError.value = message(reason) }
  finally {
    if (counts()) {
      reading.value = false
      if (!props.poster && !readError.value) {
        if (!connected.value || !excludedCount.value) excludedOpen.value = false
        if (excludedOpen.value) void readExcluded(true)
      }
    }
  }
}
// « Voir plus »: one page at a time; an answer a full read has overtaken is dropped; a poster is never shown twice.
async function moreGrid() {
  if (gridLoading.value || reading.value || !gridNext.value) return
  const at = token, turn = readTurn, counts = () => holding(at) && turn === readTurn
  gridLoading.value = true; readError.value = ''
  try {
    const answer = await candidates(`limit=20&before=${encodeURIComponent(gridNext.value)}`)
    if (!counts()) return
    learn(answer)
    grid.value = [...grid.value, ...answer.items.filter(isCandidate).filter(item => !grid.value.some(shown => shown.id === item.id))]
    gridNext.value = answer.next_cursor
  } catch (reason) { if (counts()) readError.value = message(reason) }
  finally { gridLoading.value = false }
}
function marksMoved() { stale.value = true; void readCandidates() }
const connected = computed(() => page.value?.state === 'connected')
const chosen = computed(() => props.poster ? (alone.value && isCandidate(alone.value) ? [alone.value] : [])
  : draft.value.items.map(id => known.value[id]).filter((item): item is Candidate => !!item))
const full = computed(() => atLimit(draft.value, limit.value))
// Every chosen poster is on the Page already: the button says that a tap posts it a second time (the second walk: after
// a post of one poster the same poster stayed ready under the same « Publier… »; the sheet alone named the first post).
const again = computed(() => chosen.value.length > 0 && chosen.value.every(item => item.published_at))
const excludedCount = computed(() => leftOut.value ? Object.values(leftOut.value).reduce((a, b) => a + b, 0) : 0)
const excluded = shallowRef<ExcludedPoster[]>([]), excludedNext = ref<string | null>(null)
const excludedOpen = ref(false), excludedLoading = ref(false), excludedError = ref(''), repairError = ref('')
const exclusionReason: Record<ExcludedPoster['reason'], string> = {
  unconfirmed: 'Fichier final à confirmer.', changed: 'Affiche modifiée depuis sa confirmation.',
  other_format: 'Fichier confirmé dans un autre format.',
}

function toggleExcluded(event: Event) {
  excludedOpen.value = (event.currentTarget as HTMLDetailsElement).open
  if (excludedOpen.value) void readExcluded(true)
}

async function readExcluded(reset = false) {
  if (!holding() || !excludedOpen.value || reading.value || !excludedCount.value) return
  if (!reset && excludedLoading.value) return
  const at = token, turn = ++excludedTurn, current = () => holding(at) && turn === excludedTurn
  const cursor = reset ? null : excludedNext.value
  if (reset) { excluded.value = []; excludedNext.value = null }
  excludedLoading.value = true; excludedError.value = ''
  try {
    const answer = await api<{ items: ExcludedPoster[]; next_cursor: string | null }>(
      `${POSTS}/excluded?limit=20${cursor ? '&before=' + encodeURIComponent(cursor) : ''}`, { quiet: true, timeout: TIMEOUT })
    if (!current()) return
    excluded.value = [...excluded.value, ...answer.items.filter(item => !excluded.value.some(row => row.id === item.id))]
    excludedNext.value = answer.next_cursor
  } catch (reason) { if (current()) excludedError.value = message(reason) }
  finally { if (current()) excludedLoading.value = false }
}

function keptBatch(value = draft.value) {
  return keptForSending({ get: () => shopStorage.getItem(shopKey(DRAFT)), set: value => shopStorage.setItem(shopKey(DRAFT), value) }, value) === 'kept'
}
function saveBeforeLeaving() {
  if (!holding() || checking.value || sending.value) { repairError.value = RUNNING; return false }
  if (!props.poster && unread.value) { repairError.value = UNREAD; return false }
  repairError.value = props.poster ? verifyCaption(props.poster) : keptBatch() ? '' : DRAFT_UNKEPT + ' Réessayez avant de quitter la publication.'
  return !repairError.value
}

function repairPoster(id: string) {
  const at = token
  function mayLeave() {
    if (!holding(at) || unread.value || reading.value || stale.value || readError.value) return false
    return saveBeforeLeaving()
  }
  if (mayLeave()) emit('repair', id, mayLeave)
}

// ── the description: the draft's, or the one poster's caption (« Partager »'s own key, its rules) ───────────────
const caption = ref(''), captionLine = ref('')
let captionRead = false
let carried: { poster: string; text: string } | null = null  // the caption this page holds for its poster (begin)
const description = computed(() => props.poster ? caption.value : draft.value.description)
function verifyCaption(id: string) {
  try {
    const key = shopKey('caption.' + id)
    if (!captionRead) { caption.value = readCaption(shopStorage.getItem(key)); captionRead = true }
    const fault = faultLine(caption.value)
    if (fault) return fault + ' Corrigez ou copiez votre légende avant de continuer.'
    const expected = captionFault(caption.value) === 'blank' ? null : caption.value
    if (expected === null) shopStorage.removeItem(key)
    else shopStorage.setItem(key, expected)
    if (shopStorage.getItem(key) === expected) { captionLine.value = ''; return '' }
  } catch { /* keep the current text in the composer for correction or copying */ }
  return CAPTION_UNKEPT + ' Copiez votre légende ou réessayez.'
}
function typeDescription(text: string) {
  if (!props.poster) { keep(describe(draft.value, text)); return }
  if (!holding()) return
  caption.value = text; captionRead = true
  if (props.poster) carried = { poster: props.poster, text }
  single.value = { stamp: crypto.randomUUID(), post: null }  // another description is another request
  const fault = captionFault(text)
  if (fault === 'bad_character' || fault === 'too_long') return  // not kept, as in « Partager »: the fault's line says why
  try {
    const key = shopKey('caption.' + props.poster)
    if (fault === 'blank') shopStorage.removeItem(key); else shopStorage.setItem(key, text)
    captionLine.value = ''
  } catch { captionLine.value = CAPTION_UNKEPT }
}
// « Reprendre la légende de… »: the chosen posters that have a caption on this device; a description not empty is asked first.
const captions = computed(() => props.poster ? [] : chosen.value.flatMap(item => {
  try { const text = readCaption(shopStorage.getItem(shopKey('caption.' + item.id))); return text ? [{ title: titleOf(item), text }] : [] } catch { return [] }
}))
const replacing = shallowRef<{ title: string; text: string } | null>(null)
function takeCaption(entry: { title: string; text: string }) {
  if (draft.value.description.trim()) replacing.value = entry
  else keep(describe(draft.value, entry.text))
}

// ── the posts, and every answer about the draft's post through one handler, whichever read brought it ──────────
const posts = shallowRef<Post[]>([]), postsNext = ref<string | null>(null), postsError = ref(''), postsRead = ref(false), postsLine = ref('')
const lines = computed(() => posts.value.map(post => ({ post, ...postLine(post) })))
const running = computed(() => posts.value.some(inFlight))
// The outcome of the latest send (D-KIT-008), its line read from `posts` as it moves: first under the title, until a
// poster is added or the page is left.
const sent = ref<string | null>(null)
const outcome = computed(() => lines.value.find(entry => entry.post.id === sent.value) ?? null)
watch(() => draft.value.items.length, (now, was) => { if (now > was) sent.value = null })
/** The draft's post and the stamp it was made from (an edit forgets the post: `post` is always its own stamp's). */
const followedPost = () => props.poster ? single.value : { post: draft.value.post, stamp: draft.value.stamp }
function handle(post: Post, sent: string) {
  if (props.poster) {
    if (single.value.stamp !== sent) return
    // In flight or unknown: followed. Settled: the next « Publier » is a new request.
    single.value = inFlight(post) || post.status === 'unknown' ? { stamp: sent, post: post.id } : { stamp: crypto.randomUUID(), post: null }
    return
  }
  const next = answered(draft.value, post, sent)
  if (next.write) keep(next.draft ?? emptyDraft())
}
// A post answered on its own (the request, the polling, the stop, the owner's word) is numbered as it arrives: a list
// asked before it never takes its row away or its status back (the list may have left before the post was admitted).
let heard = 0
const heardAt = new Map<string, number>()
/** Answers about posts, from any read: each takes its place in the list; the draft's goes through the handler; a post
 *  whose status moved has the marks read again. `listed`: the turn at which the list's request left. */
function observe(answers: Post[], list: 'merge' | 'replace' | 'append' = 'merge', listed = heard) {
  if (list === 'merge') for (const post of answers) heardAt.set(post.id, ++heard)
  const before = new Map(posts.value.map(post => [post.id, post]))
  const newer = new Map(posts.value.filter(post => list !== 'merge' && (heardAt.get(post.id) ?? 0) > listed).map(post => [post.id, post]))
  const taken = answers.filter(post => !newer.has(post.id)), ids = new Set(answers.map(post => post.id))
  posts.value = list === 'replace' ? [...[...newer.values()].filter(post => !ids.has(post.id)), ...answers.map(post => newer.get(post.id) ?? post)]
    : list === 'append' ? [...posts.value, ...answers.filter(post => !before.has(post.id))]
      : [...answers.filter(post => !before.has(post.id)), ...posts.value.map(post => taken.find(item => item.id === post.id) ?? post)]
  let moved = false
  for (const post of taken) {
    const was = before.get(post.id)
    if (was && was.status !== post.status) moved = true
    const { post: id, stamp } = followedPost()
    if (post.id === id) handle(post, stamp)
  }
  if (moved) marksMoved()
  follow()
}
let pollTimer: ReturnType<typeof setTimeout> | undefined, pollFailures = 0
const pollFailed = ref(false)
async function readPosts(more = false) {
  const at = token, from = more ? postsNext.value : null, listed = heard
  postsError.value = ''
  try {
    const answer = await api<{ items: Post[]; next_cursor: string | null }>(`${POSTS}?limit=20${from ? `&before=${from}` : ''}`, { quiet: true, timeout: TIMEOUT })
    if (!holding(at)) return
    if (!more || from === postsNext.value) postsNext.value = answer.next_cursor
    observe(answer.items, more ? 'append' : 'replace', listed)
  } catch (reason) { if (holding(at)) postsError.value = message(reason) }
  finally { if (holding(at)) { postsRead.value = true; follow() } }
}
// The post in flight is read again every 2 s while the page is held, with the jobs' back-off after a failed read.
function follow() {
  clearTimeout(pollTimer)
  const flying = posts.value.find(inFlight), at = token
  if (holding(at) && flying) pollTimer = setTimeout(() => void poll(flying.id, at), pollFailures ? retryDelay(pollFailures) : 2000)
}
async function poll(id: string, at: number) {
  if (!holding(at)) return
  let answer: Post | null = null
  try { answer = await api<Post>(`${POSTS}/${id}`, { quiet: true, timeout: TIMEOUT }); pollFailures = 0 } catch { pollFailures++ }
  if (!holding(at)) return
  pollFailed.value = pollFailures > 0
  if (answer) observe([answer]); else follow()
}
// A post read by its id: at the opening the draft's own, or one the candidates name and the list does not hold. One
// the server no longer has is forgotten by the draft.
async function readOwnPost(id: string) {
  const at = token
  try { const answer = await api<Post>(`${POSTS}/${id}`, { quiet: true, timeout: TIMEOUT }); if (holding(at)) observe([answer]) }
  catch (reason) {
    if (holding(at) && reason instanceof ApiError && reason.status === 404 && draft.value.post === id) keep({ ...draft.value, post: null })
    /* otherwise the list's read brings it */
  }
}
// The candidates and the posts are read apart and may cross (a reload during the uploads): a chosen poster's `last` in
// flight that the posts show settled has the candidates read again; one they do not hold is read by its id and then
// followed. Once for each post in a hold: a read made after the post was seen settled cannot say it is in flight.
let remarked = new Set<string>(), sought = new Set<string>()
watch(() => [crossed(chosen.value, posts.value), reading.value, postsRead.value] as const, ([found, busy, listed]) => {
  if (!holding() || busy || !listed) return
  const settledSince = found.marks.filter(id => !remarked.has(id))
  if (settledSince.length) { settledSince.forEach(id => remarked.add(id)); marksMoved() }
  for (const id of found.posts.filter(id => !sought.has(id))) { sought.add(id); void readOwnPost(id) }
}, { flush: 'post' })

// ── « Publier… », its confirmation, and the request: the draft's stamp is its key ─────────────────────────────
const accepted = computed(() => props.terms ? !!props.terms.accepted_at : null)
const checking = ref(false), line = ref('')
const action = computed(() => publishAction({ page: page.value ?? null, accepted: accepted.value, checking: checking.value,
  running: running.value, stale: stale.value && !reading.value, chosen: chosen.value, limit: props.poster ? null : limit.value, description: description.value }))
const why = computed(() => whyNot(action.value, limit.value, description.value))
// Only « nothing chosen » gives way to the outcome (D-KIT-008: a published post empties the draft). A failed post keeps
// its posters, and every other reason « Publier… » is off stays said.
const whyShown = computed(() => !!why.value && !(outcome.value && helpOnly(action.value)))
const gridLine = computed(() => props.poster ? '' : limitLine(draft.value.items.length, limit.value))
// Where a refusal is said: beside « Publier… » when it is shown, else under the title.
const beside = computed(() => connected.value && !unread.value && (!props.poster || chosen.value.length > 0))
interface Sheet {
  page: { id: string; name: string }; description: string; stamp: string; line: string; already: string; label: string
  items: (Item & { title: string; thumb: string; file: string; shot: 'loading' | 'loaded' | 'failed'; tries: number })[]
}
// What the sheet shows is frozen as it opens: the items, their `seen`, the description, the stamp, what is already on the Page.
const sheet = ref<Sheet | null>(null), sending = ref(false)
const shown = computed(() => !!sheet.value?.items.every(item => item.shot === 'loaded'))
const sheetWhy = computed(() => running.value ? RUNNING : checking.value ? LOST : shown.value ? '' : 'Le bouton s’active quand toutes les images sont affichées.')
function openSheet() {
  line.value = ''
  settle()  // a drag under way is put back, never committed: the sheet freezes the order as it is stored
  if (!holding() || action.value !== 'ready' || reading.value || unread.value || !page.value) return
  const items = chosen.value.map(item => ({ creation_id: item.id, confirmation_id: item.confirmation_id, seen: seenOf(item), title: titleOf(item),
    thumb: item.thumbnail_url ?? item.download_url, file: item.download_url, shot: 'loading' as const, tries: 0 }))
  const already = alreadyLine(chosen.value, day)
  sheet.value = { page: { id: page.value.id, name: page.value.name }, items, line: '', stamp: followedPost().stamp, description: description.value,
    already: already.line, label: already.label }
}
function closeSheet() { sheet.value = null }
// « Réessayer » goes with the failure it answers: the sheet itself takes the focus first, so that Tab and Escape stay in it.
function retryShots() {
  document.querySelector<HTMLElement>('[aria-labelledby="titre-publier-sur"]')?.focus()
  for (const item of sheet.value?.items ?? []) if (item.shot === 'failed') { item.shot = 'loading'; item.tries++ }
}
let checkTimer: ReturnType<typeof setTimeout> | undefined, checkFailures = 0
/** The request, with the draft's stamp as its key. An answer goes through the handler; a refusal is said, the draft and
 *  its stamp kept, and the marks read again before « Publier… » comes back; no answer is said, and the same request goes
 *  again while the draft is still that stamp. */
async function send(body: PostBody, stamp: string, quiet = false) {
  const at = token
  clearTimeout(checkTimer)
  if (!holding(at)) return
  try {
    const post = await mutation<Post>(POSTS, body, undefined, stamp, 'POST', quiet, TIMEOUT)
    if (!holding(at)) return
    checking.value = false; checkFailures = 0; line.value = ''
    sent.value = post.id
    handle(post, stamp)
    observe([post])
    if (!inFlight(post)) marksMoved()  // an earlier answer of this key, settled since
  } catch (reason) {
    if (!holding(at)) return
    const refusal = refusalOf(reason)
    if (refusal) {
      // Said beside « Publier… ». terms_required opens the conditions in front (api.ts termsAsked).
      checking.value = false; checkFailures = 0; line.value = refusal.message
      marksMoved(); void readPosts()
      return
    }
    checking.value = true
    checkTimer = setTimeout(() => {
      if (!holding(at)) return
      if (followedPost().stamp === stamp) void send(body, stamp, true)
      else { checking.value = false; void readPosts() }  // another draft now: the list says what became of that one
    }, retryDelay(++checkFailures))
  }
}
async function publishNow() {
  const open = sheet.value
  if (!open || sending.value || !shown.value || running.value || checking.value || !holding()) return
  sending.value = true; open.line = ''
  try {
    // Written and read back before it leaves: nothing is sent unless the device keeps this very draft.
    if (!props.poster && !keptBatch()) {
      open.line = UNKEPT
      return
    }
    const { key, body } = requestOf(open.stamp, open.page.id, open.description, open.items.map(({ creation_id, confirmation_id, seen }) => ({ creation_id, confirmation_id, seen })))
    sent.value = null  // the block says this send's outcome, or nothing
    await send(body, key)
    if (sheet.value === open) sheet.value = null
    // After the sheet has given the focus back: the outcome's heading takes it, in view at 360 px and on desktop. An
    // answer that comes later (no answer at first) does not take it from what the owner is doing by then.
    if (sent.value && holding()) void nextTick(() => document.getElementById('titre-resultat')?.focus())
  } finally { sending.value = false }
}

// ── a post's controls ─────────────────────────────────────────────────────────────────────────────────────────
const stopping = ref<string | null>(null), absent = shallowRef<Post | null>(null), answering = ref(false)
// The post `postsLine` is about: said in the outcome block only for its own post, else in « Publications ».
const linePost = ref<string | null>(null)
async function stopPost(post: Post) {
  if (stopping.value || !holding()) return
  const at = token
  stopping.value = post.id; postsLine.value = ''; linePost.value = post.id
  try { const answer = await api<Post>(`${POSTS}/${post.id}/stop`, { method: 'POST', timeout: TIMEOUT }); if (holding(at)) observe([answer]) }
  catch (reason) { if (holding(at)) postsLine.value = message(reason) }
  finally { stopping.value = null }
}
// The owner's word on an unknown post; « Elle n’y est pas » is asked once more, with what publishing again risks.
async function sayOutcome(post: Post, present: boolean) {
  if (answering.value || !holding()) return
  const at = token
  answering.value = true; postsLine.value = ''; linePost.value = post.id
  try {
    const answer = await mutation<Post>(`${POSTS}/${post.id}/outcome`, { present }, undefined, undefined, 'POST', false, TIMEOUT)
    absent.value = null
    if (holding(at)) observe([answer])
  } catch (reason) { absent.value = null; if (holding(at)) { postsLine.value = message(reason); void readPosts(); marksMoved() } }
  finally { answering.value = false }
}
function drop(id: string) {
  keep(remove(draft.value, id))
  void nextTick(() => document.getElementById('titre-votre-publication')?.focus())
}

// ── sliding (D-FB-POST-005): a chosen poster dragged by its handle, with Pointer Events (mouse, finger, pen) ─────
// `sliding`: the drag shown, nothing of it stored: the poster, its place when the drag began, the place it would take
// now, and how far it has moved (page pixels). `grab`: the pointer behind it, and the rows as they were laid out then.
// The rows stay where they are in the page while it lasts: the others make room by a transform, the numbers follow;
// the drop is one edit of the draft, only when the order changed.
const sliding = ref<{ id: string; from: number; to: number; dy: number } | null>(null), placeSaid = ref('')
let grab: { id: string; pointer: number; handle: HTMLElement; startY: number; startScroll: number; clientY: number; base: Draft; middles: number[]; heights: number[] } | null = null
let scrollFrame = 0
const EDGE = 64  // near the top or the bottom of the window the page scrolls by itself
const order = computed(() => sliding.value ? reorder(draft.value.items, sliding.value.from, sliding.value.to) : draft.value.items)
const placeOf = (id: string) => order.value.indexOf(id)
function rowStyle(index: number) {
  const now = sliding.value
  if (!now || !grab) return undefined
  const room = grab.heights[now.from]
  const shift = index === now.from ? now.dy : now.to > now.from && index > now.from && index <= now.to ? -room
    : now.to < now.from && index >= now.to && index < now.from ? room : 0
  return shift ? { transform: `translateY(${shift}px)` } : undefined
}
function press(event: PointerEvent, id: string) {
  if (grab || !holding() || modal.value || sending.value || !event.isPrimary || (event.pointerType === 'mouse' && event.button !== 0)) return
  const handle = event.currentTarget as HTMLElement
  event.preventDefault()  // no text selected under a mouse
  handle.setPointerCapture(event.pointerId)
  handle.focus()
  grab = { id, pointer: event.pointerId, handle, startY: event.clientY, startScroll: window.scrollY, clientY: event.clientY, base: draft.value, middles: [], heights: [] }
  window.addEventListener('keydown', escape, true)
  // A handle Vue removes (its poster taken out of the draft) loses its capture with no event of its own: the document
  // still hears it. Only this pointer's: a second finger's cancel leaves the first one's drag alone.
  document.addEventListener('lostpointercapture', released, true)
  document.addEventListener('pointercancel', released, true)
}
function released(event: PointerEvent) { if (grab && event.pointerId === grab.pointer) settle() }
function dragged(event: PointerEvent) {
  if (!grab || event.pointerId !== grab.pointer) return
  grab.clientY = event.clientY
  track()
}
function track() {
  const held = grab!, dy = held.clientY - held.startY + window.scrollY - held.startScroll
  if (!sliding.value) {
    if (Math.abs(dy) <= SLACK) return  // a tap, or a finger that trembles
    const from = draft.value.items.indexOf(held.id)
    const rows = [...document.querySelectorAll<HTMLElement>('ol.chosen > li')].map(row => row.getBoundingClientRect())
    if (from < 0 || rows.length !== draft.value.items.length) return
    held.heights = rows.map(box => box.height)
    held.middles = rows.map(box => box.top + window.scrollY + box.height / 2)
    sliding.value = { id: held.id, from, to: from, dy }
    scrollFrame = requestAnimationFrame(autoscroll)
  }
  const now = sliding.value!
  now.dy = dy
  now.to = dropIndex(held.middles, now.from, held.middles[now.from] + dy)
}
// While the pointer stays near an edge, the page scrolls a little at each frame, faster nearer the edge, and the row
// keeps following it.
function autoscroll() {
  if (!grab || !sliding.value) return
  const y = grab.clientY, depth = y < EDGE ? y - EDGE : y > innerHeight - EDGE ? y - innerHeight + EDGE : 0
  if (depth) { window.scrollBy({ top: Math.sign(depth) * Math.min(16, Math.max(2, Math.abs(depth) / 4)), behavior: 'instant' }); track() }
  scrollFrame = requestAnimationFrame(autoscroll)
}
function settle() {
  cancelAnimationFrame(scrollFrame)
  window.removeEventListener('keydown', escape, true)
  document.removeEventListener('lostpointercapture', released, true)
  document.removeEventListener('pointercancel', released, true)
  if (grab?.handle.hasPointerCapture(grab.pointer)) grab.handle.releasePointerCapture(grab.pointer)
  grab = null; sliding.value = null
}
// The drop: one edit, only when the order changed and the draft is still the one the drag began on.
function dropped(event: PointerEvent) {
  if (!grab || event.pointerId !== grab.pointer) return
  const now = sliding.value, base = grab.base
  settle()
  if (!now || draft.value !== base || modal.value || sending.value) return
  const next = moveTo(draft.value, now.from, now.to)
  if (next !== draft.value) { keep(next); said(now.id) }
}
// Escape, a pointer the browser cancels, or the page lost to another tab: the order as it was, nothing edited.
function escape(event: KeyboardEvent) { if (event.key === 'Escape' && grab) { event.preventDefault(); event.stopPropagation(); settle() } }
function said(id: string) {
  const at = draft.value.items.indexOf(id), item = known.value[id]
  if (at < 0 || !item) return
  const line = placeLine(titleOf(item), at + 1, draft.value.items.length)
  placeSaid.value = ''
  void nextTick(() => { placeSaid.value = line })  // emptied first: the same words twice are spoken twice
}
// The draft's posters changing under a drag (a refresh took one out, another edit): the drag is put back, nothing edited.
watch(() => draft.value.items.join(), () => { if (grab) settle() })
// With the handle focused, the arrow keys move the poster one place; the focus stays
// on its handle.
function nudge(event: KeyboardEvent, id: string) {
  const by = event.key === 'ArrowUp' ? -1 : event.key === 'ArrowDown' ? 1 : 0
  if (!by || grab) return
  event.preventDefault()
  const next = move(draft.value, id, by)
  if (next === draft.value) return
  keep(next)
  said(id)
  void nextTick(() => document.querySelector<HTMLElement>(`[data-chosen="${id}"] .grip`)?.focus())
}
const followed = computed(() => { const id = followedPost().post; return posts.value.find(post => post.id === id)?.message_fr ?? '' })

// The page's sheets, as App.vue's: focus in on opening and back on closing; Tab goes round inside.
const vModal = {
  mounted(el: HTMLElement & { back?: Element | null }) { el.back = document.activeElement; el.tabIndex = -1; (el.querySelector<HTMLElement>('[data-focus]') ?? el).focus() },
  unmounted(el: HTMLElement & { back?: Element | null }) { (el.back as HTMLElement | null)?.focus?.() },
}
function keepTab(event: KeyboardEvent) {
  const dialog = event.currentTarget as HTMLElement, controls = [...dialog.querySelectorAll<HTMLElement>('button:not(:disabled), a[href], input:not(:disabled), textarea:not(:disabled)')].filter(control => control.checkVisibility())
  const at = document.activeElement, to = event.shiftKey ? (at === controls[0] || at === dialog ? controls.at(-1) : null) : at === controls.at(-1) ? controls[0] : null
  if (to) { event.preventDefault(); to.focus() }
}
const modal = computed(() => !!sheet.value || !!absent.value)
defineExpose({ modal })

const retryAdd = shallowRef<ReturnedPoster | null>(null), addLine = ref(''), adding = ref(false)
function retryReturnedPoster() {
  if (!holding() || !retryAdd.value || adding.value) return
  if (unread.value) readKept()
  void refreshComposer(retryAdd.value)
}
async function refreshComposer(add: ReturnedPoster | null) {
  const at = token
  if (!holding(at) || adding.value) return
  if (add) { adding.value = true; retryAdd.value = add; addLine.value = 'Vérification de l’affiche…' }
  const own = props.poster || unread.value ? null : draft.value.post
  const marks = readCandidates(add?.id), turn = readTurn
  const [items] = await Promise.all([marks, readPosts(), own && readOwnPost(own)])
  if (!holding(at) || !add) return
  adding.value = false
  if (unread.value) { addLine.value = UNREAD; return }
  if (!items || turn !== readTurn || stale.value || readError.value || postsError.value
      || draft.value.items.some(id => !items.some(item => item.id === id))) {
    addLine.value = 'Les affiches et les publications doivent être relues avant l’ajout.'; return
  }
  if (!connected.value) { addLine.value = 'Connectez votre Page avant d’ajouter cette affiche.'; return }
  const item = items.find(entry => entry.id === add.id)
  if (!item || !isCandidate(item)) {
    addLine.value = 'Cette affiche ne peut plus être ajoutée. ' + aloneLine(item?.reason ?? 'gone').text; return
  }
  if (item.download_url !== add.download_url) {
    addLine.value = 'Le fichier confirmé a changé. Ouvrez l’affiche pour vérifier le nouveau fichier.'; return
  }
  // Already in the draft: left where it is, unless it comes to be first (« Publier plusieurs affiches »).
  const present = draft.value.items.includes(add.id)
  if (present && !add.first) {
    retryAdd.value = null; addLine.value = 'Cette affiche est déjà dans votre publication.'; return
  }
  if (running.value || sending.value || checking.value || sheet.value || absent.value) { addLine.value = RUNNING; return }
  if (draft.value.post || [item, ...chosen.value].some(entry => entry.pending || (entry.last && (inFlight(entry.last) || entry.last.status === 'unknown')))) {
    addLine.value = 'Vérifiez le résultat de la publication avant d’ajouter cette affiche.'; return
  }
  if (!present && atLimit(draft.value, limit.value)) { addLine.value = 'La limite d’images est atteinte. Retirez une affiche avant de réessayer.'; return }
  const next = add.first ? putFirst(draft.value, add.id, limit.value) : toggle(draft.value, add.id, limit.value)
  if (!keptBatch(next)) { addLine.value = DRAFT_UNKEPT + ' Réessayez l’ajout.'; return }
  draft.value = next; draftLine.value = ''; retryAdd.value = null
  addLine.value = present ? 'Cette affiche est déjà dans votre publication.' : 'L’affiche a été ajoutée à votre publication.'
}

// ── no Page: the connection from this page (D-KIT-008) ────────────────────────────────────────────────────────
// The draft or the caption is kept first: back from Facebook, « Mon compte » chooses the Page and comes back here, to the
// same post (ADR-130). A tab that cannot keep the return says so; the next tap goes on without it.
const address = computed(() => props.poster ? 'publier-' + props.poster : 'publier')
const connecting = ref(false), connectLine = ref(''), manualReturn = ref(false)
async function connectPage() {
  const shop = bound.value, at = token, from = address.value
  if (connecting.value || !holding(at) || typeof shop !== 'number' || state.value !== 'shown' || !saveBeforeLeaving()) return
  connecting.value = true; connectLine.value = ''
  try {
    const still = () => holding(at) && bound.value === shop && state.value === 'shown' && location.hash === '#' + from
    if (await startFacebook(shop, from, { still, unkept: manualReturn.value }) === 'unkept') manualReturn.value = true
  } catch (reason) { if (holding(at)) connectLine.value = message(reason) }
  finally { connecting.value = false }
}
// « Publier plusieurs affiches »: this page's poster goes first in the post of several, when App.vue takes it.
function several() {
  const item = chosen.value[0]
  if (props.onSeveral && item) props.onSeveral({ id: item.id, download_url: item.download_url })
  else location.hash = 'publier'
}

// Each hold starts afresh: what an earlier one had begun is not this one's.
function begin() {
  clearTimeout(pollTimer); clearTimeout(checkTimer); settle(); placeSaid.value = ''
  sheet.value = null; absent.value = null; replacing.value = null; checking.value = false; checkFailures = 0; pollFailures = 0
  line.value = ''; postsLine.value = ''; draftLine.value = ''; unreadLine.value = ''; takenLines.value = []
  sent.value = null; connectLine.value = ''; manualReturn.value = false
  // What this tab read before it lost the page may be old (another tab may have published meanwhile): « Publier… »
  // stays off until the candidates are read again, as after a refusal (third code review of T-FB-013).
  stale.value = true
  excludedOpen.value = false; excluded.value = []; excludedNext.value = null; excludedError.value = ''; repairError.value = ''
  single.value = { stamp: crypto.randomUUID(), post: null }; alone.value = null; remarked = new Set(); sought = new Set()
  // From the final panel: the caption its field shows, given once on this navigation (a failed or refused write there
  // left storage behind it); the description's rules judge it here. What this page showed for this poster since (handed
  // or typed) is kept when the page is taken back from another tab; a direct address reads storage.
  if (props.poster && props.handed?.poster === props.poster) { carried = { poster: props.poster, text: props.handed.text }; emit('handed') }
  caption.value = ''; captionRead = false; captionLine.value = ''
  if (props.poster && carried?.poster === props.poster) { caption.value = carried.text; captionRead = true }
  else if (props.poster) { try { caption.value = readCaption(shopStorage.getItem(shopKey('caption.' + props.poster))); captionRead = true } catch { captionLine.value = CAPTION_UNKEPT } }
  readKept()
  const add = props.poster ? null : props.addPoster ?? null
  discardAdd()
  void refreshComposer(add)
}
if (!lockless) void hold({ ifAvailable: true })
else discardAdd()
// One page for both addresses (`#publier`, `#publier-<id>`), under the same hold: a remount would ask for the lock
// before this instance had given it back. Another poster starts afresh, and what the earlier one began stays stopped.
watch(() => props.poster, () => { if (holding()) { token++; begin() } })
// Ownership goes before the lock: what was on its way when the view closed finds it closed, and does nothing.
onBeforeUnmount(() => { closed = true; owner.value = false; release?.(); clearTimeout(pollTimer); clearTimeout(checkTimer); settle() })
</script>

<template>
  <section class="gallery shop-publish" aria-labelledby="titre-page-publier">
    <div class="titlerow"><div class="what"><h1 id="titre-page-publier" class="page-title" tabindex="-1">Publier sur Facebook</h1>
      <p v-if="owner && connected" class="meta">Sur la Page <span translate="no">{{ page!.name }}</span></p></div>
      <button v-if="!modal" type="button" class="text-button" aria-haspopup="dialog" @click="emit('guide', $event)">Aide à la publication</button>
    </div>
    <div v-if="lockless" class="empty chat-elsewhere"><p role="status">Ce navigateur ne permet pas la page Publier. Ouvrez l’atelier dans un navigateur à jour.</p></div>
    <div v-else-if="owner === false" class="empty chat-elsewhere"><p role="status">La page Publier est ouverte dans un autre onglet.</p><button type="button" class="primary" @click="takeOver">Continuer ici</button></div>
    <template v-else-if="owner">
    <!-- The outcome of the latest send, first under the title (D-KIT-008): the state in the server's words, Facebook's link
         or the owner's answers. Its heading takes the focus after the send. -->
    <section v-if="outcome" class="group outcome" aria-labelledby="titre-resultat">
      <h2 id="titre-resultat" tabindex="-1">Résultat de la publication</h2>
      <div class="post">
        <img v-if="outcome.post.items[0]?.thumbnail_url" :src="outcome.post.items[0].thumbnail_url" width="48" height="60" alt="" /><span v-else class="blank" aria-hidden="true" />
        <small><span translate="no">{{ outcome.post.page_name }}</span> · {{ outcome.count }}</small>
        <span class="said">{{ outcome.state }}</span>
        <div v-if="outcome.link || outcome.ask" class="row">
          <a v-if="outcome.link" :href="outcome.link.href" target="_blank" rel="noopener">{{ outcome.link.label }}</a>
          <template v-if="outcome.ask"><button class="secondary" :disabled="answering" @click="sayOutcome(outcome!.post, true)">Elle est sur ma Page</button><button class="secondary" :disabled="answering" @click="absent = outcome!.post">Elle n’y est pas</button></template>
        </div>
      </div>
      <p v-if="postsLine && linePost === outcome.post.id" class="why" role="alert">{{ postsLine }}</p>
    </section>
    <p v-if="reading && page === undefined" role="status">Lecture de votre Page et de vos affiches…</p>
    <p v-if="readError" class="why lead" role="alert">{{ readError }} <button class="text-button" @click="readCandidates()">Réessayer</button></p>
    <div v-if="page !== undefined && !connected" class="refusal"><p>{{ page ? 'Votre Page est à reconnecter.' : 'Aucune Page Facebook n’est connectée.' }}</p>
      <p v-if="manualReturn" id="retour-manuel" role="status">{{ manualReturnLine(address) }}</p>
      <button type="button" class="primary" :disabled="connecting" :aria-busy="connecting || undefined" :aria-describedby="manualReturn ? 'retour-manuel' : undefined" @click="connectPage">{{ manualReturn ? 'Continuer vers Facebook' : page ? 'Reconnecter ma Page' : 'Connecter ma Page Facebook' }}</button>
      <p v-if="connectLine" class="why lead" role="alert">{{ connectLine }}</p></div>
    <div v-if="repairError && (!connected || poster)" class="refusal">
      <p class="why" role="alert">{{ repairError }}</p>
      <label v-if="poster && (!connected || !chosen.length)">Légende de l’affiche<textarea :value="caption" rows="4" @input="typeDescription(($event.target as HTMLTextAreaElement).value)" /></label>
      <label v-if="!poster && !connected && !unread">Description de la publication<textarea :value="description" rows="4" @input="typeDescription(($event.target as HTMLTextAreaElement).value)" /></label>
      <button v-if="!connected && unread" type="button" class="text-button" @click="readAgain">Relire la publication</button>
      <button v-if="!connected && unread === 'damaged'" type="button" class="secondary" @click="dropDamaged">Vider</button>
    </div>
    <div v-if="addLine" class="refusal"><p id="retour-ajout" role="status">{{ addLine }}</p>
      <button v-if="retryAdd && !adding" type="button" class="text-button" @click="retryReturnedPoster">Réessayer l’ajout</button></div>
    <p v-if="line && !beside" class="why lead" role="alert">{{ line }}</p>
    <div v-if="connected && accepted === false" class="refusal"><p>Acceptez d’abord les conditions d’utilisation pour publier.</p><button class="secondary" @click="emit('terms')">Lire les conditions</button></div>

    <section v-if="connected" class="group" aria-labelledby="titre-votre-publication">
      <h2 id="titre-votre-publication" tabindex="-1">Votre publication</h2>
      <template v-if="poster">
        <template v-if="alone && !isCandidate(alone)"><p>{{ aloneLine(alone.reason).text }}</p>
          <button v-if="aloneLine(alone.reason).open" class="secondary" :disabled="reading || stale || !!readError" @click="repairPoster(alone.id)">Ouvrir l’affiche</button></template>
      </template>
      <!-- A draft kept here that cannot be read is never an empty one: nothing is removed, written over or sent. -->
      <template v-else-if="unread"><p class="why" role="alert">{{ UNREAD }}</p>
        <div class="row"><button type="button" class="secondary" @click="readAgain">Réessayer</button><button v-if="unread === 'damaged'" type="button" class="secondary" @click="dropDamaged">Vider</button></div>
        <p v-if="unreadLine" class="why" role="alert">{{ unreadLine }}</p></template>
      <!-- For one poster, its image beside the field on a wide screen: the card is never half empty. -->
      <div v-if="poster ? chosen.length : !unread" class="describe">
        <figure v-if="poster" class="single"><img :src="chosen[0].thumbnail_url ?? chosen[0].download_url" width="200" height="250" alt="" /><figcaption translate="no">{{ titleOf(chosen[0]) }}</figcaption></figure>
        <div class="fields">
        <label>Description de la publication<textarea :value="description" name="description" autocomplete="off" rows="6" aria-describedby="regle-description compte-description etat-description" :aria-invalid="!!faultLine(description) || undefined" @input="typeDescription(($event.target as HTMLTextAreaElement).value)" /></label>
        <p id="regle-description" class="help">{{ RULE }}</p>
        <p id="compte-description" class="meta">{{ codePoints(description).toLocaleString('fr-FR') }} / 2 000</p>
        <p id="etat-description" class="why" role="status">{{ faultLine(description) || draftLine || captionLine }}</p>
        <p v-if="poster" class="help">C’est la légende de cette affiche, la même que dans « Partager ».</p>
        <div v-if="captions.length" class="row"><button v-for="entry in captions" :key="entry.title" type="button" @click="takeCaption(entry)">Reprendre la légende de « {{ entry.title }} »</button></div>
        <div v-if="replacing" class="refusal" role="group" aria-labelledby="question-remplacer"><p id="question-remplacer">Remplacer la description par la légende de « {{ replacing.title }} » ?</p>
          <div class="row"><button class="secondary" @click="keep(describe(draft, replacing.text)); replacing = null">Remplacer</button><button class="secondary" @click="replacing = null">Garder la description</button></div></div>
        <!-- The images after the description, as the post shows them on Facebook (the owner's words, 2026-11-22:
             « description on top, and images after that »). -->
        <template v-if="!poster">
          <p v-for="taken in takenLines" :key="taken" class="why" role="status">{{ taken }}</p>
          <p v-if="!chosen.length" class="help">Choisissez vos affiches plus bas, dans l’ordre de la publication.</p>
          <ol v-else class="chosen" :class="{ sliding }">
            <li v-for="(item, index) in chosen" :key="item.id" :data-chosen="item.id" :class="{ lifted: sliding?.id === item.id }" :style="rowStyle(index)">
              <img v-if="item.thumbnail_url" :src="item.thumbnail_url" width="48" height="60" alt="" /><span v-else class="blank" aria-hidden="true" />
              <span class="name"><span class="number" aria-hidden="true">{{ placeOf(item.id) + 1 }}</span><strong translate="no">{{ titleOf(item) }}</strong><span v-if="placeOf(item.id) === 0" class="badge">En tête</span></span>
              <!-- The row's two actions at its right end (the owner's choice, 2026-11-22): the bin, then the handle. The handle
                   is the only part a drag starts from (a swipe elsewhere on the row scrolls the page); its arrow keys move one
                   place. Both glyphs are drawn in the icon set's style (App.vue ICONS: 16 px, stroke 1.5, round caps). -->
              <span class="row-end">
                <button type="button" class="ghost icon bin" :aria-label="`Retirer « ${titleOf(item)} »`" :title="`Retirer « ${titleOf(item)} »`" @click="drop(item.id)">
                  <svg class="i" viewBox="0 0 16 16" aria-hidden="true"><path d="M2.5 4.5h11M6.5 4.5V3h3v1.5M4 4.5l.7 8.5h6.6l.7-8.5M6.8 7v4M9.2 7v4" /></svg></button>
                <button v-if="chosen.length > 1" type="button" class="ghost icon grip" :aria-label="`Déplacer ${titleOf(item)}`" aria-describedby="aide-glisser"
                  @pointerdown="press($event, item.id)" @pointermove="dragged" @pointerup="dropped" @pointercancel="released" @lostpointercapture="released" @keydown="nudge($event, item.id)">
                  <svg class="i" viewBox="0 0 16 16" aria-hidden="true"><path d="M3.5 5h9M3.5 8h9M3.5 11h9" /></svg></button>
              </span>
            </li>
          </ol>
          <p v-if="chosen.length > 1" id="aide-glisser" class="help">Glissez une affiche par sa poignée pour changer l’ordre.<span class="visually-hidden"> Au clavier, les flèches haut et bas la déplacent d’une place.</span></p>
          <p class="visually-hidden" role="status">{{ placeSaid }}</p>
          <p v-if="limit !== null" class="help">{{ limit }} images au plus par publication</p>
        </template>
        <div class="row"><button class="primary" :disabled="action !== 'ready' || reading || sending" :aria-describedby="whyShown ? 'pourquoi-publier' : undefined" @click="openSheet">{{ again ? 'Publier à nouveau…' : 'Publier…' }}</button>
          <button v-if="!poster" class="secondary" :disabled="!draft.items.length && !draft.description" @click="keep(emptyDraft()); replacing = null">Vider</button></div>
        <p v-if="whyShown" id="pourquoi-publier" :class="helpOnly(action) ? 'help' : 'why'">{{ why }}</p>
        <p v-if="line" class="why" role="alert">{{ line }}</p>
        </div>
      </div>
      <template v-if="poster">
        <p v-if="draftCount" class="help">Votre publication en préparation ({{ posterCount(draftCount) }}) est gardée. <a href="#publier">La voir</a></p>
        <button type="button" class="secondary way" @click="several">Publier plusieurs affiches</button>
      </template>
    </section>

    <section v-if="connected && !poster && !unread" class="group" aria-labelledby="titre-confirmees">
      <h2 id="titre-confirmees">Affiches confirmées</h2>
      <p v-if="gridLine" class="why">{{ gridLine }}</p>
      <p v-if="!grid.length" class="help">Aucune affiche confirmée au format Publication ou Carré pour le moment.</p>
      <ul v-else class="tiles">
        <li v-for="item in grid" :key="item.id"><button type="button" class="tile" :aria-pressed="draft.items.includes(item.id)"
          :disabled="!draft.items.includes(item.id) && (full || item.pending)" @click="keep(toggle(draft, item.id, limit))">
          <img v-if="item.thumbnail_url" :src="item.thumbnail_url" width="150" height="188" alt="" loading="lazy" /><span v-else class="blank" aria-hidden="true" />
          <span v-if="draft.items.includes(item.id)" class="number" aria-hidden="true">{{ placeOf(item.id) + 1 }}</span>
          <strong translate="no">{{ titleOf(item) }}</strong>
          <span v-if="item.pending" class="mark">Résultat inconnu : répondez plus bas</span>
          <span v-else-if="item.published_at" class="mark">Publiée le {{ day(item.published_at) }}</span>
        </button></li>
      </ul>
      <p v-if="gridNext" class="more"><button type="button" :disabled="gridLoading || reading" :aria-busy="gridLoading || undefined" @click="moreGrid">Voir plus</button></p>
      <details v-if="excludedCount" class="left-out" :open="excludedOpen" @toggle="toggleExcluded">
        <summary>Affiches à préparer ({{ excludedCount }})</summary>
        <ul><li v-for="item in excluded" :key="item.id">
          <div :id="'a-preparer-' + item.id"><strong translate="no">{{ item.title || item.name }}</strong><small>{{ exclusionReason[item.reason] }}</small></div>
          <button type="button" class="text-button" :aria-describedby="'a-preparer-' + item.id" :disabled="reading || stale || !!readError" @click="repairPoster(item.id)">
            {{ onPage(item.primary_format) ? 'Vérifier l’affiche' : item.kind === 'free' ? 'Ouvrir l’affiche' : 'Préparer au format Publication' }}
          </button>
        </li></ul>
        <p v-if="repairError" class="why" role="alert">{{ repairError }}</p>
        <p v-if="excludedError" class="why" role="alert">{{ excludedError }} <button class="text-button" @click="readExcluded()">Réessayer</button></p>
        <p v-else-if="excludedLoading" role="status">Lecture des affiches à préparer…</p>
        <button v-else-if="excludedNext" type="button" @click="readExcluded()">Voir plus</button>
        <p v-else-if="excludedOpen && !reading && !excluded.length">Aucune affiche à préparer pour le moment.</p>
      </details>
    </section>

    <!-- Always shown: an unknown post must be answerable with no Page connected (after a restore every connection is gone). -->
    <section class="group" aria-labelledby="titre-publications">
      <h2 id="titre-publications">Publications</h2>
      <p v-if="checking" class="why" role="status">{{ LOST }}</p>
      <p v-if="postsLine && linePost !== outcome?.post.id" class="why" role="alert">{{ postsLine }}</p>
      <p v-if="postsError" class="why" role="alert">{{ postsError }} <button class="text-button" @click="readPosts()">Réessayer</button></p>
      <p v-else-if="!postsRead" role="status">Lecture des publications…</p>
      <p v-else-if="!posts.length" class="help">Aucune publication pour le moment.</p>
      <ol v-if="posts.length" class="posts">
        <li v-for="entry in lines" :key="entry.post.id" :data-post="entry.post.id">
          <img v-if="entry.post.items[0]?.thumbnail_url" :src="entry.post.items[0].thumbnail_url" width="48" height="60" alt="" /><span v-else class="blank" aria-hidden="true" />
          <small><time :datetime="entry.post.sent_at">{{ moment(entry.post.sent_at) }}</time> · <span translate="no">{{ entry.post.page_name }}</span> · {{ entry.count }}</small>
          <span class="said">{{ entry.state }}</span>
          <span v-if="entry.stopping" class="help">Arrêt demandé.</span>
          <span v-if="pollFailed && inFlight(entry.post)" class="help">Lecture interrompue : nouvel essai dans quelques secondes.</span>
          <div v-if="entry.link || entry.ask || entry.stop" class="row">
            <a v-if="entry.link" :href="entry.link.href" target="_blank" rel="noopener">{{ entry.link.label }}</a>
            <button v-if="entry.stop" class="secondary" :disabled="stopping === entry.post.id" @click="stopPost(entry.post)">Arrêter l’envoi</button>
            <template v-if="entry.ask"><button class="secondary" :disabled="answering" @click="sayOutcome(entry.post, true)">Elle est sur ma Page</button><button class="secondary" :disabled="answering" @click="absent = entry.post">Elle n’y est pas</button></template>
          </div>
        </li>
      </ol>
      <p v-if="postsNext" class="more"><button type="button" @click="readPosts(true)">Voir plus</button></p>
      <p class="visually-hidden" role="status">{{ followed }}</p>
    </section>

    <div v-if="sheet" v-modal class="confirm-sheet" role="dialog" aria-modal="true" aria-labelledby="titre-publier-sur" @keydown.esc="sending || closeSheet()" @keydown.tab="keepTab"><div class="confirm">
      <h2 id="titre-publier-sur">Publier sur <span translate="no">{{ sheet.page.name }}</span> ?</h2>
      <p class="label">Description</p>
      <p class="sent-text">{{ sheet.description || 'Sans description.' }}</p>
      <ol class="strip" aria-label="Les images, dans l’ordre de la publication">
        <li v-for="(item, index) in sheet.items" :key="item.creation_id"><a :href="item.file" target="_blank" rel="noopener">
          <img :key="item.tries" :src="item.thumb" width="88" height="110" :alt="`Image ${index + 1} : ${item.title}`" @load="item.shot = 'loaded'" @error="item.shot = 'failed'" /></a>
          <span class="number" aria-hidden="true">{{ index + 1 }}</span></li>
      </ol>
      <template v-if="sheet.items.some(item => item.shot === 'failed')"><p class="why" role="alert">Une image n’a pas pu être affichée : elle doit être vue avant d’être publiée.</p><button class="secondary" @click="retryShots">Réessayer</button></template>
      <p v-if="sheet.already" class="why">{{ sheet.already }}</p>
      <p v-if="sheet.line" class="why" role="alert">{{ sheet.line }}</p>
      <p v-else-if="sheetWhy" class="why">{{ sheetWhy }}</p>
      <div class="row"><button class="primary" :disabled="sending || !shown || running || checking" :aria-busy="sending || undefined" @click="publishNow">{{ sheet.label }}</button><button class="secondary" data-focus :disabled="sending" @click="closeSheet">Annuler</button></div>
    </div></div>
    <div v-if="absent" v-modal class="confirm-sheet" role="dialog" aria-modal="true" aria-labelledby="titre-absente" @keydown.esc="answering || (absent = null)" @keydown.tab="keepTab"><div class="confirm">
      <h2 id="titre-absente">Elle n’est pas sur votre Page ?</h2><p>Si elle apparaît plus tard, publier à nouveau créera un doublon.</p>
      <div class="row"><button class="primary" :disabled="answering" @click="sayOutcome(absent, false)">Elle n’y est pas</button><button class="secondary" data-focus :disabled="answering" @click="absent = null">Annuler</button></div>
    </div></div>
    </template>
  </section>
</template>

<style scoped>
.shop-publish { padding: clamp(18px, 4vw, 46px) 0 30px; overflow-wrap: anywhere }
.titlerow .text-button { min-height: 44px }
.shop-publish > .group, .shop-publish > .refusal { margin-top: 20px }
.group { display: grid; gap: 12px }
.group > :is(h2, p, label, figure, ol, ul) { margin: 0 }
.group label { margin: 0 }
.refusal { display: grid; gap: 8px; justify-items: start; color: var(--warn) }
.refusal p { margin: 0; font-weight: 600 }
.refusal a { display: inline-flex; align-items: center; min-height: 44px; font-weight: 600 }
.why.lead { text-align: left }
.group .why, .group .row { margin-top: 0 }
.label { font-size: 13px; font-weight: 650; color: var(--muted) }
/* A number on a chosen poster: the disc of a chosen style (DESIGN.md « Style tile »), with its place in the post. */
.number { display: inline-grid; place-items: center; flex: none; min-width: 24px; height: 24px; padding: 0 6px; border-radius: 999px; background: var(--invert); color: var(--invert-ink); font-size: 12.5px; font-weight: 700 }
.blank { display: block; background: var(--raised); border-radius: 4px }
.chosen, .posts, .tiles, .strip, .left-out ul { list-style: none; margin: 0; padding: 0 }
.chosen li, .posts li, .outcome .post { display: grid; grid-template-columns: 48px minmax(0, 1fr); gap: 6px 14px; align-items: start; padding: 12px 0 }
.outcome .post { padding: 0 }
.chosen li + li, .posts li + li { border-top: 1px solid var(--line) }
.chosen :is(img, .blank), .posts :is(img, .blank), .outcome :is(img, .blank) { width: 48px; height: 60px; object-fit: contain; border-radius: 4px; grid-row: span 4 }
/* A chosen poster: its picture, its name, then its two actions at the row's right end (the bin, then the handle). */
.chosen li { position: relative; background: var(--surface); grid-template-columns: 48px minmax(0, 1fr) auto; align-items: center }
.chosen li > :is(img, .blank) { grid-column: 1; grid-row: 1 }
.chosen .name { grid-column: 2; grid-row: 1 }
.chosen .row-end { grid-column: 3; grid-row: 1; align-self: center; display: flex; align-items: center; gap: 2px }  /* not « .actions »: style.css gives that one a top margin */
.chosen .name { align-self: center }
.chosen .row-end .i { color: var(--muted) }
.chosen .grip { touch-action: none; user-select: none; -webkit-user-select: none; cursor: grab }
/* While a poster is dragged: it is lifted over the others (what floats has --lift) and follows the pointer; the others
   make room in 150 ms (at once under reduced motion, style.css), and the drop is instant. */
.chosen.sliding .grip { cursor: grabbing }
.chosen.sliding li:not(.lifted) { transition: transform .15s ease-out }
.chosen li.lifted { z-index: 1; border-radius: var(--field); box-shadow: var(--lift) }
.chosen .name { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; min-width: 0 }
.describe, .fields { display: grid; gap: 12px; min-width: 0 }
.fields > :is(p, label) { margin: 0 }
.group:has(.single) .describe { grid-template-columns: 200px minmax(0, 1fr); gap: 24px; align-items: start }
@media (width <= 720px) { .group:has(.single) .describe { grid-template-columns: minmax(0, 1fr) } }
.single { display: grid; gap: 8px; justify-items: start; margin: 0 }
.single img { width: min(100%, 200px); height: auto; border-radius: 5px; box-shadow: var(--poster-shadow) }
.single figcaption { font-weight: 700 }
.way { display: inline-flex; align-items: center; min-height: 44px; justify-self: start; font-weight: 600 }
/* The grid: a tap adds the poster at the end or takes it out; chosen, the selection ring of a chosen style and its number. */
.tiles { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(150px, calc(50% - 6px)), 1fr)); gap: 12px }
.tile { position: relative; display: grid; gap: 6px; align-content: start; justify-content: stretch; width: 100%; height: 100%; min-height: 0; padding: 6px 6px 10px; border: 1px solid var(--line); border-radius: 18px; background: var(--surface); text-align: left; overflow-wrap: anywhere }
.tile[aria-pressed=true] { box-shadow: 0 0 0 2px var(--ground), 0 0 0 5px var(--text) }
.tile:focus-visible { outline-offset: 6px }  /* outside the selection ring, as a style tile's */
.tile :is(img, .blank) { width: 100%; height: auto; aspect-ratio: 4 / 5; object-fit: contain; border-radius: 12px }
.tile strong { padding: 0 4px }
.tile .number { position: absolute; top: 12px; left: 12px }
.tile .mark { padding: 0 4px; font-size: 12.5px; font-weight: 600; color: var(--muted) }
.tile:disabled .mark { color: var(--faint) }
.left-out { border-top: 1px solid var(--line); padding-top: 6px }
.left-out summary { cursor: pointer; min-height: 44px; padding-block: 12px; font-weight: 650 }
.left-out li { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 4px 16px; border-top: 1px solid var(--line); padding-block: 8px }
.left-out li div { min-width: 0; overflow-wrap: anywhere }
.left-out li small { display: block; color: var(--muted) }
.left-out button { min-height: 44px }
.left-out p { margin: 0 }
:is(.posts, .outcome) small { color: var(--muted) }
:is(.posts, .outcome) .said { font-weight: 600 }
:is(.posts, .outcome) .row { align-items: center }
:is(.posts, .outcome) .row a, .confirm a { display: inline-flex; align-items: center; min-height: 44px; color: var(--text) }
/* The sheet's strip scrolls sideways inside the sheet, never the page. */
.strip { display: flex; gap: 10px; overflow-x: auto; overscroll-behavior-x: contain; padding: 4px 2px 8px }
.strip li { position: relative; flex: none }
.strip img { display: block; width: 88px; height: 110px; object-fit: contain; border-radius: 5px; background: var(--raised) }
.strip .number { position: absolute; top: 6px; left: 6px; pointer-events: none }
.sent-text { max-height: 30vh; overflow: auto; padding: 10px 14px; border: 1px solid var(--line); border-radius: var(--field); background: var(--surface); color: var(--text); white-space: pre-wrap }
</style>
