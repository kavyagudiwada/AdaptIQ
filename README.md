# AdaptIQ — Personalised AI Tutor

> **One Learner. One Adaptive Path. One Voice Away from Learning.**

**Sarvam AI Year-End Hackathon 2026** · Track: **Resolution 04 – Learn a New Skill**

A personalised tutoring product that adapts to **each learner** instead of serving
one generic path — now powered by **Sarvam AI** across three products:
**Sarvam chat (`sarvam-105b`)** for context-aware multi-turn tutoring,
**Mayura (`mayura:v1`)** for multilingual explanations in 11 Indian languages, and
**Bulbul** for text-to-speech ("Listen").

A learner answers five diagnostic questions, and that single measurement changes
the roadmap they get, the depth of every AI explanation, and the difficulty of
every practice question.

Live demo flow: **profile → assessment → personalised roadmap → AI tutor →
adaptive quiz → progress dashboard**.

> 🌍 **Live (previous deployment):**
> **[https://adaptiq-fh88.onrender.com](https://adaptiq-fh88.onrender.com)** —
> SPA + API + Postgres on one URL (free Render tier, may take ~10 s to wake
> after being idle).
>
> **Note:** that public Render URL serves the last deployed `main` branch, which
> predates the Sarvam integration described here. The Sarvam work is in this
> working tree; run it locally with `SARVAM_API_KEY` or redeploy on Render with
> `SARVAM_API_KEY` set to try the Sarvam tutor, Mayura languages and Bulbul voice.

---

## 💡 Project overview

AdaptIQ is a "one student ≠ one syllabus" tutoring app. Instead of showing
everyone the same content, it builds a profile, measures the learner, and lets
that measurement drive everything downstream:

| Stage | Personalisation signal | What changes |
| --- | --- | --- |
| Profile | Level, goal, weekly hours, target weeks | Calibrates pacing and framing |
| Assessment | Per-subtopic accuracy | Estimated level, strong/weak topics |
| Roadmap | Level + weak topics + goal + hours | Week order, difficulty, practice targets, notes |
| AI Tutor | Level, goal, study budget, assessment score, strong/weak topics, recent quiz scores & diagnosed misconceptions, roadmap week/completed weeks, prior tutor sessions (last 6 loaded from PostgreSQL; last 10 messages sent to Sarvam) | Explanation depth, analogy vs mathematics, worked example, gentle correction of real misconceptions, follow-up question, delivery language |
| Adaptive Quiz | Latest score on the topic | Next question-set difficulty |
| Progress | All of the above (including saved tutor sessions) | Mastery per topic, score trend, recommended next topic |

The adaptation rule is deliberately transparent rather than a black box:

| Score | Next difficulty |
| --- | --- |
| `< 50%` | Easy |
| `50% – 74%` | Medium |
| `>= 75%` | Hard |

A score of 100% on an easy set therefore moves a learner straight to hard. The UI
shows these thresholds on the landing page, the quiz page and the score-trend
chart, so the logic is visible to anyone using it.

### Feature highlights

- **Sarvam-powered AI tutor (`sarvam-105b`)** — explanations are grounded in real
  PostgreSQL learner evidence (level, goal, study hours, assessment score, weak
  and strong topics, quiz misconceptions, roadmap position/completed weeks and
  prior conversation turns), with multi-part questions answered part by part.
- **11 Indian languages, end to end** — learners pick a language, ask in native
  script or English, get the explanation in that language via **Mayura**
  (`mayura:v1`) with English technical keywords, code and LaTeX preserved, and
  hear it spoken by **Bulbul**. (Sarvam Speech-to-Text is **not** used or claimed;
  input is typed text.)
- **Listen with Bulbul — play/stop and audio reuse** — every explanation card and
  saved History card has a **Listen** button with loading, play/stop, replay and
  error + Retry states, backed by a three-layer audio cache so repeated clicks do
  not re-synthesize.
- **Sarvam gateway + failover for non-tutor agents** — assessment, roadmap, quiz
  generation and quiz-misconception diagnosis run through the shared JSON LLM
  gateway, which supports `AI_PROVIDER=sarvam` directly and automatically fails
  over from a failing Gemini/OpenAI key to `sarvam-105b` when `SARVAM_API_KEY` is
  set. Curated offline banks remain the last-resort fallback, always labelled
  honestly (`ai_mode="offline"`).
- **Honest fallback, never fake "live" badges** — if Sarvam is unreachable, out
  of credits, or returns non-conforming output, the UI shows an explicit amber
  warning and `ai_mode="offline"` with **no `Sarvam` model badge**. If Mayura
  translation fails or drifts into the wrong script, the app returns English with
  `language="en-IN"` and a warning rather than passing off another language as
  the requested one.
- **Assessment → roadmap → tutor → quiz** is one continuous adaptive loop, not a
  set of disconnected pages.
- **Server-side grading** — answer keys live in the backend; the client only
  submits selected indices, so nothing can be cheated from the browser.
- **Real accounts** — email/password (bcrypt + JWT) **or** optional Google
  sign-in, with progress stored per learner and restored on the next sign-in.
- **Live progress tracking** — mastery per topic, quiz score trend, calibration
  vs. self-rated confidence, tutor-session counts, and a weekly roadmap check-off.

### Screenshots

#### Multilingual tutor, Mayura delivery and Bulbul Listen (new)

| 11-language selector with Tamil starters & Mayura/Bulbul helper | Live Tamil explanation (`mayura:v1`) in History with `AI` + `தமிழ்` badges |
| --- | --- |
| <img src="docs/screenshots/tutor-mayura-selector.png" width="600" alt="AI Tutor page with Tamil (ta-IN) selected in the Learning language dropdown, Tamil starter questions, localized placeholder and Mayura/Bulbul helper text" /> | <img src="docs/screenshots/tutor-mayura-multilingual.png" width="600" alt="Past explanations showing a live Tamil session expanded with AI and Tamil language badges, Listen button with Bulbul voice label, and Tamil explanation preserving English technical terms like Cross-validation" /> |

| Listen playing state (Bulbul voice) | Honest Listen error + Retry state (live HTTP 402 when credits ran out) |
| --- | --- |
| <img src="docs/screenshots/tutor-listen-playing.png" width="600" alt="ListenButton in its playing state showing Stop button, Playing in English indicator and aria-pressed=true" /> | <img src="docs/screenshots/tutor-listen-error-retry.png" width="600" alt="Real Tutor page showing the red Listen error alert 'Sarvam account has insufficient credits for this request.' with a Retry button on the Tamil History card" /> |

*Exact provenance of these four captures (all unedited browser PNGs, no network mocks):*

- **`tutor-mayura-selector.png`** — real `/tutor` page (React + FastAPI + PostgreSQL)
  with `ta-IN` selected: 11 language options with native names, localized Tamil
  starter chips, Tamil/English placeholder, and helper text explaining Mayura
  delivery and Bulbul voice.
- **`tutor-mayura-multilingual.png`** — real `/tutor` "Past explanations (14)" list
  with the live Tamil session (`ta-IN`, generated by `sarvam-105b` + `mayura:v1`)
  expanded: `AI` and `தமிழ்` badges, 655 Tamil-block characters in the explanation,
  `Cross-validation` preserved in Latin script, and `Listen · Bulbul voice · தமிழ்`.
- **`tutor-listen-playing.png`** — `ListenButton` in its genuine playing state
  (`Preparing voice…` → `Stop` + `Playing in English`, `aria-pressed="true"`)
  after a trusted click fetched a **real Bulbul WAV** (`bulbul:v4-flash`,
  `aparna_en_edtech`, 104.02 s) from the backend's warm audio cache. To capture
  playback *while* audio was playing without Sarvam credits, this single capture
  rendered `ListenButton` in a **temporary Vite component harness** that hit the
  real backend and was deleted immediately afterwards; all other captures are on
  `/tutor` itself. Independently on `/tutor`, an `<audio>` element fed by the same
  cached Bulbul response advanced `currentTime` from `0` to `1.28` s over 1.5 s
  (`paused=false` during playback, `true` after pause).
- **`tutor-listen-error-retry.png`** — real `/tutor` page on the Tamil History card
  after clicking **Listen** for uncached text: Bulbul returned HTTP `402` and the
  UI rendered `"Sarvam account has insufficient credits for this request."` with a
  working **Retry** button (clicking Retry cleared the alert into loading, fired a
  second real POST that also got 402, and re-rendered the error).

#### Original product screenshots

| Landing page |
| --- |
| <img src="docs/screenshots/landing.png" width="600" alt="AdaptIQ landing page introducing the personalised AI tutor" /> |

| Full progress & analysis (mastery, trend, calibration, strengths, roadmap check-off) |
| --- |
| <img src="docs/screenshots/progress.png" width="600" alt="Full progress dashboard: overall score, quiz trend with calibration, topic mastery, strengths and roadmap progress" /> |

| Dashboard at a glance | Personalised roadmap |
| --- | --- |
| <img src="docs/screenshots/dashboard.png" width="600" alt="Progress dashboard with animated mastery bars, quiz score trend and calibration badge" /> | <img src="docs/screenshots/roadmap.png" width="600" alt="Personally generated week-by-week learning roadmap" /> |

| Adaptive assessment | AI tutor |
| --- | --- |
| <img src="docs/screenshots/assessment.png" width="600" alt="Five-question diagnostic assessment" /> | <img src="docs/screenshots/tutor.png" width="600" alt="Level-aware AI tutor chat" /> |

| Ask the tutor: KNN explanation (with rendered maths) |
| --- |
| <img src="docs/screenshots/tutor-knn.png" width="600" alt="AI tutor explaining KNN with a worked example and rendered LaTeX formulas" /> |

| Learner profile | Sign in |
| --- | --- |
| <img src="docs/screenshots/profile.png" width="600" alt="Learner profile form with level and goal" /> | <img src="docs/screenshots/login.png" width="600" alt="Sign-in page with email/password and Google option" /> |

| Create an account |
| --- |
| <img src="docs/screenshots/signup.png" width="600" alt="Sign-up page for a new account" /> |

---

## 🛠️ Technologies used

| Layer | Technology |
| --- | --- |
| Frontend | React 19 · TypeScript · Vite 8 · Tailwind CSS 4 · KaTeX (math rendering) |
| Charts | Recharts |
| UI primitives | Radix UI, lucide-react, class-variance-authority |
| Backend | FastAPI (Python 3.11+) · Pydantic 2 · Uvicorn |
| Database | PostgreSQL with **asyncpg** |
| ORM / migrations | SQLAlchemy 2.0 · Alembic |
| AI — tutor, speech, translation | **Sarvam AI** official Python SDK `sarvamai==0.1.52` (`AsyncSarvamAI`): `sarvam-105b` chat (`completions_v2`), `mayura:v1` translation, Bulbul TTS (`bulbul:v4-flash` / `bulbul:v3`) |
| AI — non-tutor JSON gateway | `sarvam-105b` (`AI_PROVIDER=sarvam`), or Google **Gemini** (`google-genai`) / OpenAI with **automatic failover to Sarvam** when `SARVAM_API_KEY` is set |
| Auth | bcrypt · PyJWT (HS256), OAuth 2.0 Google sign-in |

---

## 🎙️ Sarvam AI integration

All Sarvam calls run **on the backend only** using the official `sarvamai==0.1.52`
async SDK (`AsyncSarvamAI`). `SARVAM_API_KEY` is read from the environment or
`backend/.env` (never from `VITE_*`, never logged, never returned to the browser).

### Products, parameters and hard limits

| Product | Model & SDK method | Parameters used | Hard limits & how AdaptIQ handles them |
| --- | --- | --- | --- |
| **Sarvam chat** (AI tutor + JSON gateway) | `sarvam-105b` (default, configurable via `SARVAM_MODEL`) · `client.chat.completions_v2` (`POST /v2/chat/completions`) | `reasoning_effort="none"` (only sent for `sarvam-105b`), `response_format={"type": "json_object"}`, `temperature=0.4`, `top_p=0.95`, `stream=False`; `max_tokens=3500` for tutor replies and `6000` for non-tutor gateway JSON | `sarvam-m` and `sarvam-30b` are **retired** and rejected by Sarvam's API — keep `SARVAM_MODEL=sarvam-105b` (or `sarvam-105b-conversations`). Returns JSON with `explanation`, `example`, `key_points`, `common_mistakes`, `follow_up_question`; validated before display. |
| **Bulbul TTS** ("Listen") | `bulbul:v4-flash` on 9 languages; `bulbul:v3` with speaker `shubh` on `ml-IN` and `od-IN` · `client.text_to_speech.convert` (`POST /text-to-speech`) | `output_audio_codec="wav"`, `speech_sample_rate=22050`, mono 16-bit PCM, `pace` (default `1.0`, allowed `0.5–2.0`), `enable_preprocessing=True`, `enable_cached_responses=True` | **Hard limit 2,500 characters/request** → cleaned speech is split on sentence boundaries into chunks of **≤2,400 chars**, each synthesized separately, then merged into a single valid RIFF/WAVE file with **0.15 s of silence** between chunks (`merge_wav_segments`). |
| **Mayura translation** | `mayura:v1` (default, via `SARVAM_TRANSLATE_MODEL`) · `client.text.translate` (`POST /text/translate`) | `mode="code-mixed"` when model is `mayura:v1` and source is `en-IN` (and target differs); `source_language_code="auto"` for translating non-English learner questions into English; `numerals_format="international"`; `output_script` **omitted** so English keywords stay in Latin script | **Hard limit 1,000 characters/request** → split on paragraph/sentence boundaries into chunks of **≤900 chars** (`MAYURA_SAFE_LIMIT`), translated concurrently with a bounded `asyncio.Semaphore(4)` and merged preserving paragraph layout. Chunk translations cached in a 512-entry in-memory LRU. |

#### How multilingual tutoring works (`/tutor` flow)

1. **Learner picks a language** in the UI dropdown (11 supported codes, persisted in
   `tutor_sessions.language` so History and Listen stay consistent).
2. **Learner asks in native script or English.** If the question contains non-ASCII
   characters, `normalize_question_to_english` calls Mayura with
   `source_language_code="auto"` (standard mode) to translate it to English for
   precise reasoning (non-fatal: if that call fails, Sarvam receives the original
   question directly; when translation succeeds and differs from the original,
   the learner's original wording is also included alongside the English version).
3. **`sarvam-105b` generates the explanation in English JSON** with rich learner
   context and explicit instructions to keep technical keywords, method names and
   variable names in standard English, put code only in short fenced blocks
   (`<=20` lines), write formulas in `$...$` / `$$...$$`, and address **every part**
   of multi-part questions.
4. **Mayura translates all seven user-facing fields** (`explanation`, `example`,
   `personalized_note`, `follow_up_question`, `key_points`, `common_mistakes`) into
   the target language, protecting technical content before translation:
   - Fenced code blocks → `[[CB0]]`, LaTeX math → `[[MATH0]]`, inline code →
     `[[IC0]]` (also un-backticked dotted calls/paths such as
     `model.fit(X_train, y_train)` and bare calls such as `np.mean(x)`, so Mayura
     never splits `model.fit` into `model-এ ...।fit(...)`), and a curated ML/CS glossary (~200 terms such as
     `cross-validation`, `L2 regularization`, `NumPy`, `scikit-learn`) plus
     `snake_case` / `camelCase` / `PascalCase` identifiers and acronyms → `[[KW0]]`.
   - After translation, markers are restored to the exact original spans. When an
     Indic suffix immediately follows a marker (e.g. Tamil case endings on
     `cross-validation`), restoration inserts a **hyphen** after `KW` keywords
     (`cross-validation-ஐ`) and a **space** after `IC`/`MATH` so suffixes never fuse
     into code identifiers. If a code/math/inline marker is missing from the model
     output, the original block is re-appended rather than silently dropped.
   - **English-only LLM output contract**: the tutor prompt instructs
     `sarvam-105b` to write every JSON field value in English even when the
     learner's delivery language is Bengali/Tamil/etc. or prior chat turns are in
     another script (so Mayura always receives real English for `source="en-IN"`).
   - **Script-fidelity guard** (`_is_script_faithful`): `code-mixed` occasionally
     drifts into Hindi/Devanagari on non-Devanagari targets (observed live on
     `bn-IN`, both as full paragraphs and as short embedded Hindi clauses such as
     `तब मदद करता है`). For each chunk, the guard counts alphabetic characters
     (`ch.isalpha()`) in the target Unicode letter block vs. other supported Indic
     scripts and rejects non-empty text where `other_indic >= 8` or
     `other_indic >= 4 and other_indic * 5 > target_letters`, or
     `target_letters < min_letters` (per-chunk `min_letters` is `1`). Drifting
     chunks are retried once with standard mode (`mode=None`). If the LLM still
     emits Indic prose (more Indic than Latin letters), `translate_markdown` uses
     `source="auto"` with `mode=None` rather than labelling Indic input as English
     for `code-mixed`; fields already written cleanly in the target script
     (`other_indic == 0`, `>=25` target letters) are returned without re-translation.
     After merging and marker restoration, `min_letters` is `5` when the source had
     `>=40` letters (else `1`); if the result still fails, a
     `SarvamServiceError(status_code=422)` is raised.
   - If Mayura fails (network, 402, script-guard 422, etc.), `tutor_service` catches
     it and returns `language="en-IN"` plus an explicit `warning` telling the learner
     the translation failed and English is shown. `ListenButton` always reads aloud
     in `response.language` (the language actually on screen).
5. **Bulbul speaks what is on screen** via `POST /api/tutor/speech`:
   - `clean_for_speech` removes fenced code blocks and raw URLs, turns inline code
     identifiers into spoken words (`model.fit` → "model fit"), converts common
     LaTeX (`\frac{a}{b}` → "a over b", `\sqrt{x}` → "square root of x", Greek
     letters, `^2` → "squared") into speech, replaces very long display equations
     (`>90` chars) with "the equation shown on screen", strips Markdown bullets and
     emphasis, and ensures clean sentence-ending punctuation.
   - `build_speech_text` combines `explanation`, a non-duplicate `example` (first
     1,800 characters of raw example), and `follow_up_question` (or uses `text`
     directly if supplied). If nothing speakable remains (for example code-only
     input), the service raises **HTTP 422** with
     `"There is no speakable explanation text to read aloud."`
   - **Voice/model fallback:** if Bulbul rejects a model/speaker pair with HTTP
     `400`, `404` or `422`, the backend retries once with a known-good pair — the
     verified default for that language, or `bulbul:v3` / `shubh` if the default
     model itself was rejected. Credit (`402`), auth (`401`/`403`), rate-limit
     (`429`) and server errors are **never** masked by voice-retry loops.

#### Three-layer Listen audio reuse ("never synthesize twice for the same text")

1. **Browser cache (`ListenButton.tsx`)** — a 32-entry `Blob` cache keyed by
   `(language, explanation, example, followUpQuestion)` plus an in-flight promise
   map so duplicate concurrent clicks share one request. After pressing **Stop**,
   clicking **Listen** again replays the already-loaded `<audio>` element locally
   with **zero network requests**.
2. **Server LRU cache (`speech_service.py`)** — a 32-entry in-memory cache
   (`_AUDIO_CACHE`) keyed by SHA-256 of `(clean_text, language, model, speaker,
   pace)` is checked **before** calling Bulbul. Cache hits return HTTP `200` with
   `cached: true` in ~0.06–0.18 s **even when the Sarvam account has zero credits**.
   (The cache lives in the API process memory and resets on server restart.)
3. **Sarvam server-side caching** — `enable_cached_responses=True` is passed to
   Bulbul on every synthesis call.

> **Payload note:** a live message card (`TutorMessageCard`) sends `explanation`,
> `example` and `follow_up_question` to `/speech`. A History card
> (`TutorHistoryCard`, populated from `/api/tutor/{id}/history`) sends `explanation`
> and `example` without `follow_up_question` because the history list schema omits
> `follow_up_question`. Their spoken text and cache keys therefore differ slightly.
> Audio is returned as a complete base64 WAV (`mime_type: "audio/wav"`), not a
> streaming WebSocket.

#### Retries, timeouts and safe errors

- Per-request timeout is `SARVAM_TIMEOUT_SECONDS` (default `60` s; HTTP routes and
  frontend calls allow more headroom where several steps run in sequence).
- The `sarvamai` SDK client rejects a `max_retries` constructor kwarg, so retries
  are implemented manually in `sarvam_client.py` with exponential backoff and
  jitter: `SARVAM_MAX_RETRIES` (default `2`, i.e. up to **3 total attempts**) on
  HTTP `408`, `409`, `429`, `5xx`, timeouts and transient network errors. HTTP
  `400`, `401`, `402`, `403`, `404`, `422` are not retried blindly.
- `_safe_api_message` maps SDK `ApiError`s to short, user-safe strings. For
  `400`/`422` it reads only the structured `exc.body` (`message`/`error`/`detail`)
  and never `str(exc)` (which can contain raw HTTP headers such as
  `api-subscription-key`), and scrubs header strings before returning.
- `POST /api/tutor/speech` maps `SarvamServiceError` statuses (`400`, `401`, `402`,
  `403`, `404`, `422`, `429`) straight through to HTTP with `{"detail": msg}`, maps
  timeouts to `504` and other upstream failures to `502`.

---

## 🌐 Supported languages & live verification results

All 11 languages below were tested **live** against Sarvam on `2026-12-29` through
the FastAPI backend (PostgreSQL persistence enabled). The table separates
`/api/tutor/explain` text delivery from Bulbul speech synthesis of the resulting
session text, and reports what actually happened.

- **Native-block chars** = number of codepoints in `explanation` falling inside
  that language's Unicode block (excludes Latin keywords, digits, spaces).
- Every passing `/explain` run had `ai_mode="live"`, `model_used="sarvam-105b"`,
  `translation_model="mayura:v1"` (`null` for English), preserved English technical
  keywords (`cross-validation`, `overfitting`, `L2`/`regularization`, `NumPy`),
  **zero Indic characters inside code blocks** (`indic_in_code=0`), and **zero
  `[[TAG]]` marker leaks**. No `warning` was set on passing runs.

| Code | Language | Bulbul model | Bulbul speaker | Live `/explain` result (latency · native-block chars) | Live Bulbul TTS (speakable chars → duration · synth time) | Repeat TTS (cached) |
| --- | --- | --- | --- | --- | --- | --- |
| `en-IN` | English | `bulbul:v4-flash` | `aparna_en_edtech` | Native English (`translation_model=null`): Q1 **3.26 s**, follow-up Q2 **2.16 s**, Q3 **1.73 s** | 1,424 chars → **104.02 s** · 22.11 s | `cached=true` · 0.18 s |
| `hi-IN` | हिन्दी (Hindi) | `bulbul:v4-flash` | `aayan_hi_conversational` | Native Hindi question: **6.89 s · 229**; Hindi follow-up: **4.24 s · 276** (`cross-validation` kept) | 1,354 chars → **78.50 s** · 17.92 s | `cached=true` · 0.13 s |
| `bn-IN` | বাংলা (Bengali) | `bulbul:v4-flash` | `arnab_bn_conversation` | Bulk run: **5.5 s — failed** (drifted to Hindi/Devanagari, 0 Bengali chars). Post-guard `test_bn_guard.py` live run: **passed** on all 7 fields (see note 2) | 1,234 chars → **86.16 s** · 12.33 s (audio read pre-guard drifted text — see note 2) | `cached=true` · 0.08 s |
| `ta-IN` | தமிழ் (Tamil) | `bulbul:v4-flash` | `gokul_ta_narration` | **5.61 s · 432** | 1,329 chars → **88.72 s** · 13.85 s | `cached=true` · 0.15 s |
| `te-IN` | తెలుగు (Telugu) | `bulbul:v4-flash` | `kavitha_te_conversation` | **5.27 s · 254** | 991 chars → **73.76 s** · 7.32 s | `cached=true` · 0.06 s |
| `gu-IN` | ગુજરાતી (Gujarati) | `bulbul:v4-flash` | `bhavik_gu_conversation` | **3.31 s · 285** | 1,122 chars → **80.56 s** · 7.92 s | `cached=true` · 0.15 s |
| `kn-IN` | ಕನ್ನಡ (Kannada) | `bulbul:v4-flash` | `chaitra_kn_conversation` | **3.38 s · 381** | 1,112 chars → **80.48 s** · 14.75 s | `cached=true` · 0.14 s |
| `ml-IN` | മലയാളം (Malayalam) | `bulbul:v3` | `shubh` | **3.99 s · 465** | 1,456 chars → **88.15 s** · 15.00 s | `cached=true` · 0.15 s |
| `mr-IN` | मराठी (Marathi) | `bulbul:v4-flash` | `ishita_mr_conversational` | **3.86 s · 420** | 1,199 chars → **82.50 s** · 8.38 s | `cached=true` · 0.10 s |
| `pa-IN` | ਪੰਜਾਬੀ (Punjabi) | `bulbul:v4-flash` | `anand_pa_conversation` | **3.68 s · 422** | 1,199 chars → **76.42 s** · 6.38 s | `cached=true` · 0.13 s |
| `od-IN` | ଓଡ଼ିଆ (Odia) | `bulbul:v3` | `shubh` | **4.55 s · 557** | 1,572 chars → **112.39 s** · 19.48 s | `cached=true` · 0.15 s |

**Notes on the numbers (read before judging):**

1. **Bulbul TTS: 11/11 languages verified live.** Every language produced a valid
   RIFF/WAVE header, mono channel, 22,050 Hz sample rate, 16-bit samples, durations
   from **73.76 s to 112.39 s** (clean speech 991–1,572 chars, so each fit in one
   `<=2,400`-char chunk after cleaning). All 11 repeat requests returned HTTP `200`
   with `cached=true`, identical WAV bytes, and latencies of **0.06–0.18 s**.
   Nine languages succeeded with their `bulbul:v4-flash` persona speakers; `ml-IN`
   and `od-IN` are configured with `bulbul:v3` speaker `shubh`, which we verified
   live for those two languages.
2. **Bengali text vs. Bengali audio — honest distinction and later verification:**
   - In the bulk language run (before credits ran out), `bn-IN` explanation delivery
     returned **Hindi in Devanagari script** (`Cross-validation एक technique है जो
     overfitting...`, 0 Bengali characters) and failed our native-delivery check.
     That pre-guard text was saved in test database session `id=11`, and its Bulbul
     WAV (`arnab_bn_conversation`, `bulbul:v4-flash`, 86.16 s) proved the **Bengali
     TTS voice/model pair works live**, not that the pre-guard text was Bengali. We
     deliberately did **not** screenshot session 11 as Bengali.
   - After adding the first script-fidelity guard, `test_bn_guard.py` passed
     **live against Mayura before credits ran out** on all 7 fields in Bengali
     script with code/math/keywords preserved. Once credits hit 402, only unit
     tests (mocked `translate_text`) could exercise the `code-mixed` → `mode=None`
     retry and `422` persistent-drift branches until a funded key was supplied.
   - **Follow-up live verification on a replacement funded key (same day, ~17:05–17:12 IST,
     through `POST /api/tutor/explain` and `/api/tutor/speech` on local port `8000`)**
     caught and fixed three deeper root causes, then passed cleanly:
     (a) **Prompt contradiction** — context said `preferred explanation language:
     Bengali` while the system prompt said write English, so the LLM sometimes
     returned Bengali/Hindi-mixed fields and `personalized_note` stayed English,
     and re-sending Bengali text to Mayura labelled `source="en-IN"` `code-mixed`
     produced Bengali/Hindi hybrids; fixed by requiring English field values
     explicitly in both context and final instruction.
     (b) **Partial Hindi clause under old threshold** — `Regularization तब मदद करता है
     ...` had only 9 Devanagari consonants (below old `>=10` check); guard tightened
     (`other_indic >= 8` or `>=4` and `>20%`) and already-target-script skip now
     requires `other_indic == 0`.
     (c) **Un-backticked `model.fit` split** — LLM wrote `model.fit(X_train, y_train)`
     without backticks and Mayura broke `model` from `.fit`; fixed by protecting
     dotted/call expressions as `[[IC]]` spans.
     After these fixes, a **6-turn live multi-language switch stress test** on one
     learner (`en-IN` → `hi-IN` → `bn-IN` → `bn-IN` native → `ta-IN` native → `bn-IN`)
     passed every turn (`ai_mode="live"`, `sarvam-105b`, `mayura:v1`, latencies
     **2.97–6.55 s**): all three Bengali turns had **0 other-Indic letters in every
     field** (`explanation`, `example`, note, follow-up, key points, mistakes),
     preserved `model.fit(X_train, y_train)` verbatim when asked, `$R^2$` and
     `cross-validation` where asked, and had **0 marker leaks** and **0 guard
     retries/dropped-marker warnings in server logs**. Tamil Turn 5 also had
     `other_indic=0` (191 Tamil consonant letters). Bengali Bulbul TTS on genuine
     Bengali text over HTTP returned `200` (`bulbul:v4-flash` /
     `arnab_bn_conversation`, valid RIFF/WAV, 187,028 bytes for a 60-char sample),
     and Hindi TTS over HTTP returned valid mono 22,050 Hz 16-bit WAV (`cached=false`
     5.27 s → repeat `cached=true` 0.01 s, identical bytes). Temporary stress-test
     learner rows were deleted afterwards; the developer's own DB rows were not
     modified.
3. **Summary count:** in the original bulk/part scripts, 10/11 languages passed
   `/api/tutor/explain` over HTTP on the first pass (all except `bn-IN`); with the
   follow-up Bengali live HTTP runs above on a funded key, **all 11/11 languages now
   have verified native text delivery through `/api/tutor/explain` over HTTP**
   (English, Hindi, Tamil, Telugu, Gujarati, Kannada, Malayalam, Marathi, Punjabi,
   Odia from the original runs, and Bengali verified live over HTTP after the fixes
   above).
4. **Speech cleaning over live HTTP:** a Markdown/LaTeX/code-heavy input also
   synthesized live into a playable WAV in **5.47 s** (`chars=225` after cleaning).

---

## ✅ Testing notes & honest service limits

### Test environment (isolated from the developer's machine state)

Live tests ran against an **isolated temporary PostgreSQL 16.14** instance on
`127.0.0.1:5439`, a test FastAPI server on `127.0.0.1:8001`, and a test Vite server
on `127.0.0.1:5174` — leaving the developer's database on `5434` and processes on
ports `8000` and `5173` untouched. `backend/.env` and `frontend/.env` were **not
modified**. Alembic **upgrade → downgrade → re-upgrade** was verified on
PostgreSQL 16: **7 migrations total, head `d4e9b1c6a8f2`**.

### Two service-account limitations discovered during live testing

1. **`GEMINI_API_KEY` in local `backend/.env` is invalid (HTTP 401 `UNAUTHENTICATED`).**
   - Non-tutor agents (assessment, roadmap, quiz, misconception diagnosis) are on
     `AI_PROVIDER=gemini` locally, so Gemini was attempted first and returned 401.
   - Because `SARVAM_API_KEY` was set, `llm_service.py` **automatically failed over
     to `sarvam-105b`**, and every one of those features ran **live on Sarvam**
     before Sarvam credits ran out (all reported `ai_mode="live"`).
   - Once Sarvam also started returning 402, non-tutor agents fell back to curated
     offline content banks (`ai_mode="offline"` in the response).
2. **Sarvam wallet credits were exhausted mid-test at `2026-12-29 16:14:32` IST
   (HTTP 402 Payment Required).**
   - Trigger: multi-chunk TTS stress test with a 7,685-character input. Chunks 1
     and 2 returned HTTP 200 from Bulbul; **chunk 3 returned HTTP 402**
     `Sarvam account has insufficient credits for this request.`
   - `probe_credits.py` confirmed HTTP 402 on **all three Sarvam products** —
     `sarvam-105b` chat, `mayura:v1` translation, and Bulbul TTS — from that point
     onward.
   - Except for the explicitly labelled post-replenishment verification described
     in note 2 above (which used a replacement funded `SARVAM_API_KEY` later the
     same day), live results reported above completed **before** 16:14:32 IST
     (plus the `test_bn_guard.py` Bengali check, which also ran before exhaustion).
     The three 402-blocked E2E Part 2 items (full 7,685-char TTS `200` past chunk 2,
     and full `200` completion of both bogus-voice fallback paths) are still only
     unit-tested / partial-observed, not re-run as full multi-chunk live calls.

### Exact pass/fail results

| Suite | Result | Details |
| --- | --- | --- |
| **E2E Part 1 — core loop + English/Hindi tutor** (live HTTP on PG `5439`) | **43 / 43 passed** | Register (`201`, 1.01 s), login (`200`, 0.84 s), `/auth/me`, wrong-password `401`, profile (`201`), learner link (`200`); assessment generate **9.7 s `ai_mode=live`** (on `sarvam-105b` via Gemini-failover) and submit 8.59 s; roadmap generate **16.69 s `ai_mode=live`** and week complete; NumPy quiz generate **8.62 s `ai_mode=live`** and submit 8.93 s with 3 misconceptions; English tutor Q1 **3.26 s**, follow-up Q2 **2.16 s** (built on prior turn), misconception-targeted Q3 **1.73 s** (used the learner's real `arr[1, :2]` NumPy slicing gap), all `live` on `sarvam-105b`; Hindi native question **6.89 s** + follow-up **4.24 s** (`hi-IN`, `mayura:v1`, `cross-validation` kept, no marker leaks); history & progress counts matched (5 tutor sessions, 1 quiz attempt, completed week tracked). |
| **E2E Part 2 — multilingual, TTS & edge cases** (live HTTP on PG `5439`) | **45 / 49 passed** at run time; **1 of the 4 failures later fixed and verified live** | Passed: quiz generate (Model evaluation) **13.84 s `ai_mode=live`** and submit 8.25 s; quiz misconceptions live (**3** specific LLM misconceptions, `fallback_count=0`, `next_difficulty=easy`); 8/9 languages in loop (`ta`, `te`, `gu`, `kn`, `ml`, `mr`, `pa`, `od`) native delivery; **11/11 Bulbul TTS** WAV checks; **11/11** repeat-from-cache checks; `clean_for_speech` unit + HTTP checks; live markdown/LaTeX TTS WAV (5.47 s); `422` on `fr-FR` language code, on `{}` empty body, on code-only input (`"There is no speakable explanation text to read aloud."`), and on `/tutor/explain` with `de-DE`; history returned `200` with **11 distinct language codes** stored; progress returned `200` and reflected all **14** tutor sessions.<br><br>**The 4 failures at run time:** (1) `bn-IN` Hindi/Devanagari drift (5.5 s) → **fixed with the script guard and verified live in `test_bn_guard.py` before 402**; (2) multi-chunk TTS `200` on 7,685-char input → failed with **402** at chunk 3 (chunks 1–2 got 200); (3) bogus model+speaker full fallback `200` → initial 400 triggered fallback, fallback call got **402**; (4) bogus speaker on valid model full `200` → fallback call got **402**. Fallback retry triggers were observed in server logs, and all three paths were subsequently verified by unit tests. |
| **Non-tutor agents direct on Sarvam** | **All 4 agents passed (`mode="live"`)** | `assessment_agent`, `roadmap_agent`, `quiz_agent`, and `diagnosis_agent` also run through `llm_service` with `AI_PROVIDER`/`SARVAM_API_KEY` on `sarvam-105b` and were tested directly with `mode="live"`. A pre-existing prompt bug in `prompts.py` (`misconception_prompt` demanded `question_id` in JSON without including `question_id` in the prompt rows) was **found and fixed**, then verified over live HTTP (`fallback_count=0`, 3 specific misconceptions). |
| **Unit tests** (`unit_sarvam_tests.py` 14/14 + 4 additional translation-guard checks in `unit_translation_guard_extra.py` — **18 / 18 passed**) | **18 / 18 passed** | Extra checks: un-backticked `model.fit(X_train, y_train)` and `np.mean(errors)` protected and restored verbatim; adjacent code expression + glossary keywords round-trip identically; guard rejects partial Hindi contamination (both ~28-consonant clause and 9-consonant `तब मदद करता है` clause in Bengali) while pure Bengali + English keywords and pure Hindi still pass.<br><br>Original 14 details: `chunk_for_tts` sentence-boundary splitting (15,849 chars → 7 chunks, max 2,393), word-preserving rejoin, no-space fallback; `merge_wav_segments` RIFF sizes/0.15 s silence/ignoring `LIST` metadata chunks, and merging **two real Bulbul WAVs** (78.50 s + 104.02 s + 0.15 s pause → **182.67 s** valid mono 22,050 Hz WAV); multi-chunk `synthesize_speech` (4 chunks, max 2,351 chars) with repeat served from cache (**0 extra Bulbul calls**, identical bytes); HTTP 400 bogus model+speaker fallback to `bulbul:v4-flash`/`aparna_en_edtech`; bogus speaker on `ml-IN` fallback to `bulbul:v3`/`shubh`; **402 propagated immediately (1 attempt, not masked)**; script guard drift retry (`modes_seen == ["code-mixed", None]`, Bengali returned) and **422 on persistent drift**; `_protect_spans`/`_restore_spans` code/LaTeX preservation and `KW` hyphen suffix (`cross-validation-ஐ`); `_safe_api_message` strips `headers:` and credentials on 400/422. |
| **Build, lint, compile & migrations** | **All exit 0** | `npm run build` (`tsc -b && vite build`) exit 0; `npm run lint` exit 0; backend `python -m compileall -q app` exit 0; Alembic 7 migrations upgrade/downgrade/re-upgrade verified on PostgreSQL 16. |
| **Browser verification (Chromium, zero network mocks)** | **Passed** | On real `/tutor` (`5174` → `8001` → PG `5439`): 11 language options with native names; localized placeholders verified for `hi-IN`, `bn-IN`, `ml-IN`, `pa-IN`, `ta-IN`, `en-IN`; Tamil starter chips and Mayura/Bulbul helper update; canvas pixel signatures confirmed all 9 Indic scripts render **real glyphs** (distinct from missing-glyph tofu); `Past explanations (14)` loaded from PostgreSQL with `AI` and native-language badges; Tamil session 12 expanded with 655 Tamil-block chars and `Cross-validation`. Real History **Listen** click → live Bulbul 402 error + **Retry** → second real POST (`statuses [402, 402]`, alert cleared then returned). Real **Ask** submit during 402 → loading text `"Personalising an explanation with Sarvam for your level…"`, question bubble, honest amber warning (`Live Sarvam tutor is currently unavailable... Showing curated offline content...`), and **0 `Sarvam` badges** (verified via DOM query). `ListenButton` play/stop/replay with trusted clicks on cached real Bulbul WAVs: English `Preparing voice…` → `Stop` + `Playing in English` (`aria-pressed=true`) → Stop (`Listen`, `aria-pressed=false`) → replay with **0 new HTTP requests** (1 POST `200` total); Hindi `Playing in हिन्दी` → Stop (1 POST `200`); uncached text → loading → real 402 alert + Retry → real retry 402 alert. |

### What works right now if Sarvam credits are still at 402?

Being explicit so a demo judge or reviewer is never surprised:

- ✅ **Cached Bulbul audio still plays** (HTTP `200`, `cached=true`) as long as the
  API process's in-memory LRU still holds that WAV — cache lookup happens before
  Bulbul.
- ✅ **Previously translated sessions in PostgreSQL** still display in History
  with their native text and language badges.
- ⚠️ **Fresh uncached Listen requests** return HTTP `402` and show the red error
  banner with **Retry** (no fake audio is played).
- ⚠️ **Fresh `/tutor/explain` requests** fail over to curated offline tutor content
  with `ai_mode="offline"`, `model_used=null` and a visible amber warning. If
  target language is non-English, the service also attempts Mayura on that offline
  text; if Mayura is also 402, the response is delivered in English with
  `language="en-IN"` and both warnings combined in `warning`.
- ⚠️ **Fresh assessment / roadmap / quiz / misconception generation** tries the
  primary provider (`gemini` locally), then fails over to Sarvam, then uses
  curated offline banks (`ai_mode="offline"` per response) if both fail.
- To restore full live behavior, top up credits on the Sarvam account (or use a
  funded key) and restart the backend so the in-memory settings/clients reload.

---

## ⚙️ Setup & installation

### Prerequisites

Pick one:

- **Fastest (Docker only):** [Docker](https://www.docker.com/products/docker-desktop/)
  installed, then `docker compose up --build` (pass `SARVAM_API_KEY` to enable live
  Sarvam features).
- **Local (no Docker):** **Python 3.11+**, **Node.js 18+** (npm), and a local
  **PostgreSQL** instance (≥ 14). Then `run.bat` (Windows) or `./run.sh`
  (macOS/Linux) handles the rest.

### 1. Clone the repository

```bash
git clone https://github.com/kavyagudiwada/AdaptIQ.git
cd AdaptIQ
```

### 2. Create the database

```bash
createdb learnai            # or in psql:  CREATE DATABASE learnai;
```

Then apply the schema (**7 migrations, head `d4e9b1c6a8f2`**):

```bash
cd backend
python -m venv .venv
.\.venv\Scripts\activate    # Windows
source .venv/bin/activate   # macOS / Linux
pip install -r requirements.txt

copy .env.example .env      # Windows
cp .env.example .env        # macOS / Linux

alembic upgrade head
```

Migration `d4e9b1c6a8f2` (revising `c3d8a2f5b7e9`) adds `tutor_sessions.language`
(`VARCHAR(10)`, `NOT NULL`, `server_default='en-IN'`) so pre-existing tutor rows
backfill to English and new rows persist their delivery language.

Edit `backend/.env` to point at your database and add your API keys (never commit
a real `.env`):

```dotenv
DATABASE_URL=postgresql+asyncpg://postgres:YOUR_PASSWORD@localhost:5432/learnai

# --- Sarvam AI (tutor chat, Bulbul Listen, Mayura translation) ---
# Get a key at https://indus.sarvam.ai/key-management
SARVAM_API_KEY=your_sarvam_key_here
SARVAM_MODEL=sarvam-105b
SARVAM_TTS_MODEL=bulbul:v4-flash
SARVAM_TTS_SPEAKER=             # optional; blank = verified per-language default speaker
SARVAM_TRANSLATE_MODEL=mayura:v1
SARVAM_TIMEOUT_SECONDS=60
# SARVAM_MAX_RETRIES=2          # default 2 retries (up to 3 attempts) on 408/409/429/5xx/timeouts

# --- Non-tutor JSON gateway (assessment, roadmap, quiz, misconceptions) ---
# AI_PROVIDER accepts: gemini | openai | sarvam
# Set AI_PROVIDER=sarvam to run ALL non-tutor agents on Sarvam directly (uses SARVAM_API_KEY).
# Leave AI_PROVIDER=gemini with a valid GEMINI_API_KEY to use Gemini first; if Gemini fails
# (or its key is missing) and SARVAM_API_KEY is set, calls automatically fail over to Sarvam.
AI_PROVIDER=sarvam
AI_API_KEY=
AI_MODEL=gemini-2.5-flash
GEMINI_API_KEY=                 # optional if using Sarvam or AI_PROVIDER=sarvam

FRONTEND_URL=http://localhost:5173
JWT_SECRET=                     # optional in dev; an ephemeral one is generated at startup
```

Key behavior summary:
- Setting `SARVAM_API_KEY` alone turns on the **Sarvam tutor (`sarvam-105b`)**,
  **Bulbul Listen** and **Mayura multilingual delivery**, and enables **automatic
  Sarvam failover** for non-tutor agents.
- Setting `AI_PROVIDER=sarvam` (plus `SARVAM_API_KEY`) also routes assessment,
  roadmap, quiz and misconception generation directly to `sarvam-105b` instead of
  trying Gemini first.
- Leaving all AI keys blank runs the full product on curated offline content banks.

> `JWT_SECRET` ships empty by design. In development an ephemeral signing key is
> generated at startup (sessions reset on restart); for production, generate one
> with `python -c "import secrets; print(secrets.token_urlsafe(48))"`.

### 3. Set up the frontend

```bash
cd ../frontend
npm install

copy .env.example .env      # Windows
cp .env.example .env        # macOS / Linux
```

Confirm `frontend/.env` points at the backend:

```dotenv
VITE_API_URL=http://localhost:8000
```

`SARVAM_API_KEY` belongs **only** in `backend/.env` — never in `frontend/.env` and
never prefixed with `VITE_`.

---

## 🚀 How to run the project

There are three ways to run it — pick whichever fits the machine:

### Option A — Docker (one command, recommended for demos)

Needs only [Docker](https://www.docker.com/products/docker-desktop/):

```bash
docker compose up --build
```

This starts PostgreSQL 16, runs the migrations (`alembic upgrade head`), and
launches both servers. Open <http://localhost:5173>. Nothing else needs installing.

- **Sarvam tutor + Bulbul Listen + Mayura languages + Sarvam failover for other agents:**
  `SARVAM_API_KEY=your_sarvam_key docker compose up --build`
- **All non-tutor agents on Sarvam directly as well:**
  `AI_PROVIDER=sarvam SARVAM_API_KEY=your_sarvam_key docker compose up --build`
  (`docker-compose.yml` passes `AI_PROVIDER: ${AI_PROVIDER:-gemini}`, `SARVAM_API_KEY`
  and `SARVAM_MODEL` through to the API container. Defaults for TTS/translation
  models come from `config.py`: `bulbul:v4-flash` and `mayura:v1`.)
- Live Gemini answers (optional): `AI_API_KEY=your_key docker compose up --build`
- Stop: `Ctrl+C`, then `docker compose down`
- Reset all data: `docker compose down -v`
- The PostgreSQL port is mapped to **5433** on the host so it won't clash with a
  local install.

### Option B — one-command scripts (needs Python + Node + local PostgreSQL)

From the repo root, double-click / run the helper script. It creates the venv,
installs dependencies, creates the `learnai` database if missing, applies
migrations and starts both servers:

```bash
# Windows
run.bat

# macOS / Linux
./run.sh
```

Then open <http://localhost:5173>.

### Option C — manual (terminal by terminal)

Prerequisites: a running PostgreSQL instance and `DATABASE_URL` pointing at it
in `backend/.env` (see [Setup](#⚙️-setup--installation) above).

With two terminals:

**Terminal 1 — backend**

```bash
cd backend
# with the .venv activated
python -m uvicorn app.main:app --reload --port 8000
```

Verify it is up: <http://localhost:8000/api/health>

```json
{
  "status": "ok",
  "database": "connected",
  "ai_provider": "sarvam",
  "ai_mode": "live",
  "version": "1.0.0",
  "sarvam_configured": true,
  "sarvam_model": "sarvam-105b",
  "tutor_provider": "sarvam"
}
```

Health fields explained:
- `database` — live check against PostgreSQL (`"connected"` or `"disconnected"`,
  `status` becomes `"degraded"` if disconnected).
- `sarvam_configured` — whether `SARVAM_API_KEY` is non-empty.
- `sarvam_model` — configured chat model (`null` when Sarvam is not configured).
- `tutor_provider` — `"sarvam"` when `SARVAM_API_KEY` is set or `AI_PROVIDER=sarvam`,
  otherwise the primary provider if `ai_mode` is `"live"`, else `"offline"`.
- `ai_mode` — reflects whether a key is **configured** for `AI_PROVIDER`
  (`settings.ai_mode` = `resolved_api_key` presence). It is **not** a live ping:
  an expired `GEMINI_API_KEY` or an out-of-credit `SARVAM_API_KEY` can still show
  `ai_mode: "live"` here while individual responses fall back (`ai_mode: "offline"`
  per response — see [AI mode: live vs offline](#ai-mode-live-vs-offline)).

**Terminal 2 — frontend**

```bash
cd frontend
npm run dev
```

Open <http://localhost:5173>.

### Deploying on Render (or any single-URL host)

The root `Dockerfile` builds the React app (`npm run build`), copies `frontend/dist`
into the Python image, sets `FRONTEND_DIR=/app/web`, runs `alembic upgrade head`
and starts uvicorn on `${PORT:-8000}` — one URL serves both the SPA and `/api/*`.
`render.yaml` (Blueprint) provisions the web service and managed PostgreSQL.

1. Push the code to your fork/branch and create a Render Blueprint (or Docker web
   service) connected to it. `config.py` automatically normalises Render's
   `postgres://...` connection string to `postgresql+asyncpg://...`.
2. In the Render dashboard → **Environment**, add:
   - `SARVAM_API_KEY` = your Sarvam subscription key (**secret**, mark sensitive).
   - Optional: `AI_PROVIDER` = `sarvam` (otherwise defaults to `gemini` with
     automatic failover to Sarvam when Gemini fails).
   - Optional: `GEMINI_API_KEY` (only if you want Gemini tried first for
     non-tutor agents), `GOOGLE_CLIENT_ID` + `GOOGLE_CLIENT_SECRET`.
   - `JWT_SECRET` is generated automatically by `render.yaml` (`generateValue: true`).
3. Deploy and verify `<your-url>/api/health` shows `sarvam_configured: true` and
   `tutor_provider: "sarvam"`. Ensure the Sarvam wallet has credits before demoing.

### Suggested 2-minute demo for judges

> Make sure `SARVAM_API_KEY` is set in `backend/.env` with sufficient wallet credits,
> and either `AI_PROVIDER=sarvam` or a working `GEMINI_API_KEY` is configured for
> non-tutor agents. Watch `ai_mode` and the `Sarvam` badge on each response.

1. Create an **account** (or sign in with Google if configured).
2. Fill in the **Profile** → **Save & take assessment**.
3. Answer the five-question **assessment** — you'll get an estimated level and
   strong/weak topics.
4. **Generate the roadmap** — a week-by-week plan sized to your hours and level.
5. **AI Tutor with Sarvam context & multilingual voice** (`/tutor`):
   - Pick one of your **weak topics** and keep **English (`en-IN`)** first. Ask a
     two-part question such as *"Why do I mix up integer indexing and slicing in
     NumPy, and how do I avoid it in an interview?"* Note the `Sarvam` badge,
     beginner-appropriate analogy, `arr[1, :2]`-style concrete example, and both
     parts answered.
   - Click **Listen** → button shows `Preparing voice…`, then `Stop` + `Playing in
     English`. Press **Stop**, then **Listen** again: it replays immediately from
     cache with no new synthesis.
   - Switch **Learning language** to **தமிழ் · Tamil** (or **हिन्दी · Hindi**), then
     type a question **in that script or in English** (e.g. *"overfitting-ஐ
     cross-validation எப்படி குறைக்கும்?"*). The answer arrives in Tamil with
     `Cross-validation`, code and LaTeX preserved, `translation_model="mayura:v1"`,
     and **Listen** speaks it in Tamil (`Bulbul voice · தமிழ்`).
   - Ask a short **follow-up** (*"Why?"* / native equivalent): the tutor uses the
     last turns from `tutor_sessions` rather than starting from scratch.
   - Open **Past explanations** below: each saved explanation keeps its language
     badge (`தமிழ்`, `हिन्दी`, etc.) and its own Listen button.
6. Take an **adaptive quiz** — score well and the next set gets harder; wrong
   answers produce specific LLM misconceptions that feed back into the next tutor
   explanation.
7. Open the **Dashboard** to see mastery per topic, the score trend, calibration,
   and the roadmap check-off.

**What to expect if Sarvam credits run out during a demo:**
- Uncached **Listen** clicks show a clear error + **Retry** (HTTP 402 message);
  already-synthesized audio cached on the server/browser still plays.
- New **Ask** submissions show an amber banner explaining live Sarvam is
  unavailable and curated offline content is shown, with **no `Sarvam` badge**.
- Non-tutor generators fall back to curated content (`ai_mode: "offline"` badges).

### Other useful commands

| Task | Command |
| --- | --- |
| Production build (type-check + bundle) | `cd frontend && npm run build` |
| Lint the frontend | `cd frontend && npm run lint` |
| Backend syntax/compile check | `cd backend && python -m compileall -q app` |
| Apply / roll back migrations | `cd backend && alembic upgrade head` / `alembic downgrade -1` |
| Regenerate a migration after model edits | `cd backend && alembic revision --autogenerate -m "..."` |
| Interactive API docs | <http://localhost:8000/docs> |

---

## 🔐 Authentication

Accounts are separate from learner profiles — an account can be created before a
learner exists, and is linked to the learner on first profile save, so progress
comes back on the next sign-in. Sign-up creates the account and lands on
`/profile`; sign-in adopts the linked learner and lands on the dashboard.

- **Email / password** — bcrypt-hashed (cost 12), HS256 JWTs in `localStorage`
  (`learnai.auth.session`), mirrored onto the shared axios client.
- **Google (optional)** — OAuth 2.0 with a one-time exchange code. Enable it by
  adding these two keys to `backend/.env` (the redirect URI to register in
  Google Cloud Console is `http://localhost:8000/api/auth/google/callback`):

  ```dotenv
  GOOGLE_CLIENT_ID=your-client-id.apps.googleusercontent.com
  GOOGLE_CLIENT_SECRET=your-client-secret
  ```

### Auth endpoints

| Method | Path | Notes |
| --- | --- | --- |
| `POST` | `/api/auth/register` | `201` + JWT. `409` if the email is taken |
| `POST` | `/api/auth/login` | JWT; identical `401` for wrong password / unknown email |
| `GET` | `/api/auth/me` | Account behind the bearer token |
| `POST` | `/api/auth/me/learner` | Link a learner so progress returns next sign-in |
| `GET` | `/api/auth/google/status` | Whether Google sign-in is configured |
| `GET` | `/api/auth/google/start` | Redirect to Google consent |
| `POST` | `/api/auth/google/exchange` | One-time code → JWT (frontend exchanges after callback) |

Learning routes stay open to anonymous users, so auth never blocks a demo.

---

## 📡 API reference

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Status, database connectivity, provider, `ai_mode`, `sarvam_configured`, `sarvam_model`, `tutor_provider` |
| `POST` | `/api/learner/profile` | Create a learner profile |
| `GET` | `/api/learner/{learner_id}` | Fetch a profile |
| `POST` | `/api/assessment/generate` | Generate the 5-question diagnostic paper |
| `POST` | `/api/assessment/submit` | Grade, analyse, estimate level, update progress |
| `POST` | `/api/roadmap/generate` | Build a personalised week-by-week roadmap |
| `GET` | `/api/roadmap/{learner_id}` | Fetch the latest roadmap |
| `GET` | `/api/roadmap/{learner_id}/adaptation` | Why the roadmap targets the current level |
| `POST` | `/api/roadmap/{learner_id}/week/complete` | Mark a week complete (updates progress) |
| `POST` | `/api/tutor/explain` | Context-aware Sarvam explanation (`sarvam-105b`), delivered in `language` via Mayura |
| `POST` | `/api/tutor/speech` | Bulbul TTS synthesis returning base64 WAV (`cached` flag on repeat requests) |
| `GET` | `/api/tutor/{learner_id}/history` | Latest 15 prior tutor sessions (newest first), each with its `language` |
| `POST` | `/api/quiz/generate` | Questions at the difficulty chosen from history |
| `POST` | `/api/quiz/submit` | Grade, diagnose misconceptions, adapt difficulty, update mastery |
| `GET` | `/api/progress/{learner_id}` | Mastery, score trend, calibration, tutor/quiz counts, recommendation |

### Tutor endpoints in detail

#### `POST /api/tutor/explain`

Request body (`TutorExplainRequest`):

```json
{
  "learner_id": 2,
  "topic": "Model evaluation",
  "question": "Cross-validation एवं L2 regularization से overfitting कैसे कम होता है? छोटा NumPy उदाहरण भी दें।",
  "difficulty": "medium",
  "language": "hi-IN"
}
```

- `learner_id` (int, required, `>0`), `topic` (1–120 chars, required).
- `question` (optional, ≤1,000 chars): native script or English.
- `difficulty` (optional): `"easy" | "medium" | "hard"` (overrides level default).
- `language` (optional, default `"en-IN"`): one of `en-IN`, `hi-IN`, `bn-IN`,
  `ta-IN`, `te-IN`, `gu-IN`, `kn-IN`, `ml-IN`, `mr-IN`, `pa-IN`, `od-IN`.
  Unsupported codes are rejected by Pydantic with HTTP `422`.

Response (`TutorResponseOut`):

```json
{
  "topic": "Model evaluation",
  "explanation": "...markdown explanation in target language (or English)...",
  "example": "...markdown worked example...",
  "key_points": ["...", "...", "..."],
  "common_mistakes": ["...", "..."],
  "follow_up_question": "...",
  "difficulty": "easy",
  "personalized_note": "...",
  "ai_mode": "live",
  "language": "hi-IN",
  "translation_model": "mayura:v1",
  "model_used": "sarvam-105b",
  "warning": null
}
```

- `language` is the language **actually delivered** — it differs from the requested
  language (and becomes `"en-IN"`) if Mayura failed and English was returned.
- `model_used` is `"sarvam-105b"` on live Sarvam replies, and `null` when the
  offline fallback bank was used.
- `warning` is `null` on clean live replies; otherwise it explains either offline
  fallback, incomplete model output, or translation failure.

#### `POST /api/tutor/speech`

Request body (`SpeechRequest` — must include either `text` or `explanation`):

| Field | Type | Default / rules |
| --- | --- | --- |
| `text` | string \| null | ≤15,000 chars; raw text to speak (overrides fields below when non-empty) |
| `explanation` | string \| null | ≤15,000 chars; combined with `example` and `follow_up_question` |
| `example` | string | Default `""`, ≤8,000 chars (first 1,800 chars spoken if not already in explanation) |
| `follow_up_question` | string | Default `""`, ≤2,000 chars |
| `language` | string | Default `"en-IN"`; must be one of the 11 supported codes |
| `pace` | float | Default `1.0`, range `0.5–2.0` |
| `model` / `speaker` | string \| null | Optional overrides (≤40 / ≤80 chars); on HTTP 400/404/422 from Bulbul the server retries with a verified fallback pair |

Response (`SpeechResponseOut`):

```json
{
  "audio_base64": "UklGR...",
  "mime_type": "audio/wav",
  "language": "hi-IN",
  "model": "bulbul:v4-flash",
  "speaker": "aayan_hi_conversational",
  "cached": false,
  "characters": 1354,
  "chunks": 1
}
```

`model` and `speaker` report the voice **actually used** (so callers can see when a
fallback voice was substituted). Decode `audio_base64` to a `Blob` of type
`audio/wav` for playback.

Error responses:
- `422` — Pydantic validation error (unsupported `language`, missing both `text`
  and `explanation`, empty text, over-length fields) **or** cleanable input with no
  speakable prose (`{"detail": "There is no speakable explanation text to read aloud."}`).
- `401` / `403` — Sarvam rejected `SARVAM_API_KEY`.
- `402` — `{"detail": "Sarvam account has insufficient credits for this request."}`.
- `429` — Sarvam rate limit after retries exhausted.
- `504` — synthesis timed out; `502` — other upstream Sarvam failure.

---

## 🗂️ Project structure

```
AdaptIQ/
├── backend/
│   ├── alembic/                  # 7 schema migrations (head d4e9b1c6a8f2)
│   │   └── versions/             # e7790b02be17 -> ... -> c3d8a2f5b7e9 -> d4e9b1c6a8f2
│   ├── app/
│   │   ├── ai/                   # LLM clients + per-feature agents
│   │   │   ├── sarvam_client.py  # official sarvamai SDK wrapper: chat v2, Mayura, Bulbul WAV, retries, safe errors
│   │   │   ├── llm_service.py    # Gemini/OpenAI/Sarvam JSON gateway with automatic Sarvam failover
│   │   │   ├── prompts.py        # dedicated prompt per AI feature (+ SARVAM_TUTOR_SYSTEM)
│   │   │   ├── assessment_agent.py
│   │   │   ├── roadmap_agent.py
│   │   │   ├── tutor_agent.py    # Sarvam context block + multi-turn history + honest offline fallback
│   │   │   ├── quiz_agent.py
│   │   │   ├── diagnosis_agent.py # quiz misconception diagnosis (via JSON gateway)
│   │   │   └── demo_content.py   # offline content banks (no API key needed)
│   │   ├── api/routes/           # thin HTTP layer per feature (+ auth, google OAuth, tutor /speech)
│   │   ├── core/                 # settings (incl. SARVAM_*), async engine/session
│   │   ├── models/               # Account, Learner, Assessment, Roadmap, QuizAttempt, Progress, TutorSession
│   │   ├── schemas/              # Pydantic request/response contracts (tutor, speech, health)
│   │   ├── services/             # orchestration + adaptive logic (+ auth, google auth)
│   │   │   ├── tutor_service.py       # gathers PG context, normalizes question, calls tutor + Mayura, persists
│   │   │   ├── translation_service.py # Mayura chunking, [[TAG]] protection/restoration, script guard
│   │   │   └── speech_service.py      # clean_for_speech, <=2400 chunking, WAV merge, LRU cache, voice fallback
│   │   ├── utils/                # curriculum catalogue, difficulty helpers
│   │   │   └── languages.py      # 11 language codes/names, DEFAULT_TTS_VOICES (verified model/speaker pairs)
│   │   └── main.py               # FastAPI app, CORS, lifespan (closes Sarvam client + DB engine), routers
│   ├── .env.example              # DATABASE_URL, AI_PROVIDER, SARVAM_* vars, JWT/Google vars
│   ├── alembic.ini
│   ├── scripts/
│   │   └── bootstrap.py          # create DB if missing + apply migrations
│   ├── Dockerfile
│   └── requirements.txt          # includes sarvamai==0.1.52, google-genai, fastapi, asyncpg, sqlalchemy
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   │   ├── common/           # shared primitives (Button, Card, Badge, PageHeader, States)
│   │   │   └── tutor/
│   │   │       ├── ListenButton.tsx      # play/stop/replay, 32-entry Blob cache, loading, error + Retry
│   │   │       ├── TutorMessageCard.tsx  # live answer card: badges (Sarvam only when model_used is Sarvam), warning, Listen
│   │   │       └── TutorHistoryCard.tsx  # persisted sessions with language badges and Listen
│   │   ├── data/                 # option lists and adaptive-rule metadata
│   │   ├── hooks/                # useLearner + useAuth (contexts), useAsync
│   │   ├── layouts/              # MainLayout (nav, mode badge, outlet)
│   │   ├── pages/                # one file per route (TutorPage.tsx has 11-language selector + localized starters)
│   │   ├── services/             # axios client + per-feature API calls (tutorService.ts: 90s AI timeouts)
│   │   ├── types/                # API contract types (+ LANGUAGE_OPTIONS with native names)
│   │   ├── App.tsx               # routes, lazy-loaded pages
│   │   └── main.tsx
│   ├── .env.example
│   ├── Dockerfile
│   └── package.json
├── docs/
│   └── screenshots/              # product screenshots for the README (incl. 4 new multilingual/Listen captures)
├── docker-compose.yml            # one-command Docker demo (db + api + web, SARVAM_* pass-through)
├── Dockerfile                    # production single-image build (SPA + API) for Render
├── render.yaml                   # Render Blueprint (Postgres + web service)
├── run.bat                       # one-command setup (Windows)
├── run.sh                        # one-command setup (macOS / Linux)
└── README.md
```

Routes: `/` (landing) · `/login` · `/signup` · `/forgot-password` · `/profile` ·
`/assessment` · `/roadmap` · `/tutor` · `/quiz` · `/dashboard` (also served at
`/progress`).

---

## 🗄️ Data model

| Table | Purpose |
| --- | --- |
| `accounts` | Sign-in credentials: unique email, bcrypt hash, `auth_provider` (`password`/`google`), nullable `learner_id` |
| `learners` | Profile (name, subject topic, level, goal, study hours, target weeks) plus the level estimated by the assessment |
| `assessments` | Score, estimated level, strong/weak topics, per-subtopic breakdown |
| `roadmaps` | Weeks, topics, difficulties, milestones, revision, completed weeks, notes (JSONB) |
| `quiz_attempts` | Topic, difficulty, score, submitted answers (JSONB), confidence/calibration and diagnosed `misconceptions` (JSONB) |
| `progress` | Rolling mastery per topic, mastery level, last score |
| `tutor_sessions` | Persisted explanations: `learner_id` FK, `topic`, `subtopic`, `question` (original learner question), `difficulty`, `explanation`, `example`, `key_points` (JSON), `common_mistakes` (JSON), `follow_up_question`, `personalized_note`, `ai_mode` (`live`/`offline`), **`language`** (`String(10)`, default/server-default `'en-IN'`, added by migration `d4e9b1c6a8f2`), `created_at` |

Grading happens server-side. Assessment and quiz papers are regenerated
deterministically from `(learner, topic, difficulty)`, so the answer key is never
trusted from the client. All writes cascade from `learners`.

PostgreSQL remains the single source of truth — Sarvam integration does not replace
or mock persistence. The only in-memory state is best-effort caching (Bulbul WAV LRU,
Mayura chunk LRU, browser Blob cache), all safe to lose on restart.

---

## AI mode: live vs offline

There are **two different `ai_mode` concepts** — keeping them separate avoids
confusing a key-presence flag with real model output:

1. **Backend configuration flag** (`settings.ai_mode`, returned by `/api/health`):
   - `"live"` when `resolved_api_key` is non-empty for the configured
     `AI_PROVIDER` (`sarvam` uses `SARVAM_API_KEY` or `AI_API_KEY`, `gemini` uses
     `GEMINI_API_KEY` or `AI_API_KEY`, `openai` uses `AI_API_KEY`); `"offline"` when empty.
   - This is **key presence only**, not a live reachability or credit check.
2. **Per-response `ai_mode`** (`"live"` vs `"offline"`, returned on assessments,
   roadmaps, tutor replies, quiz results and stored in `tutor_sessions.ai_mode`):
   - Tutor (`tutor_agent.py`): when `SARVAM_API_KEY` is set or `AI_PROVIDER=sarvam`,
     calls `sarvam-105b` directly. Only when the call succeeds and passes JSON
     validation is `ai_mode="live"` and `model_used="sarvam-105b"`. On Sarvam error
     (401, 402, timeout, etc.) or invalid JSON it returns curated offline content
     with `ai_mode="offline"`, `model_used=null`, and an explanatory `warning`.
     The frontend `TutorMessageCard` shows the **`Sarvam` badge only when
     `model_used` contains `"sarvam"`** — never for offline fallback.
   - When `SARVAM_API_KEY` is **not** set and `AI_PROVIDER` is `gemini`/`openai`, the
     tutor uses the shared JSON gateway (`generate_json_or_none`) and otherwise
     falls back to the same level-aware offline bank.
   - Non-tutor agents (assessment, roadmap, quiz, misconception diagnosis) call
     `llm_service.generate_json`:
     - `AI_PROVIDER=sarvam` → `sarvam-105b` (`max_tokens=6000`).
     - `AI_PROVIDER=gemini`/`openai` with primary key → tries Gemini/OpenAI first
       (45 s timeout); on error/timeout/empty response, if `SARVAM_API_KEY` is set it
       **automatically fails over to `sarvam-105b`**. If the primary key is missing,
       it goes straight to Sarvam when configured.
     - If all providers fail or return unparseable JSON → deterministic curated
       content banks (`demo_content.py`), with per-response `ai_mode="offline"`.

The active mode is always visible: a mode badge in the header and per-response
badges on assessments, roadmaps, tutor replies and quiz results, plus amber
`warning` banners when fallback content is shown.

---

## ⚠️ Troubleshooting

| Symptom | Fix |
| --- | --- |
| "Backend is not reachable" / API-offline badge | Start uvicorn on port 8000 and check `VITE_API_URL` |
| `database: "disconnected"` in `/api/health` | PostgreSQL is not running, or `DATABASE_URL` is wrong |
| `relation "learners" does not exist` or missing `tutor_sessions.language` | Run `alembic upgrade head` from `backend/` (head `d4e9b1c6a8f2`) |
| Listen fails immediately with `"Sarvam account has insufficient credits for this request."` (HTTP `402`) | Sarvam wallet is out of credits. Top up credits in the Sarvam dashboard or switch to a funded `SARVAM_API_KEY` and restart the backend. Already-cached audio still plays; **Retry** re-sends a real request (and bypasses the browser Blob cache for the failed item) once credits exist |
| `"Sarvam rejected the API key (authentication failed)"` (HTTP `401`/`403`) | Check `SARVAM_API_KEY` in `backend/.env` (copied correctly from `https://indus.sarvam.ai/key-management`, no quotes/spaces) and restart uvicorn |
| Chat fails with unknown/retired model (`sarvam-m`, `sarvam-30b`) | Those models are retired by Sarvam. Set `SARVAM_MODEL=sarvam-105b` in `backend/.env` and restart |
| Listen retries once and speaks with a different voice/model than configured | By design: if Bulbul rejects a custom `model`/`speaker` with `400`/`404`/`422`, the backend falls back once to the verified per-language voice (`bulbul:v4-flash` personas on 9 languages; `bulbul:v3` `shubh` on `ml-IN` and `od-IN`). Response `model` and `speaker` fields report the actual voice used. `402`/`401`/`429` are never retried as voice errors |
| Learner picked Tamil/Bengali/etc. but explanation arrived in English with an amber warning | Mayura translation failed (credits, timeout, or the script-fidelity guard rejected wrong-script drift after a `mode=None` retry). AdaptIQ intentionally returns `language="en-IN"` + `warning` instead of mislabeled script. Retry when Sarvam is reachable; Listen will read it in English to match the screen |
| Bengali (or another Indic target) shows Hindi/Devanagari text | Two possible causes, both fixed in current code: (1) an old row saved in PostgreSQL before the script guard existed (History displays historical rows as saved — ask a fresh question rather than judging History), or (2) running backend code older than the English-only prompt + tightened partial-clause script guard + code-expression protection fixes. Update `backend/app/ai/tutor_agent.py` and `backend/app/services/translation_service.py` and restart uvicorn (or let `--reload` finish), then ask a fresh question |
| Recent backend edits (script guard / error sanitization) don't seem to run | Restart uvicorn after changing backend files if you started it **without** `--reload`. A long-running server process keeps its already-imported modules (and its in-memory audio cache) until restarted |
| `/api/health` says `"ai_mode": "live"` but responses show offline badges | `/api/health` `ai_mode` only checks key presence. The Gemini key may be returning `401` and Sarvam may be returning `402`. Check per-response `ai_mode`, `model_used` and `warning`, and backend logs |
| Non-tutor features (assessment/roadmap/quiz) use offline banks even with `SARVAM_API_KEY` set | If `AI_PROVIDER=sarvam` and `SARVAM_API_KEY` is valid, they use Sarvam directly. If `AI_PROVIDER=gemini` and Gemini fails, they fail over to Sarvam — so offline means **both** failed (check Sarvam 402/401 in logs). Set `AI_PROVIDER=sarvam` to skip the broken Gemini key entirely |
| AI responses look generic | Per-response `ai_mode` is `offline` — set `SARVAM_API_KEY` (or a valid `GEMINI_API_KEY`) in `backend/.env` and restart the backend |
| `SARVAM_API_KEY` errors / CORS error in browser console | Never put `SARVAM_API_KEY` in `frontend/.env`. Set `FRONTEND_URL` in `backend/.env` to the origin you open the app on (comma-separate several); loopback origins (`localhost`/`127.0.0.1` on any port) are already allowed by CORS regex |
| Google button missing / disabled | Add `GOOGLE_CLIENT_ID` + `GOOGLE_CLIENT_SECRET` and restart (consent screen must be testing/published) |
