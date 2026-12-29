"""Mayura-based translation that protects code, math and technical keywords.

Strategy (verified live against `mayura:v1` with `mode="code-mixed"`):
- Before translation we replace sensitive spans with ASCII bracket markers:
  - fenced code blocks  -> [[CB0]], [[CB1]], ...
  - LaTeX math ($..$)   -> [[MATH0]], [[MATH1]], ...
  - inline code (`..`)  -> [[IC0]], [[IC1]], ...
  - technical keywords, acronyms and code identifiers -> [[KW0]], [[KW1]], ...
  Verified live: these `[[TAGi]]` markers survive Mayura translation 100% intact
  (including when Indic case/conjunctive suffixes follow them in Tamil, Telugu,
  Malayalam, Kannada, Hindi and Bengali), so we restore the exact original span
  afterwards. Nothing technical is transliterated or mangled.
- `mode="code-mixed"` also keeps surrounding tech prose natural in the target
  language. `output_script` is deliberately omitted so Mayura does not force
  every Latin word into native script.
- Long text is chunked to <=900 characters on paragraph/sentence boundaries
  (Mayura `mayura:v1` hard limit is 1,000 characters) and translated concurrently
  with a bounded semaphore. Results are cached in an in-memory LRU.
"""

from __future__ import annotations

import asyncio
import logging
import re
from collections import OrderedDict

from app.ai.sarvam_client import SarvamServiceError, translate_text
from app.core.config import settings

logger = logging.getLogger(__name__)

MAYURA_SAFE_LIMIT = 900  # API hard limit is 1,000 chars per mayura:v1 request.
_CACHE_MAX = 512

_CHUNK_CACHE: OrderedDict[tuple[str, str, str, str, str], str] = OrderedDict()

_CODE_BLOCK_RE = re.compile(r"```[^\n`]*\n[\s\S]*?```|```[\s\S]*?```")
_MATH_DISPLAY_RE = re.compile(r"\$\$[\s\S]+?\$\$")
_MATH_INLINE_RE = re.compile(r"(?<!\$)\$(?!\s|\$)([^$\n]+?)(?<!\s)\$(?!\$)")
_INLINE_CODE_RE = re.compile(r"`[^`\n]+`")

# Multi-word terms and important technical vocabulary that must stay in English
# inside an Indian-language explanation (standard in technical interviews/code).
_GLOSSARY_TERMS: tuple[str, ...] = (
    # ML / DL concepts & algorithms
    "cross-validation", "cross validation", "k-fold cross-validation", "k-fold",
    "overfitting", "underfitting", "regularization", "regularisation",
    "L1 regularization", "L2 regularization", "Lasso", "Ridge", "ElasticNet",
    "gradient descent", "stochastic gradient descent", "SGD", "Adam", "AdamW",
    "learning rate", "batch size", "epochs", "epoch", "backpropagation",
    "bias-variance tradeoff", "bias-variance trade-off", "variance", "bias",
    "hyperparameter tuning", "hyperparameters", "hyperparameter",
    "feature engineering", "feature scaling", "feature selection", "features",
    "data preprocessing", "data cleaning", "train-test split", "train_test_split",
    "training data", "training set", "validation set", "test set", "validation data",
    "data leakage", "data augmentation", "dimensionality reduction",
    "principal component analysis", "PCA", "supervised learning", "unsupervised learning",
    "reinforcement learning", "semi-supervised learning", "transfer learning",
    "machine learning", "deep learning", "neural network", "neural networks",
    "linear regression", "logistic regression", "polynomial regression",
    "decision tree", "decision trees", "random forest", "Random Forest",
    "gradient boosting", "XGBoost", "LightGBM", "CatBoost", "AdaBoost",
    "ensemble methods", "ensemble learning", "bagging", "boosting", "stacking",
    "support vector machine", "support vector machines", "SVM", "SVMs",
    "K-nearest neighbors", "K-nearest neighbours", "KNN", "k-NN",
    "Naive Bayes", "k-means clustering", "k-means", "K-means", "hierarchical clustering",
    "DBSCAN", "Gaussian mixture", "Gaussian Mixture Models", "GMM",
    "activation function", "activation functions", "ReLU", "sigmoid", "tanh", "softmax",
    "loss function", "cost function", "MSE", "MAE", "RMSE", "R-squared",
    "binary cross-entropy", "cross-entropy", "log loss", "hinge loss",
    "confusion matrix", "precision", "recall", "F1 score", "F1-score", "F1", "accuracy",
    "ROC curve", "ROC", "AUC", "ROC-AUC", "AUROC", "specificity", "sensitivity",
    "true positive", "false positive", "true negative", "false negative",
    "class imbalance", "imbalanced data", "outliers", "missing values", "imputation",
    "one-hot encoding", "label encoding", "target encoding", "normalization",
    "normalisation", "standardization", "standardisation", "MinMaxScaler", "StandardScaler",
    "LabelEncoder", "OneHotEncoder", "SimpleImputer", "Pipeline",
    "clustering", "regression", "classification", "overfit", "underfit",
    "convolutional neural network", "CNN", "CNNs", "RNN", "LSTM", "GRU",
    "Transformer", "Transformers", "attention mechanism", "self-attention",
    "embedding", "embeddings", "tokenization", "tokenisation", "LLM", "LLMs",
    "prompt engineering", "fine-tuning", "fine tuning", "RAG", "NLP", "CV",
    "inference", "preprocessing", "post-processing",
    "Bayesian", "posterior", "likelihood",
    "hypothesis testing", "p-value", "confidence interval", "central limit theorem",
    "normal distribution", "Gaussian distribution", "Poisson distribution",
    "correlation", "covariance", "standard deviation",
    "percentile", "quantile", "z-score", "Monte Carlo", "Markov chain",
    # Libraries, tools, platforms, CS
    "NumPy", "Pandas", "Python", "Matplotlib", "Seaborn",
    "scikit-learn", "sklearn", "PyTorch", "TensorFlow",
    "Keras", "Jupyter", "SciPy", "OpenCV", "Hugging Face", "LangChain",
    "DataFrame", "ndarray", "broadcasting", "vectorization",
    "vectorisation", "vectorised", "vectorized", "contiguous memory",
    "SQL", "NoSQL", "PostgreSQL", "MongoDB", "Redis", "Docker", "Kubernetes",
    "FastAPI", "Flask", "Django", "GitHub", "API", "APIs", "REST", "JSON",
    "CSV", "GPU", "CPU", "RAM", "IDE", "OOP", "DSA", "ML", "AI", "NLP",
    "arrays", "linked list", "hash table", "hash map",
    "binary search", "dynamic programming", "recursion", "big-O", "Big-O",
    "list comprehension",
    "model deployment", "latency", "throughput",
)

# Precompile a single alternation sorted longest-first so e.g. "L2 regularization"
# wins over "regularization" and "cross-validation" over "validation".
_SORTED_TERMS = sorted(
    {t.strip() for t in _GLOSSARY_TERMS if len(t.strip()) >= 2},
    key=lambda t: (-len(t), t.lower()),
)
_GLOSSARY_PATTERN = "|".join(re.escape(t) for t in _SORTED_TERMS)

# One combined pass; group 1 skips our already-inserted [[TAGi]] markers.
# IMPORTANT: IGNORECASE is scoped ONLY to the glossary via (?i:...). Applying it
# to the whole pattern would make [A-Z]{2,7} match ordinary lowercase words!
_PROTECT_KW_RE = re.compile(
    r"(\[\[(?:CB|MATH|IC)\d+\]\])"
    r"|((?i:(?<![A-Za-z0-9_])(?:" + _GLOSSARY_PATTERN + r")(?![A-Za-z0-9_])))"
    # snake_case identifiers like train_test_split, model_fit
    r"|(\b[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)+\b)"
    # camelCase identifiers like getUserData
    r"|(\b[a-z]+[A-Z][A-Za-z0-9]*\b)"
    # PascalCase class names like RandomForestClassifier, DataFrame
    r"|(\b[A-Z][a-z0-9]+(?:[A-Z][A-Za-z0-9]*)+\b)"
    # All-caps acronyms of length >= 2 (MSE, API, ROC, SVD...)
    r"|(\b[A-Z]{2,7}\b)"
)

# Dotted identifiers/calls (`model.fit(X_train, y_train)`, `np.mean(x)`, `model.coef_`)
# and un-backticked function calls (`fit(X, y)`) must be protected as a single span
# before keyword/snake_case matching. Otherwise Mayura splits `model.fit` into
# `model-এ ...।fit(...)` (observed live on Bengali `code-mixed`).
_CODE_EXPR_RE = re.compile(
    r"\b[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+(?:\([^()\n]{0,200}\))?"
    r"|\b[A-Za-z_][A-Za-z0-9_]*\([^()\n]{0,150}\)"
)

# Restore pattern matches a marker plus an optional immediately-following Indic char.
_RESTORE_RE = re.compile(
    r"\[\[\s*(CB|MATH|IC|KW)\s*(\d+)\s*\]\]([^\x00-\x7F]?)",
    re.IGNORECASE,
)

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?।])(?:\s+|$)")

# Native Unicode letter blocks for each supported target language.
# Used to catch Mayura `code-mixed` occasionally drifting into Hindi/Devanagari
# on Bengali or Gurmukhi prompts (observed live: bn-IN explanation returned in
# Devanagari). `ch.isalpha()` excludes danda (।), digits and punctuation.
_LANGUAGE_SCRIPT_RANGES: dict[str, tuple[tuple[int, int], ...]] = {
    "hi-IN": ((0x0915, 0x0939), (0x0958, 0x095F), (0x0971, 0x0977)),
    "mr-IN": ((0x0915, 0x0939), (0x0958, 0x095F), (0x0971, 0x0977)),
    "bn-IN": ((0x0985, 0x09B9), (0x09CE, 0x09CE), (0x09DC, 0x09DD), (0x09DF, 0x09DF)),
    "gu-IN": ((0x0A85, 0x0AB9), (0x0AE0, 0x0AE0)),
    "pa-IN": ((0x0A05, 0x0A39), (0x0A59, 0x0A5E)),
    "od-IN": ((0x0B05, 0x0B39), (0x0B5C, 0x0B5D), (0x0B5F, 0x0B61)),
    "ta-IN": ((0x0B85, 0x0BB9),),
    "te-IN": ((0x0C05, 0x0C39), (0x0C58, 0x0C5A), (0x0C60, 0x0C61)),
    "kn-IN": ((0x0C85, 0x0CB9), (0x0CDE, 0x0CDE), (0x0CE0, 0x0CE1)),
    "ml-IN": ((0x0D05, 0x0D3A), (0x0D60, 0x0D61)),
}

# Ranges for every Indic script block we support (used to spot foreign-script
# letters inside a supposedly translated chunk).
_ALL_INDIC_RANGES: tuple[tuple[int, int], ...] = tuple(
    r for ranges in _LANGUAGE_SCRIPT_RANGES.values() for r in ranges
)


def _in_ranges(codepoint: int, ranges: tuple[tuple[int, int], ...]) -> bool:
    return any(lo <= codepoint <= hi for lo, hi in ranges)


def _script_counts(text: str, target_language: str) -> tuple[int, int]:
    """Return (target_script_letters, other_indic_script_letters)."""
    target_ranges = _LANGUAGE_SCRIPT_RANGES.get(target_language)
    if not target_ranges:
        return (0, 0)
    target_letters = 0
    other_indic = 0
    for ch in text:
        if not ch.isalpha():
            continue
        cp = ord(ch)
        if _in_ranges(cp, target_ranges):
            target_letters += 1
        elif _in_ranges(cp, _ALL_INDIC_RANGES):
            other_indic += 1
    return target_letters, other_indic


def _is_script_faithful(
    text: str, target_language: str, *, min_letters: int = 1
) -> bool:
    """True when prose is genuinely written in the target language's script."""
    if target_language == "en-IN" or not text.strip():
        return True
    target_letters, other_indic = _script_counts(text, target_language)
    # Hindi/Marathi share Devanagari, which is fine (both in target_ranges).
    # Catch BOTH majority drift (whole paragraph in Hindi for a Bengali target)
    # and partial clause contamination (a Hindi sentence mixed into Bengali),
    # observed live when `code-mixed` was given non-English input.
    if other_indic >= 8 or (other_indic >= 4 and other_indic * 5 > target_letters):
        return False
    # Avoid false positives on short keyword-heavy bullets: only require a
    # minimum native-letter count when `min_letters` is explicitly requested.
    return target_letters >= min_letters


def _protect_spans(text: str) -> tuple[str, dict[str, list[str]]]:
    """Replace code/math/keywords with [[TAGi]] markers and store originals."""
    store: dict[str, list[str]] = {"CB": [], "MATH": [], "IC": [], "KW": []}

    def _put(tag: str, value: str, wrapper: str = "\n\n") -> str:
        store[tag].append(value)
        return f"{wrapper}[[{tag}{len(store[tag]) - 1}]]{wrapper}"

    protected = _CODE_BLOCK_RE.sub(lambda m: _put("CB", m.group(0)), text)
    protected = _MATH_DISPLAY_RE.sub(
        lambda m: _put("MATH", m.group(0), " "), protected
    )
    protected = _MATH_INLINE_RE.sub(
        lambda m: _put("MATH", m.group(0), " "), protected
    )
    protected = _INLINE_CODE_RE.sub(
        lambda m: _put("IC", m.group(0), " "), protected
    )
    protected = _CODE_EXPR_RE.sub(
        lambda m: _put("IC", m.group(0), " "), protected
    )

    def _kw_sub(match: re.Match[str]) -> str:
        if match.group(1):
            return match.group(1)
        token = next(g for g in match.groups()[1:] if g is not None)
        store["KW"].append(token)
        return f"[[KW{len(store['KW']) - 1}]]"

    protected = _PROTECT_KW_RE.sub(_kw_sub, protected)
    return protected, store


def _restore_spans(text: str, store: dict[str, list[str]]) -> str:
    used: dict[str, set[int]] = {tag: set() for tag in store}

    def _sub(match: re.Match[str]) -> str:
        tag = match.group(1).upper()
        following = match.group(3)
        try:
            idx = int(match.group(2))
        except ValueError:
            return match.group(0)
        if tag not in store or idx < 0 or idx >= len(store[tag]):
            return match.group(0)
        used[tag].add(idx)
        original = store[tag][idx]
        if tag == "CB":
            return "\n\n" + original.strip() + "\n\n" + following
        if following and following not in " \t\n\r":
            # Insert a natural hyphen for keyword suffixes (Tamil -அ etc.) and a
            # space for code/math so Indic suffixes never fuse into identifiers.
            sep = "-" if tag == "KW" else " "
            return original + sep + following
        return original + following

    restored = _RESTORE_RE.sub(_sub, text)

    # Never silently drop code blocks or formulas even if a marker was altered.
    for tag in ("CB", "MATH", "IC"):
        missing = [v for i, v in enumerate(store[tag]) if i not in used[tag]]
        for item in missing:
            logger.warning("Translation dropped %s marker; restoring it at end.", tag)
            restored = restored.rstrip() + "\n\n" + item.strip()
    missing_kw = [v for i, v in enumerate(store["KW"]) if i not in used["KW"]]
    if missing_kw:
        logger.warning(
            "Translation dropped %d keyword markers (e.g. %s)",
            len(missing_kw), missing_kw[:3],
        )

    restored = re.sub(r"[ \t]+\n", "\n", restored)
    restored = re.sub(r"\n{3,}", "\n\n", restored)
    return restored.strip()


def _split_long_piece(piece: str, max_chars: int) -> list[tuple[str, str]]:
    """Split an oversized paragraph into (text, separator_before) chunks."""
    sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(piece) if s.strip()]
    if not sentences:
        sentences = [piece]

    chunks: list[tuple[str, str]] = []
    current = ""
    for sentence in sentences:
        while len(sentence) > max_chars:
            cut = sentence.rfind(" ", 0, max_chars)
            if cut < max_chars // 2:
                cut = max_chars
            part = sentence[:cut].strip()
            sentence = sentence[cut:].strip()
            if current:
                chunks.append((current, " "))
                current = ""
            chunks.append((part, " "))

        if not current:
            current = sentence
        elif len(current) + 1 + len(sentence) <= max_chars:
            current = f"{current} {sentence}"
        else:
            chunks.append((current, " "))
            current = sentence

    if current:
        chunks.append((current, " "))
    return chunks


def chunk_with_separators(text: str, max_chars: int = MAYURA_SAFE_LIMIT) -> list[tuple[str, str]]:
    """Return list of (chunk_text, separator_before_chunk) preserving layout."""
    if len(text) <= max_chars:
        return [(text, "")]

    paragraphs = re.split(r"(\n\s*\n)", text)
    result: list[tuple[str, str]] = []
    pending_sep = ""
    for item in paragraphs:
        if not item:
            continue
        if item.strip() == "":
            pending_sep = (pending_sep + item) if result else ""
            continue
        sep = pending_sep or ("\n\n" if result else "")
        pending_sep = ""
        if len(item) <= max_chars:
            result.append((item, sep))
        else:
            pieces = _split_long_piece(item, max_chars)
            for idx, (p_text, p_sep) in enumerate(pieces):
                result.append((p_text, sep if idx == 0 else p_sep))
    return result


async def _translate_cached(
    text: str,
    *,
    target: str,
    source: str,
    model: str,
    mode: str | None,
    semaphore: asyncio.Semaphore,
) -> str:
    key = (text, source, target, model, mode or "")
    cached = _CHUNK_CACHE.get(key)
    if cached is not None:
        _CHUNK_CACHE.move_to_end(key)
        return cached

    async with semaphore:
        result = await translate_text(
            text,
            target_language_code=target,
            source_language_code=source,
            model=model,
            mode=mode,
        )
        translated = result.translated_text
        # Guard against `code-mixed` drifting into another Indic script (e.g.
        # Hindi-English output for a Bengali target). Retry in standard mode.
        if mode is not None and not _is_script_faithful(translated, target):
            logger.warning(
                "Mayura mode=%s produced non-%s script; retrying with standard mode.",
                mode, target,
            )
            retry_result = await translate_text(
                text,
                target_language_code=target,
                source_language_code=source,
                model=model,
                mode=None,
            )
            if _is_script_faithful(retry_result.translated_text, target):
                translated = retry_result.translated_text
            else:
                # Keep a second attempt honest; raise so caller falls back cleanly.
                raise SarvamServiceError(
                    f"Translation returned a different script than {target}.",
                    status_code=422,
                    retryable=False,
                )
    _CHUNK_CACHE[key] = translated
    if len(_CHUNK_CACHE) > _CACHE_MAX:
        _CHUNK_CACHE.popitem(last=False)
    return translated


async def translate_markdown(
    text: str,
    *,
    target_language: str,
    source_language: str = "en-IN",
    semaphore: asyncio.Semaphore | None = None,
) -> str:
    """Translate markdown to `target_language` with code-mixed Mayura mode."""
    if target_language == source_language or not text or not text.strip():
        return text

    tgt_letters, other_indic = (
        _script_counts(text, target_language)
        if target_language != "en-IN"
        else (0, 0)
    )
    # Defence-in-depth: if the LLM already wrote this field cleanly in the target
    # script (zero foreign Indic letters), do NOT send it to Mayura labelled
    # source="en-IN" — code-mixed mode on Bengali-script input mislabelled as
    # English produced mixed Hindi/Bengali output live.
    if target_language != "en-IN" and other_indic == 0 and tgt_letters >= 25:
        return text.strip()

    model = (settings.sarvam_translate_model or "mayura:v1").strip()
    latin_letters = sum(1 for c in text if c.isalpha() and ord(c) < 128)
    call_source = source_language
    if (
        target_language != "en-IN"
        and (tgt_letters + other_indic) > latin_letters
    ):
        # LLM ignored the English-output rule and wrote Indic prose. Translate
        # with auto-detected source in standard mode (never code-mixed on Indic
        # input labelled as English, which causes Hindi/Bengali mixing).
        call_source = "auto"
        mode = None
    else:
        mode = "code-mixed" if model == "mayura:v1" and source_language == "en-IN" else None
    sem = semaphore or asyncio.Semaphore(4)

    protected, store = _protect_spans(text)
    chunks = chunk_with_separators(protected, MAYURA_SAFE_LIMIT)
    translations = await asyncio.gather(
        *(
            _translate_cached(
                chunk,
                target=target_language,
                source=call_source,
                model=model,
                mode=mode,
                semaphore=sem,
            )
            for chunk, _ in chunks
        )
    )

    joined_parts: list[str] = []
    for (chunk, sep), translated in zip(chunks, translations):
        clean_trans = translated.strip()
        if not sep or not clean_trans:
            joined_parts.append(clean_trans)
        else:
            joiner = "\n\n" if "\n" in sep else " "
            joined_parts.append(joiner + clean_trans)

    merged = "".join(joined_parts)
    restored = _restore_spans(merged, store)
    # Short fields (e.g. a 3-word key point with many English keywords) may have
    # fewer than 8 native letters; only enforce presence when source had prose.
    source_alpha = sum(1 for ch in text if ch.isalpha())
    min_letters = 5 if source_alpha >= 40 else 1
    if not _is_script_faithful(restored, target_language, min_letters=min_letters):
        raise SarvamServiceError(
            f"Translation did not produce {target_language} script.",
            status_code=422,
            retryable=False,
        )
    return restored


async def translate_list(
    items: list[str],
    *,
    target_language: str,
    source_language: str = "en-IN",
    semaphore: asyncio.Semaphore | None = None,
) -> list[str]:
    if not items or target_language == source_language:
        return list(items)
    sem = semaphore or asyncio.Semaphore(4)
    return list(
        await asyncio.gather(
            *(
                translate_markdown(
                    item,
                    target_language=target_language,
                    source_language=source_language,
                    semaphore=sem,
                )
                for item in items
            )
        )
    )


async def translate_tutor_fields(
    fields: dict,
    *,
    target_language: str,
) -> tuple[dict, str]:
    """Translate all user-facing tutor text fields into `target_language`.

    Returns (translated_fields_dict, translation_model_name). Raises on failure
    so the caller can honestly report English fallback rather than pretend.
    """
    if target_language == "en-IN":
        return dict(fields), ""

    model = (settings.sarvam_translate_model or "mayura:v1").strip()
    sem = asyncio.Semaphore(4)

    explanation, example, note, follow_up, points, mistakes = await asyncio.gather(
        translate_markdown(
            fields.get("explanation", ""),
            target_language=target_language,
            semaphore=sem,
        ),
        translate_markdown(
            fields.get("example", ""),
            target_language=target_language,
            semaphore=sem,
        ),
        translate_markdown(
            fields.get("personalized_note", ""),
            target_language=target_language,
            semaphore=sem,
        ),
        translate_markdown(
            fields.get("follow_up_question", ""),
            target_language=target_language,
            semaphore=sem,
        ),
        translate_list(
            fields.get("key_points") or [],
            target_language=target_language,
            semaphore=sem,
        ),
        translate_list(
            fields.get("common_mistakes") or [],
            target_language=target_language,
            semaphore=sem,
        ),
    )

    out = dict(fields)
    out.update(
        explanation=explanation,
        example=example,
        personalized_note=note,
        follow_up_question=follow_up,
        key_points=points,
        common_mistakes=mistakes,
    )
    return out, model


async def normalize_question_to_english(question: str) -> tuple[str, str | None]:
    """Translate an Indian-language question into English for context reasoning.

    Returns (english_question_or_original, detected_source_code). Uses Mayura
    `source_language_code="auto"` so learners can type directly in Hindi, Tamil,
    etc. Falls back to the original question if translation fails.
    """
    q = (question or "").strip()
    if not q:
        return "", None
    has_non_ascii = any(ord(ch) > 127 for ch in q)
    if not has_non_ascii:
        return q, "en-IN"
    try:
        result = await translate_text(
            q,
            target_language_code="en-IN",
            source_language_code="auto",
            model=(settings.sarvam_translate_model or "mayura:v1").strip(),
        )
        if result.translated_text:
            return result.translated_text, result.source_language_code
    except Exception as exc:  # noqa: BLE001 - non-fatal; Sarvam is multilingual
        logger.warning("Question auto-translation failed (%s); using original text.", type(exc).__name__)
    return q, None
