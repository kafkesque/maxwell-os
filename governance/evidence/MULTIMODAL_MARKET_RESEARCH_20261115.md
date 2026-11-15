# Multimodal retrieval & figure recall — market research and verdict (2026-11-15)

**Live-verified sources only.** Each row was fetched in this session; anything I could not fetch is marked
UNVERIFIED rather than asserted.

---

## 0. The sheet: nothing further is needed from you

`T391_ANSWER_SHEET.csv` is **closed as received**: 24 rows, 19 `Q3` ticks, **19/19 with a quote**. That is
exactly what the design required. My earlier §10 note was not a request — it was a record of two facts I
found while reading it (the file is saved cp1252 rather than UTF-8, and your quotes fall into four kinds).
**Neither needs action from you.** If you re-save it someday, use UTF-8; if not, the reader handles both.

What remained was *mine*: classifying the 19 quotes. Provisional classification, in
`governance/evidence/t391_q3_classification_draft_20261115.csv`, is derived from your own notes
(*"not principle maybe process instance"*, *"not sure if its tool instruction"*, *"collection of useful
transferable tips"*). You may veto any row; nothing depends on your doing so.

---

## 1. Your two questions are different questions

| your question | what kind of problem it is | answer in one line |
|---|---|---|
| **Q1** can the figure/table/diagram be *recalled together with* the principle, growth edge, process template, tool instruction, process instance? | **retrieval architecture** | **Yes — and cheaply**, but by *binding + a second index*, never by mixing pictures into the evidence chain |
| **Q2** can the image be *embedded into the body text* when it goes to Anytype or Obsidian? | **transport / display** | **Yes in both** — Anytype verified today; Obsidian documented but I could not live-verify it |

---

## 2. Q2 first, because it is already solved by the targets: verified

**Anytype — VERIFIED** (`https://doc.anytype.io/anytype/create/files-and-media.md`, fetched 2026-11-15):

> *"In Anytype, files aren't just attachments — they're Objects in their own right… This means a file exists
> once but can be linked across as many Objects as you need — no duplicates, no clutter."*
> File Types: **Image** (JPG/PNG/GIF, preview at top), **Video**, **Audio**, **File**. Adding: drag-drop,
> `cmd/ctrl+v`, or the `/file` block → *"This will add the file as a block in the page and create a standalone
> Object in the space."*

So in Anytype a figure can be **inline in the body of the object that carries the principle**, and the same
image can be referenced by many principles without duplication. That is exactly the shape you asked for.

**Obsidian — UNVERIFIED THIS SESSION** (two fetches failed to simplify: `help.obsidian.md/embeds`,
`publish.obsidian.md/help/Embeds`; the GitHub raw path 404'd). Its embed syntax is `![[file]]`/`![](path)` with
a configurable attachments folder — **treated here as documented but not verified**, and it is a *display*
target only, so an error there cannot corrupt the store.

**But the repo's exporters carry no images at all.** `pipeline/stage6c_obsidian_export.py` has **no**
image/attachment/media handling (grep: zero hits) and `pipeline/stage6b_anytype_push.py` has **no** file or
image block path. So Q2 is "possible in the targets, not implemented in our writers" → **T-403**.

---

## 3. Q1: the market, live-verified

| technology | what it is (as fetched) | verified source | fit for Maxwell OS |
|---|---|---|---|
| **EmbeddingGemma 2** | **740M open MULTIMODAL embedder**: text (incl. code), **images, video, audio** → **one 768-d space**; 270M text backbone + selectable **170M vision** + 300M audio; **MRL 128/256/512/768** (up to **6×** storage cut); 8K context; Apache 2.0; on-device | `huggingface.co/google/embeddinggemma-2` | **best fit found**: C1 ($0), C22 (local), C2/C4 (open weights), and a *single* space makes text↔figure recall native |
| EmbeddingGemma 300M | 300M **text-only**, 100+ languages, on-device | `huggingface.co/google/embeddinggemma-300m` | superseded by v2 for our need |
| **ColPali** | retrieval by embedding **page images**; multi-vector + **late interaction**; introduces **ViDoRe**; *"largely outperforms modern document retrieval pipelines while being drastically simpler, faster"* | `arxiv.org/abs/2407.01449` | strong for page-level visual docs; heavy per-page multi-vector storage |
| **ColQwen2** | Qwen2-VL-2B + ColBERT multi-vector, **dynamic resolution**, no resize | `huggingface.co/vidore/colqwen2-v1.0` | best-in-class page retrieval; 2B VLM per page |
| **GME-Qwen2-VL** | unified multimodal embeddings, **text / image / image-text pair**, Any2Any retrieval | `huggingface.co/Alibaba-NLP/gme-Qwen2-VL-7B-Instruct` | excellent quality, 7B — too heavy for our marginal gain |
| **SigLIP 2** | multilingual vision-language encoder, improved **localization + dense features** | `arxiv.org/abs/2502.14786` | good single-vector image encoder; single-vector = coarser than late interaction |
| **jina-clip-v2** | general-purpose **multilingual multimodal** text+image embedder | `huggingface.co/jinaai/jina-clip-v2` | viable fallback; no MRL, no unified 4-modality space |

### 3.1 The decisive arithmetic (why the whole corpus cannot go visual)

ColQwen2/ColPali produce **multi-vector** page representations (~1,000 patch vectors/page). At 128 dims fp16
that is ≈260 KB/page. Our library is roughly 450k pages → **≈120 GB** and a VLM forward pass per page.

**Scoped to the books where text extraction already failed** (the 67 OCR books + 3 no-text-layer), ≈20k pages →
**≈5 GB** and **≈2–4 h** on this host. That is the only scale at which late-interaction page retrieval pays.

**EmbeddingGemma 2 at the *figure* level** is the opposite: ~30k figure crops × 128-d fp16 = **≈8 MB**, and the
170M vision encoder embeds them in **minutes**. Cost is not the constraint there; *correctness* is.

---

## 4. Verdict: MUST / SHOULD / WORTH / NO

### MUST — bind the figure to the claim (no model, no new index) · T-403

1. **Extract** every figure from the container at S0 into a declared sibling tree
   (`knowledge pipeline/assets/<book>/…`), for embedded-image objects **and** rendered page regions for scans.
2. **Bind**: each FB gets `figure_refs: [asset_id]`, resolved from the segment's figure metadata (T-401) —
   *not* guessed by proximity at serving time.
3. **Render**: the exporters write the image inline (Anytype `/file` block; Obsidian embed) beside the FB text.
4. **Invariant that must not bend**: the figure is an **adjacent artifact, never a warrant**. An FB whose
   principle is only stated by a picture stays `NOT_TEXT_WARRANTED` (D-3492).

This alone answers "recall the figure together with the principle", because retrieval is text-first and the
figure is *attached to the retrieved row*. No embedding of pixels is required for that.

### SHOULD — one multimodal index over figure crops + FB text · T-404

**Adopt `google/embeddinggemma-2`** (vision encoder only, 170M) to embed the figure crops, and — the reason to
prefer it over CLIP-family singles — its **shared 768-d space** lets a *text* query ("the tangent diagram",
"the grid that shows hierarchy") retrieve a *figure* directly, and lets a figure sit next to its principle in the
same index. Use **MRL 128-d** for the hot index: ~8 MB for all crops, expandable to 768-d if quality demands.

**Do not replace the current text embedder** (`BAAI/bge-m3`, `config/pipeline_config.yaml:457-460`) in the same
move: swapping it re-embeds ~323k segments and **re-clusters the corpus**, which re-keys S1.5/S2 and destroys the
byte-identical re-extraction property (D-3480). New index in parallel; a swap only as a measured A/B after the
anchor exists.

### WORTH — page-image retrieval, scoped to the books text extraction already failed · T-405 (deferred)

**ColQwen2-v1.0** (or ColPali) over **only** the 67 OCR books + 3 no-text-layer books: ≈20k pages, ≈5 GB, ≈2–4 h.
This is the one place where a visual index beats text, because there the text *is* a machine transcription whose
errors we measured (28.65 `|`-for-`I` per 1k tokens, BUG-1477). Trigger: after T-403/T-404 land and the anchor can
score whether served answers improve.

### NO — do not adopt now

- **Whole-corpus page-image index** (ColQwen2/ColPali on 1,531 books): ~120 GB, days of VLM passes, and it would
  demote the text warrant that S5 NLI and the `excerpt_sha` anchor depend on.
- **GME-Qwen2-VL-7B**: +7B parameters for a marginal quality gain over a 170M vision encoder on *figure crops*.
- **Vision-captioning figures into the evidence store**: a model's description of a picture is not the author's
  sentence (D-3492, and the measured 4.35 % precision failure in D-3491).
- **Any new vector DB**: the existing FAISS/sqlite-vec path is sufficient for a second index.

---

## 5. Hidden conflicts / cascading tax

1. **D-3480 (byte-identical re-extraction) vs figure extraction.** Writing assets changes **no** `.md` byte, so
   it is safe — provided images never go back inside `books/` (D-3485 keeps it md-only).
2. **BUG-918 regression risk.** Any image export must write **files + manifest**, never base64 in the `.md`
   (that produced a 895 MB book and 95 `data:image` blobs).
3. **Multi-vector storage is the trap, not compute.** Estimate per page *before* scoping: 260 KB/page × pages.
4. **MRL truncation is a one-way door in a *stale* index** — if 128-d is chosen, a later 768-d upgrade means a full
   re-embed. Record the chosen dim on the index manifest, with the model sha, so a mismatch is detectable.
5. **Two indexes must never be merged into one ranking.** A visual hit is a *pointer to look*, not evidence;
   merging lets a picture outrank a text-warranted principle.
6. **The exporters are text-only today** — adding image output is a writer change and must be idempotent, or a
   re-export duplicates attachments on every run.
7. **Anytpe file Objects are themselves Objects** (verified) — a careless push could flood the space with
   thousands of orphan File Objects. They must be created *under* the FB object's relation, with a `relationKey`
   that the export can reconcile (the standing Anytype rules apply: typeKey/relationKey/OID discipline).

## 6. What is still UNVERIFIED

- Obsidian embed docs (two fetch failures) — documented syntax assumed, not verified here.
- EmbeddingGemma 2's **figure-level** retrieval quality: the model card states unified multimodal retrieval, but
  *no benchmark on diagram crops* was fetched. Adopting it for crops is a **measured experiment** (T-404), not a
  proven win.
- Whether pdf figure objects in our 1,531 books are extractable at usable resolution for the **scanned** subset
  (needs page-region rendering at 200–300 DPI; unmeasured).

## 7. Receipts

`governance/evidence/FIGURE_REFERENCE_AUDIT_20261115.json` · `FIGURE_AND_SCOPE_20261115.md` ·
`t391_q3_classification_draft_20261115.csv` · fetched: arxiv 2407.01449, 2502.14786; HF
google/embeddinggemma-2, google/embeddinggemma-300m, vidore/colqwen2-v1.0,
Alibaba-NLP/gme-Qwen2-VL-7B-Instruct, jinaai/jina-clip-v2; doc.anytype.io files-and-media.
