"""
All flags are scored by Groq. Score 0–10; pass only if score >= 7.5 (unlocks the flag).
AI-generated or generic answers must not pass; evaluation is strict and dataset-specific.
"""
import json
import logging
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from django.conf import settings

logger = logging.getLogger(__name__)


@dataclass
class ValidationResult:
    passed: bool
    score: float | None
    feedback: str


# Load full datasets for validation (with summarization if too large for LLM)
MAX_DATASET_ROWS_FOR_LLM = 10000  # Limit for LLM context
# Default sample size (overridden by settings.DATASET_SCORING_SAMPLE_ROWS; 0 = use all rows)
MAX_ROWS_DATASET_SAMPLE_DEFAULT = 800
# Max chars of dataset context (llama-3.3-70b: 12K TPM ≈ 45k chars; llama-3.1-8b: 6K TPM use ~18k)
MAX_DATASET_CONTEXT_CHARS = 38000

# Detailed validation questions for each flag
FLAG_VALIDATION_QUESTIONS = {
    "problem_statement": [
        "1. Does the problem statement mention specific columns from train.csv or transactions_datathon_ready.csv? (Required)",
        "2. Does it clearly define what ML task is being solved (classification, regression, clustering, etc.)?",
        "3. Does it explain how BOTH datasets are used together (not just one)?",
        "4. Does it define what success looks like (metric, threshold, business outcome)?",
        "5. Is it specific to these datasets (not generic 'predict X' without context)?",
        "6. Does it avoid generic AI-generated phrasing and show real understanding?",
    ],
    "data_cleaning": [
        "1. Does the submission mention specific columns that were cleaned from the actual datasets? (Required)",
        "2. Does it show evidence of handling missing values (which columns had missing data, how many, how handled)?",
        "3. Does it reference actual data types and transformations applied to real columns?",
        "4. Does it show the cleaned feature set size and column names?",
        "5. Does it demonstrate model-readiness (numeric features, no missing values, reasonable feature count)?",
        "6. Can you verify the cleaning steps make sense for the actual dataset structure?",
    ],
    "baseline_signal": [
        "1. Does the submission mention specific columns/features used from the datasets? (Required)",
        "2. Does it specify which ML model was used (e.g., LogisticRegression, RandomForest, XGBoost)?",
        "3. Does it provide a performance metric (AUC, RMSE, F1, accuracy) with an actual numeric value?",
        "4. Does the metric value show signal beyond randomness (e.g., AUC > 0.5, accuracy > baseline)?",
        "5. Does it specify the target variable from the actual datasets?",
        "6. Is the metric choice appropriate for the problem type (classification vs regression)?",
    ],
    "transactional_gain": [
        "1. Does the submission explicitly compare performance WITH vs WITHOUT transaction features? (Required)",
        "2. Does it mention specific columns from transactions_datathon_ready.csv? (Required)",
        "3. Does it show numeric performance metrics for both scenarios (with/without transactions)?",
        "4. Does it demonstrate that transaction data adds value (improvement shown)?",
        "5. Does it explain how transaction features were engineered/used?",
        "6. Can you verify the comparison is meaningful and the improvement is plausible?",
    ],
    "behavioral_heterogeneity": [
        "1. Does the submission mention specific columns from transactions_datathon_ready.csv? (Required)",
        "2. Does it calculate a statistic that captures VARIATION across users (not just averages)?",
        "3. Does it show the statistic value and explain what it measures?",
        "4. Does it demonstrate that users behave differently (heterogeneity exists)?",
        "5. Does it reference actual user-level patterns from the transaction data?",
        "6. Is the statistic sensible and relevant to the transaction dataset structure?",
    ],
    "temporal_awareness": [
        "1. Does the submission mention time-related columns from the datasets? (Required)",
        "2. Does it compare metrics/statistics across different time periods?",
        "3. Does it show that WHEN transactions occur matters (not just counts)?",
        "4. Does it provide numeric comparisons (e.g., recent period vs older period)?",
        "5. Does it reference actual temporal patterns from the transaction data?",
        "6. Is the time-based analysis relevant to the dataset's time structure?",
    ],
    "segment_sensitivity": [
        "1. Does the submission define segments using columns from the datasets? (Required)",
        "2. Does it calculate metrics separately for each segment?",
        "3. Does it show that different segments have different behavior (gap between segments)?",
        "4. Does it provide numeric segment-wise results?",
        "5. Are the segments meaningful (e.g., income, age, credit history from the data)?",
        "6. Does it demonstrate segment sensitivity (segments matter for the outcome)?",
    ],
    "robustness": [
        "1. Does the submission mention the original model/features from the datasets? (Required)",
        "2. Does it describe a perturbation or change applied to the data?",
        "3. Does it compare performance before vs after perturbation?",
        "4. Does it show that the solution remains stable (degradation is small)?",
        "5. Does it provide numeric robustness metrics (e.g., performance drop < threshold)?",
        "6. Is the perturbation setup sensible and the stability claim supported?",
    ],
    "key_insight": [
        "1. Does the submission mention specific columns and values from the datasets? (Required)",
        "2. Does it provide a numeric/statistical result that supports the insight?",
        "3. Is the insight non-obvious and data-derived (not generic)?",
        "4. Does it connect the insight to actual patterns in the datasets?",
        "5. Does it avoid generic AI-generated phrasing and show real analysis?",
        "6. Can you verify the insight is supported by the dataset statistics provided?",
    ],
}

# Rubrics: strict cutoff 8. AI-generated or generic answers must score 0-4 and NEVER pass.
STRICT_RUBRIC_TAIL = (
    " CRITICAL: AI-generated, generic, or template-like answers must score 0-4 and must NOT pass. "
    "Only submissions that are hyper-specific to train.csv and transactions_datathon_ready.csv (actual column names, "
    "plausible numbers matching the dataset stats) may score 7.5-10. Score 0-10; pass threshold is 7.5."
)
FLAG_RUBRICS = {
    "problem_statement": (
        "The participant submitted a problem statement for an ML task using the provided datasets. "
        "Score for: explicit mention of actual columns from train.csv and/or transactions_datathon_ready.csv; "
        "clear ML task; how BOTH datasets are used; success metric; real-world impact. "
        "Generic or AI-sounding text without concrete column names or file names must score 0-4."
        + STRICT_RUBRIC_TAIL
    ),
    "data_cleaning": (
        "The participant submitted evidence of cleaned, model-ready data. "
        "Score for: specific columns cleaned; missing-value handling with real column names; "
        "feature set that matches dataset structure; model-readiness. Generic cleaning descriptions score 0-4."
        + STRICT_RUBRIC_TAIL
    ),
    "baseline_signal": (
        "The participant submitted a baseline model performance metric. "
        "Score for: specific columns/features from the datasets; named model; numeric metric (AUC, F1, etc.) "
        "plausible given the dataset; target variable from the data. Generic metrics without dataset tie-in score 0-4."
        + STRICT_RUBRIC_TAIL
    ),
    "transactional_gain": (
        "The participant submitted a comparison with vs without transaction-based features. "
        "Score for: explicit use of columns from transactions_datathon_ready.csv; numeric comparison; "
        "plausible improvement. Must reference our transaction file and columns. Generic comparison score 0-4."
        + STRICT_RUBRIC_TAIL
    ),
    "behavioral_heterogeneity": (
        "The participant submitted a behavioral statistic from transaction/activity data. "
        "Score for: columns from our datasets; statistic that captures variation across users; "
        "numeric value and interpretation. Generic statistics score 0-4."
        + STRICT_RUBRIC_TAIL
    ),
    "temporal_awareness": (
        "The participant submitted a time-based comparison or statistic. "
        "Score for: time-related columns from our datasets; comparison across periods; "
        "numeric results. Generic temporal claims score 0-4."
        + STRICT_RUBRIC_TAIL
    ),
    "segment_sensitivity": (
        "The participant submitted segment-wise metrics. "
        "Score for: segments defined using columns from our datasets; numeric per-segment results; "
        "meaningful segments. Generic segment discussion score 0-4."
        + STRICT_RUBRIC_TAIL
    ),
    "robustness": (
        "The participant submitted a robustness/stability comparison. "
        "Score for: reference to our datasets and model; clear perturbation; before/after metrics. "
        "Generic stability claims score 0-4."
        + STRICT_RUBRIC_TAIL
    ),
    "key_insight": (
        "The participant submitted a key data insight with numeric/statistical support. "
        "Score for: specific columns and values from our datasets; non-obvious, data-derived insight; "
        "concrete number. AI-generated or generic insight language must score 0-4."
        + STRICT_RUBRIC_TAIL
    ),
}


# In-memory cache for dataset context to avoid re-reading large CSVs on every flag submission (TTL 5 min)
_DATASET_CONTEXT_CACHE: dict = {}
_DATASET_CONTEXT_CACHE_TTL = 300  # seconds


def _get_dataset_context() -> str:
    """Load dataset context (cached for 5 min to avoid re-reading large CSVs on every request)."""
    d = getattr(settings, "DATASET_DIR", None)
    if not d:
        return "Dataset context not available."
    d = Path(d)
    # Cache key: dir + mtimes of both files so we invalidate if data changes
    try:
        key = (str(d), (d / "train.csv").stat().st_mtime if (d / "train.csv").is_file() else 0,
               (d / "transactions_datathon_ready.csv").stat().st_mtime if (d / "transactions_datathon_ready.csv").is_file() else 0)
    except OSError:
        key = (str(d), 0, 0)
    now = time.time()
    if key in _DATASET_CONTEXT_CACHE:
        cached_at, value = _DATASET_CONTEXT_CACHE[key]
        if now - cached_at < _DATASET_CONTEXT_CACHE_TTL:
            return value
    try:
        import pandas as pd
    except ImportError:
        return "Dataset context unavailable (pandas required)."
    out = []
    for name in ("train.csv", "transactions_datathon_ready.csv"):
        path = Path(d) / name
        if not path.is_file():
            out.append(f"[{name}]: file not found.")
            continue
        try:
            # Load FULL dataset - ALL ROWS
            df_full = pd.read_csv(path)
            total_rows = len(df_full)
            cols = list(df_full.columns)
            dtypes = df_full.dtypes.astype(str).to_dict()
            
            # FULL STATISTICS for all numeric columns (all rows)
            numeric_cols = df_full.select_dtypes(include=['number']).columns.tolist()
            stats_full = ""
            if numeric_cols:
                stats_full = f"\nFULL DATASET STATISTICS (all {total_rows} rows):\n{df_full[numeric_cols].describe().to_string()}"
            
            # Categorical: top 20 values per column (keeps prompt under Groq limit)
            cat_cols = df_full.select_dtypes(include=['object', 'category']).columns.tolist()
            cat_info = ""
            if cat_cols:
                cat_info = "\nCATEGORICAL COLUMNS (top 20 values per column):\n"
                for col in cat_cols:
                    vc = df_full[col].value_counts().head(20)
                    cat_info += f"{col} ({len(df_full[col].dropna().unique())} unique total): {dict(vc)}\n"
            
            # Representative sample for LLM (full stats + head/tail sample; size from settings, 0 = all rows)
            max_rows = getattr(settings, "DATASET_SCORING_SAMPLE_ROWS", MAX_ROWS_DATASET_SAMPLE_DEFAULT)
            if total_rows == 0:
                all_rows = "(empty)"
                sample_label = "0 rows"
            else:
                n = (min(total_rows, max_rows) if max_rows > 0 else total_rows)
                if n >= total_rows:
                    df_sample = df_full
                    sample_label = f"all {total_rows} rows"
                else:
                    # First half and last half of sample for representative spread
                    n1 = n // 2
                    n2 = n - n1
                    df_sample = pd.concat([
                        df_full.head(n1),
                        df_full.tail(n2)
                    ], axis=0)
                    sample_label = f"representative sample of {n} rows (first {n1} + last {n2} of {total_rows})"
                df_safe = df_sample.astype(str).fillna("NA")
                all_rows = df_safe.to_string(index=True)
            
            # Missing values summary
            missing = df_full.isnull().sum()
            missing_info = f"\nMISSING VALUES PER COLUMN:\n{dict(missing[missing > 0])}" if missing.sum() > 0 else "\nMISSING VALUES: None"
            
            out.append(
                f"[{name}] - DATASET ({sample_label})\n"
                f"Total rows in file: {total_rows}\n"
                f"Columns ({len(cols)}): {cols}\n"
                f"Column dtypes: {dtypes}\n"
                f"{stats_full}"
                f"{cat_info}"
                f"{missing_info}\n"
                f"\nDATASET ROWS (sample):\n{all_rows}"
            )
        except Exception as e:
            out.append(f"[{name}]: error reading — {e}")
    result = "\n\n".join(out)
    _DATASET_CONTEXT_CACHE[key] = (now, result)
    return result


def _extract_code_from_payload(payload: dict) -> str:
    """Extract COMPLETE code from payload (could be in 'code', 'file', 'notebook', 'script', etc.). Extract EVERYTHING."""
    code_parts = []
    for key in ['code', 'file', 'notebook', 'script', 'python', 'cell', 'cells', 'source', 'content', 'text', 'data']:
        if key in payload:
            val = payload[key]
            if isinstance(val, str):
                code_parts.append(f"[{key}] - COMPLETE CODE:\n{val}")  # Full code, no truncation
            elif isinstance(val, list):
                code_parts.append(f"[{key}] - COMPLETE CODE:\n" + "\n".join(str(v) for v in val))  # Full list
            elif isinstance(val, dict):
                # If it's a dict (e.g., notebook structure), include full JSON
                code_parts.append(f"[{key}] - COMPLETE STRUCTURE:\n{json.dumps(val, indent=2, default=str)}")
    
    # Also check if payload itself is code-like (starts with import, def, etc.)
    payload_str = json.dumps(payload, indent=2, default=str)
    if any(payload_str.strip().startswith(prefix) for prefix in ['import ', 'def ', 'class ', 'from ', '#']):
        code_parts.append(f"[raw payload] - COMPLETE:\n{payload_str}")  # Full payload if code-like
    
    # Include entire payload as JSON for complete context
    code_parts.append(f"[FULL PAYLOAD JSON] - COMPLETE:\n{json.dumps(payload, indent=2, default=str)}")
    
    return "\n\n---\n\n".join(code_parts) if code_parts else ""


def _build_scoring_prompt(flag_code: str, flag_name: str, rubric: str, dataset_context: str, payload: dict) -> str:
    submission_text = json.dumps(payload, indent=2, default=str)[:6000]
    code_content = _extract_code_from_payload(payload)
    validation_questions = FLAG_VALIDATION_QUESTIONS.get(flag_code, [])
    questions_text = "\n".join(validation_questions) if validation_questions else "Evaluate based on the rubric."
    
    # Cap dataset context so total prompt stays under Groq message limit (personalized: columns, stats, sample rows)
    max_ctx = getattr(settings, "MAX_DATASET_CONTEXT_CHARS", None) or MAX_DATASET_CONTEXT_CHARS
    if len(dataset_context) > max_ctx:
        dataset_ctx_truncated = dataset_context[:max_ctx] + "\n\n[Truncated for API limit. Columns, stats and sample above are from the actual datasets.]"
    else:
        dataset_ctx_truncated = dataset_context
    
    prompt = f"""You are a STRICT evaluator for a datathon. Pass threshold is 7.5.0. No AI-generated or generic answers may pass.

CRITICAL RULES:
- AI-generated, generic, or template-like answers MUST score 0-4 and must NOT pass. If the submission could apply to any dataset or sounds like generic AI output, score 0-4.
- The submission MUST reference actual column names and/or values from train.csv and transactions_datathon_ready.csv (provided below). No column reference = max score 4.
- Only hyper-specific work that clearly uses THESE datasets (with column names, plausible numbers matching the stats) may score 7.5-10.
- Scoring bands: 0-3 = generic/AI/no dataset reference; 4-5 = weak dataset reference; 6-7 = dataset-specific but insufficient; 7.5-10 = clear, evidence-based, specific to our datasets only.

FLAG: {flag_name} (code: {flag_code})

RUBRIC: {rubric}

DETAILED VALIDATION QUESTIONS (answer each; if any "Required" fails, score ≤4):
{questions_text}

FINAL CHECK: Could this submission have been written without seeing our actual data? If YES, score 0-4.

DATASET CONTEXT (train.csv and transactions_datathon_ready.csv — columns, stats, sample; verify against these):
{dataset_ctx_truncated}

Verify every claim against the column names and statistics above. Only score 7.5+ if the submission is clearly tied to these datasets.

PARTICIPANT SUBMISSION (JSON):
{submission_text}
"""
    
    if code_content:
        prompt += f"""

CODE PROVIDED (COMPLETE CODE FILES - analyze ALL of it):
{code_content}

CODE ANALYSIS REQUIRED (check EVERY file):
- Does the code actually load/use the datasets (train.csv, transactions_datathon_ready.csv)?
- Does it reference actual column names from the FULL datasets?
- Does it perform the operations claimed in the submission?
- Is the code relevant to the flag requirement?
- Verify the code works with the exact dataset structure shown above.
"""
    
    prompt += """

EVALUATION PROCESS:
1. Answer each validation question. If any (Required) fails or submission looks AI-generated/generic, score 0-4.
2. If code is provided, verify it uses train.csv / transactions_datathon_ready.csv and actual column names.
3. Check: does the submission mention real column names and plausible numbers from our datasets? If not, score ≤4.
4. Only score 7.5-10 if work is clearly specific to our datasets and not generic. No AI-generated answers may score 7.5+.

STRICT: Pass threshold is 7.5. Generic/AI answers = 0-4. Weak dataset reference = 4-5. Strong but not enough = 6-7. Only hyper-specific, evidence-based work = 7.5-10.

Respond with exactly two lines:
Line 1: A single number between 0 and 10 (one decimal allowed), e.g. 7.5
Line 2: One short sentence (mention: dataset columns referenced, why score, any AI/generic concern).
"""
    
    return prompt


def _parse_score_and_feedback(text: str) -> tuple[float, str]:
    lines = [l.strip() for l in (text or "").strip().splitlines() if l.strip()]
    score = 0.0
    feedback = "No feedback."
    if lines:
        match = re.search(r"[\d.]+", lines[0])
        if match:
            score = max(0.0, min(10.0, float(match.group(0))))
        if len(lines) > 1:
            feedback = lines[1][:500]
    return score, feedback


def _score_with_gemini(
    api_key: str,
    flag_code: str,
    flag_name: str,
    rubric: str,
    dataset_context: str,
    payload: dict,
) -> tuple[Optional[float], str]:
    """Call Gemini; return (score, feedback) on success, (None, error_msg) on failure."""
    try:
        import google.generativeai as genai
    except ImportError:
        return None, "google-generativeai not installed."
    genai.configure(api_key=api_key)
    model_name = getattr(settings, "GEMINI_MODEL", "gemini-2.0-flash")
    # System: pass threshold 7.5; no AI-generated answers may pass
    system_instruction = "You are a very strict evaluator. Pass threshold is 7.5. AI-generated or generic answers must score 0-4 and never pass. Only hyper-specific work with actual column names from the provided datasets may score 7.5+."
    model = genai.GenerativeModel(model_name, system_instruction=system_instruction)
    prompt = _build_scoring_prompt(flag_code, flag_name, rubric, dataset_context, payload)
    last_error = None
    for attempt in range(2):
        try:
            response = model.generate_content(prompt)
            text = (response.text or "").strip()
            score, feedback = _parse_score_and_feedback(text)
            return score, feedback
        except Exception as e:
            last_error = e
            err_str = str(e).lower()
            if "429" in err_str or "quota" in err_str or "rate" in err_str:
                if attempt == 0:
                    time.sleep(2)
                    continue
                return None, "Gemini quota exceeded."
            return None, str(e)[:300]
    return None, str(last_error)[:300] if last_error else "Gemini failed."


# All models from Groq org limits: try in order (high TPM first) until one returns a score.
# Total effective capacity >> 1000–2000 RPD (when one hits limit or fails, next is tried).
GROQ_MODELS_FALLBACK = [
    "groq/compound",                # 70K TPM, 250 RPD
    "groq/compound-mini",           # 70K TPM, 250 RPD
    "meta-llama/llama-4-scout-17b-16e-instruct",  # 30K TPM, 1K RPD
    "meta-llama/llama-guard-4-12b",              # 15K TPM, 14.4K RPD
    "meta-llama/llama-prompt-guard-2-22m",       # 15K TPM, 14.4K RPD
    "meta-llama/llama-prompt-guard-2-86m",        # 15K TPM, 14.4K RPD
    "llama-3.3-70b-versatile",     # 12K TPM, 1K RPD
    "moonshotai/kimi-k2-instruct",  # 10K TPM, 1K RPD
    "moonshotai/kimi-k2-instruct-0905",          # 10K TPM, 1K RPD
    "openai/gpt-oss-120b",         # 8K TPM, 1K RPD
    "openai/gpt-oss-20b",          # 8K TPM, 1K RPD
    "openai/gpt-oss-safeguard-20b",# 8K TPM, 1K RPD
    "llama-3.1-8b-instant",        # 6K TPM, 14.4K RPD
    "meta-llama/llama-4-maverick-17b-128e-instruct",  # 6K TPM, 1K RPD
    "qwen/qwen3-32b",              # 6K TPM, 1K RPD
    "allam-2-7b",                  # 6K TPM, 7K RPD (if available; else skip)
]


def _score_with_groq(
    api_key: str,
    flag_code: str,
    flag_name: str,
    rubric: str,
    dataset_context: str,
    payload: dict,
    model: str | None = None,
) -> tuple[Optional[float], str]:
    """Call Groq with one model; return (score, feedback) on success, (None, error_msg) on failure."""
    prompt = _build_scoring_prompt(flag_code, flag_name, rubric, dataset_context, payload)
    model = model or getattr(settings, "GROQ_MODEL", "llama-3.3-70b-versatile")

    # Prefer official SDK (avoids Cloudflare 403/1010 on some networks)
    try:
        from groq import Groq
        client = Groq(api_key=api_key)
        # System: pass threshold 7.5; no AI-generated answers may pass
        system_msg = (
            "You are a very strict datathon evaluator. Pass threshold is 7.5.0. "
            "AI-generated or generic answers must score 0-4 and must NOT pass. "
            "Only submissions that are hyper-specific to the provided datasets (actual column names from train.csv and transactions_datathon_ready.csv, plausible numbers) may score 7.5-10. "
            "When in doubt, score lower."
        )
        resp = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_msg},
                {"role": "user", "content": prompt}
            ],
            max_tokens=200,
            temperature=0.1,  # Very low for consistent, strict scoring
        )
        text = (resp.choices or [None])[0].message.content if resp.choices else ""
        if text:
            score, feedback = _parse_score_and_feedback(text)
            return score, feedback
    except ImportError:
        pass
    except Exception as e:
        err = str(e).lower()
        if "403" in err or "1010" in err:
            logger.warning("Groq SDK failed (403/1010), trying urllib fallback: %s", str(e)[:200])
        else:
            logger.warning("Groq SDK error for model %s: %s", model, str(e)[:300])
            return None, str(e)[:300]

    # Fallback: urllib with browser User-Agent (helps with Cloudflare 1010)
    system_msg = "Strict evaluator. Pass threshold 7.5. AI-generated or generic answers must score 0-4 and never pass. Only dataset-specific work with actual column names may score 7.5+."
    body = json.dumps({
        "model": model,
        "messages": [
            {"role": "system", "content": system_msg},
            {"role": "user", "content": prompt}
        ],
        "max_tokens": 200,
        "temperature": 0.3,
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://api.groq.com/openai/v1/chat/completions",
        data=body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode())
        text = (data.get("choices") or [{}])[0].get("message", {}).get("content") or ""
        score, feedback = _parse_score_and_feedback(text)
        return score, feedback
    except urllib.error.HTTPError as e:
        body = e.read().decode() if e.fp else str(e)
        msg = f"Groq API error {e.code}: {body[:200]}"
        logger.warning("Groq urllib HTTPError: %s", msg)
        return None, msg
    except Exception as e:
        logger.warning("Groq urllib error: %s", str(e)[:300])
        return None, str(e)[:300]


def _score_with_groq_try_all(
    api_key: str,
    flag_code: str,
    flag_name: str,
    rubric: str,
    dataset_context: str,
    payload: dict,
) -> tuple[Optional[float], str]:
    """Try Groq models in order until one returns a score. Returns (score, feedback) or (None, last_error)."""
    models = getattr(settings, "GROQ_MODELS_FALLBACK", None) or GROQ_MODELS_FALLBACK
    primary = getattr(settings, "GROQ_MODEL", None)
    if primary and primary not in models:
        models = [primary] + [m for m in models if m != primary]
    last_error = ""
    for model in models:
        score, feedback = _score_with_groq(
            api_key=api_key,
            flag_code=flag_code,
            flag_name=flag_name,
            rubric=rubric,
            dataset_context=dataset_context,
            payload=payload,
            model=model,
        )
        if score is not None:
            return score, (feedback or "").strip() or f"(scored with {model})"
        last_error = feedback or ""
    logger.warning("Groq scoring failed for all models. Last error: %s", last_error[:400])
    return None, last_error


def _check_dataset_specificity(flag_code: str, payload: dict, dataset_context: str) -> tuple[bool, str]:
    """Programmatic check: verify submission mentions actual dataset columns/values. Returns (is_specific, reason)."""
    if not dataset_context or "file not found" in dataset_context.lower():
        return True, ""  # Skip check if datasets unavailable
    
    # Extract column names from dataset context (e.g. "Columns (8): ['a', 'b']" or "Columns: [...]")
    col_pattern = r"Columns\s*\(?\d*\)?\s*:\s*\[(.*?)\]"
    matches = re.findall(col_pattern, dataset_context)
    all_cols = []
    for m in matches:
        cols = [c.strip().strip("'\"") for c in m.split(",")]
        all_cols.extend(cols)
    all_cols = [c.lower() for c in all_cols if c]
    
    # Check payload text for column mentions
    payload_str = json.dumps(payload, default=str).lower()
    
    # All flags must reference actual dataset columns (including problem_statement)
    requires_cols = flag_code in (
        "problem_statement", "data_cleaning", "baseline_signal", "transactional_gain",
        "behavioral_heterogeneity", "temporal_awareness", "segment_sensitivity", "robustness", "key_insight",
    )
    
    if requires_cols and all_cols:
        # Check if at least one column is mentioned
        found_cols = [col for col in all_cols if col in payload_str]
        if not found_cols:
            return False, "Submission does not mention any dataset columns. Must reference actual columns from the datasets."
    
    return True, ""


def evaluate_flag(code: str, payload: dict, config: dict, context: dict | None = None) -> ValidationResult:
    """Score flag with Groq only. Pass only if score >= 7.5 (unlocks the flag). No AI-generated answers may pass."""
    context = context or {}
    groq_key = context.get("groq_api_key") or getattr(settings, "GROQ_API_KEY", None) or ""
    if not groq_key:
        return ValidationResult(
            False, None,
            "Scoring not configured. Set GROQ_API_KEY (free at https://console.groq.com).",
        )

    rubric = FLAG_RUBRICS.get(code) or config.get("rubric") or "Score this submission 0-10. Only dataset-specific work scores 7.5+; generic or AI-generated answers must score 0-4 and never pass."
    flag_name = config.get("name") or code.replace("_", " ").title()
    min_pass = float(config.get("min_score", 7.5))
    dataset_context = _get_dataset_context()

    # Programmatic check: ALL flags must reference actual dataset columns (including problem_statement)
    is_specific, reason = _check_dataset_specificity(code, payload, dataset_context)
    if not is_specific:
        return ValidationResult(False, 0.0, f"Validation failed: {reason}")

    score, feedback = _score_with_groq_try_all(
        api_key=groq_key,
        flag_code=code,
        flag_name=flag_name,
        rubric=rubric,
        dataset_context=dataset_context,
        payload=payload,
    )

    if score is None:
        msg = f"Sent for backend approval (Groq scoring failed: {feedback})."
        logger.warning("Flag %s AI review failed: %s", code, msg[:500])
        return ValidationResult(False, None, msg)
    passed = score >= min_pass
    return ValidationResult(
        passed=passed,
        score=score,
        feedback=f"Score: {score:.1f}/10. {'Pass' if passed else 'Fail'} (threshold {min_pass}). {feedback}",
    )
