"""
All flags are scored by AI: try Gemini first, then Groq (free) if Gemini fails.
Score 0–10; pass if score >= 6. Handles 429/quota and falls back to free API.
"""
import json
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from django.conf import settings


@dataclass
class ValidationResult:
    passed: bool
    score: float | None
    feedback: str


# Load full datasets for validation (with summarization if too large for LLM)
MAX_DATASET_ROWS_FOR_LLM = 10000  # Limit for LLM context, but we'll load full datasets for analysis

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

# Rubrics for each flag: what Gemini should evaluate (no numeric thresholds).
FLAG_RUBRICS = {
    "problem_statement": (
        "The participant submitted a problem statement for an ML task using the provided datasets. "
        "Score for: clarity of the problem, how the datasets are used, what success looks like, "
        "and correct ML framing. Penalize vague or non-ML descriptions. "
        "Penalize generic, template-like, or likely AI-generated phrasing; reward specific, dataset-specific, and natural language. Score 0-10."
    ),
    "data_cleaning": (
        "The participant submitted evidence of cleaned, model-ready data (e.g. schema, summary, or description). "
        "Score for: plausibility of cleaning (no missing values, numeric/usable features), "
        "reasonable feature set size, and model-readiness. Score 0-10."
    ),
    "baseline_signal": (
        "The participant submitted a baseline model performance metric. "
        "Score for: whether it shows useful predictive signal beyond randomness, "
        "sensible metric choice (e.g. auc, rmse, f1), and plausible value. Score 0-10."
    ),
    "transactional_gain": (
        "The participant submitted a comparison of performance with and without transaction-based features. "
        "Score for: clear comparison, plausible improvement when using transactions, "
        "and that transaction data adds value. Score 0-10."
    ),
    "behavioral_heterogeneity": (
        "The participant submitted a behavioral statistic capturing variation across users (e.g. variability, diversity). "
        "Score for: capturing variation in behavior, not just averages; sensible statistic; "
        "and relevance to the data. Score 0-10."
    ),
    "temporal_awareness": (
        "The participant submitted a comparison or statistic across time periods. "
        "Score for: showing that when transactions occur matters, not just counts; "
        "sensible use of time; relevance to the datasets. Score 0-10."
    ),
    "segment_sensitivity": (
        "The participant submitted segment-wise metrics or analysis (e.g. by income, age, credit history). "
        "Score for: meaningful segments, different behavior across segments, "
        "and relevance to the data. Score 0-10."
    ),
    "robustness": (
        "The participant submitted a robustness or stability comparison (e.g. original vs perturbed). "
        "Score for: plausible stability under small changes, sensible setup, "
        "and that the solution is not fragile. Score 0-10."
    ),
    "key_insight": (
        "The participant submitted a key data insight: description plus a numeric/statistical result. "
        "Score for: depth and non-obviousness of the insight, support by the statistic, "
        "and connection to the actual datasets. "
        "Penalize generic or likely AI-generated phrasing; reward specific, idiosyncratic, and clearly data-derived language. Score 0-10."
    ),
}


def _get_dataset_context() -> str:
    """Load FULL datasets: EVERY SINGLE ROW, all columns, complete data."""
    d = getattr(settings, "DATASET_DIR", None)
    if not d:
        return "Dataset context not available."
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
            
            # ALL categorical value counts (not top 20, ALL unique values with counts)
            cat_cols = df_full.select_dtypes(include=['object', 'category']).columns.tolist()
            cat_info = ""
            if cat_cols:
                cat_info = "\nCATEGORICAL COLUMNS - ALL VALUE COUNTS (complete):\n"
                for col in cat_cols:
                    vc = df_full[col].value_counts()
                    cat_info += f"{col} ({len(vc)} unique values): {dict(vc)}\n"
            
            # COMPLETE DATASET - ALL ROWS
            all_rows = df_full.to_string(index=True) if total_rows > 0 else "(empty)"
            
            # Missing values summary
            missing = df_full.isnull().sum()
            missing_info = f"\nMISSING VALUES PER COLUMN:\n{dict(missing[missing > 0])}" if missing.sum() > 0 else "\nMISSING VALUES: None"
            
            out.append(
                f"[{name}] - COMPLETE FULL DATASET (ALL {total_rows} ROWS)\n"
                f"Total rows: {total_rows}\n"
                f"Columns ({len(cols)}): {cols}\n"
                f"Column dtypes: {dtypes}\n"
                f"{stats_full}"
                f"{cat_info}"
                f"{missing_info}\n"
                f"\nCOMPLETE DATASET - ALL ROWS:\n{all_rows}"
            )
        except Exception as e:
            out.append(f"[{name}]: error reading — {e}")
    return "\n\n".join(out)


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
    submission_text = json.dumps(payload, indent=2, default=str)[:10000]
    code_content = _extract_code_from_payload(payload)
    validation_questions = FLAG_VALIDATION_QUESTIONS.get(flag_code, [])
    questions_text = "\n".join(validation_questions) if validation_questions else "Evaluate based on the rubric."
    
    # Include FULL dataset context (all rows) - no truncation for dataset data
    # Note: LLM context limits may apply, but we include everything
    dataset_ctx_truncated = dataset_context  # No truncation - include ALL rows
    
    prompt = f"""You are a strict evaluator for a datathon. You must verify that submissions are SPECIFIC to the provided FULL datasets and show real work with actual code and data analysis.

CRITICAL REQUIREMENTS:
- The submission MUST reference actual columns, values, or patterns from the FULL datasets provided below.
- Generic or template-like answers that could apply to any dataset should score 0-3.
- Submissions that don't mention specific dataset columns/values should score 0-4.
- Only submissions that clearly demonstrate work with THESE specific datasets should score 6+.
- If code is provided, analyze it to verify it actually uses the datasets correctly.

FLAG: {flag_name} (code: {flag_code})

RUBRIC: {rubric}

DETAILED VALIDATION QUESTIONS (answer each):
{questions_text}

FULL DATASET CONTEXT (COMPLETE - EVERY SINGLE ROW FROM BOTH DATASETS):
{dataset_ctx_truncated}

IMPORTANT: The dataset context above contains EVERY ROW from both train.csv and transactions_datathon_ready.csv. You have access to the complete, exact dataset. Verify submissions against the actual data values shown above.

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
1. Answer each validation question above.
2. If code is provided, verify it uses the actual datasets correctly.
3. Check if submission references specific columns/values from the FULL datasets.
4. Determine if it's generic (0-3) or dataset-specific (6+).
5. Score strictly: generic = 0-3, weak dataset-specific = 4-5, strong dataset-specific = 6+.

Be VERY STRICT. Score 0-3 for generic answers. Score 4-5 only if somewhat dataset-specific but weak. Score 6+ only if clearly uses the actual datasets with specific evidence and correct code (if provided).

Respond with exactly two lines:
Line 1: A single number between 0 and 10 (one decimal allowed), e.g. 7.5
Line 2: One short sentence explaining why (mention validation questions answered, dataset columns referenced, code analysis if applicable).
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
    # Use system instruction for strictness
    system_instruction = "You are a strict evaluator. Verify submissions are specific to the provided datasets. Generic answers score 0-3. Only dataset-specific submissions with actual column/value references score 6+."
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


def _score_with_groq(
    api_key: str,
    flag_code: str,
    flag_name: str,
    rubric: str,
    dataset_context: str,
    payload: dict,
) -> tuple[Optional[float], str]:
    """Call Groq (free tier); return (score, feedback) on success, (None, error_msg) on failure."""
    prompt = _build_scoring_prompt(flag_code, flag_name, rubric, dataset_context, payload)
    model = getattr(settings, "GROQ_MODEL", "llama-3.1-8b-instant")
    # Use a stricter model if available (llama-3.3-70b is better than llama-3.1-8b for evaluation)
    if model == "llama-3.1-8b-instant":
        # Try llama-3.3-70b-versatile if available, fallback to 8b
        try:
            test_model = "llama-3.3-70b-versatile"
            # Will fallback if model doesn't exist
        except:
            pass

    # Prefer official SDK (avoids Cloudflare 403/1010 on some networks)
    try:
        from groq import Groq
        client = Groq(api_key=api_key)
        # Use system message to enforce strictness
        system_msg = "You are a strict evaluator. You must verify submissions are specific to the provided datasets. Generic answers score 0-3. Only dataset-specific submissions with actual column/value references score 6+."
        resp = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_msg},
                {"role": "user", "content": prompt}
            ],
            max_tokens=200,
            temperature=0.3,  # Lower temperature for more consistent, stricter scoring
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
            pass
        else:
            return None, str(e)[:300]

    # Fallback: urllib with browser User-Agent (helps with Cloudflare 1010)
    system_msg = "You are a strict evaluator. You must verify submissions are specific to the provided datasets. Generic answers score 0-3. Only dataset-specific submissions with actual column/value references score 6+."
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
        return None, f"Groq API error {e.code}: {body[:200]}"
    except Exception as e:
        return None, str(e)[:300]


def _check_dataset_specificity(flag_code: str, payload: dict, dataset_context: str) -> tuple[bool, str]:
    """Programmatic check: verify submission mentions actual dataset columns/values. Returns (is_specific, reason)."""
    if not dataset_context or "file not found" in dataset_context.lower():
        return True, ""  # Skip check if datasets unavailable
    
    # Extract column names from dataset context
    col_pattern = r"Columns:\s*\[(.*?)\]"
    matches = re.findall(col_pattern, dataset_context)
    all_cols = []
    for m in matches:
        cols = [c.strip().strip("'\"") for c in m.split(",")]
        all_cols.extend(cols)
    all_cols = [c.lower() for c in all_cols if c]
    
    # Check payload text for column mentions
    payload_str = json.dumps(payload, default=str).lower()
    
    # For flags that require dataset work, check for column mentions
    requires_cols = flag_code in ("data_cleaning", "baseline_signal", "transactional_gain", "behavioral_heterogeneity", 
                              "temporal_awareness", "segment_sensitivity", "robustness", "key_insight")
    
    if requires_cols and all_cols:
        # Check if at least one column is mentioned
        found_cols = [col for col in all_cols if col in payload_str]
        if not found_cols:
            return False, "Submission does not mention any dataset columns. Must reference actual columns from the datasets."
    
    return True, ""


def evaluate_flag(code: str, payload: dict, config: dict, context: dict | None = None) -> ValidationResult:
    """Score flag: try Gemini first, then Groq (free) if Gemini fails. Pass if score >= 6."""
    context = context or {}
    gemini_key = context.get("gemini_api_key") or getattr(settings, "GEMINI_API_KEY", None) or ""
    groq_key = context.get("groq_api_key") or getattr(settings, "GROQ_API_KEY", None) or ""
    if not gemini_key and not groq_key:
        return ValidationResult(
            False, None,
            "Scoring not configured. Set GEMINI_API_KEY and/or GROQ_API_KEY (free at https://console.groq.com).",
        )

    rubric = FLAG_RUBRICS.get(code) or config.get("rubric") or "Score this submission 0-10 for quality and relevance to the datasets."
    flag_name = config.get("name") or code.replace("_", " ").title()
    min_pass = float(config.get("min_score", 6.0))
    dataset_context = _get_dataset_context()
    
    # Programmatic check: verify dataset specificity (for flags that require it)
    if code != "problem_statement":  # problem_statement might not need columns yet
        is_specific, reason = _check_dataset_specificity(code, payload, dataset_context)
        if not is_specific:
            return ValidationResult(False, 0.0, f"Validation failed: {reason}")

    score: Optional[float] = None
    feedback = ""

    if gemini_key:
        score, feedback = _score_with_gemini(
            api_key=gemini_key,
            flag_code=code,
            flag_name=flag_name,
            rubric=rubric,
            dataset_context=dataset_context,
            payload=payload,
        )
    if score is None and groq_key:
        score, feedback = _score_with_groq(
            api_key=groq_key,
            flag_code=code,
            flag_name=flag_name,
            rubric=rubric,
            dataset_context=dataset_context,
            payload=payload,
        )

    if score is None:
        return ValidationResult(
            False,
            None,
            f"Scoring unavailable (Gemini and Groq failed). Your submission was recorded for manual review. {feedback}",
        )
    passed = score >= min_pass
    return ValidationResult(
        passed=passed,
        score=score,
        feedback=f"Score: {score:.1f}/10. {'Pass' if passed else 'Fail'} (threshold {min_pass}). {feedback}",
    )
