import re


STOPWORDS = {
    "a",
    "an",
    "and",
    "or",
    "the",
    "to",
    "for",
    "of",
    "in",
    "on",
    "with",
    "using",
    "is",
    "are",
    "be",
    "as",
    "at",
    "by",
    "from",
    "that",
    "this",
    "will",
    "can",
}


def _tokenize(text: str) -> set[str]:
    tokens = re.findall(r"[a-zA-Z][a-zA-Z0-9+.#-]{1,}", text.lower())
    return {token for token in tokens if token not in STOPWORDS and len(token) > 2}


def calculate_ats_score(resume_text: str, job_description: str) -> dict:
    resume_tokens = _tokenize(resume_text)
    jd_tokens = _tokenize(job_description)

    if not jd_tokens:
        return {"ats_score": 0, "matched_keywords": [], "missing_keywords": []}

    matched = sorted(resume_tokens.intersection(jd_tokens))
    missing = sorted(jd_tokens.difference(resume_tokens))
    score = int(round((len(matched) / len(jd_tokens)) * 100))

    return {
        "ats_score": score,
        "matched_keywords": matched,
        "missing_keywords": missing,
    }
