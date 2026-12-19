"""How well does a job fit a profile? Plain, explainable keyword scoring (no AI, no cost, instant).

Score out of 100:
  * up to 45  - the job TITLE shares words with the person's headline / past roles / degrees
  * up to 40  - skills and certifications that appear in the job text (these are also returned, so the
                person can see WHY a job matched)
  * up to 10  - role words that appear anywhere in the description
  * 5         - the job is in the person's location
"""
import re

STOP = {
    "and", "the", "for", "with", "from", "that", "this", "you", "your", "our", "are", "will", "have", "has",
    "job", "work", "role", "position", "senior", "junior", "officer", "assistant", "manager", "lead", "intern",
    "uganda", "kampala", "ltd", "limited", "company", "organisation", "organization", "team", "all", "new", "per",
}
WORD = re.compile(r"[a-z0-9+#.]{2,}")


def words(text):
    return {w.strip(".") for w in WORD.findall(str(text or "").lower()) if w.strip(".") not in STOP and len(w.strip(".")) >= 3}


def _strings(items, *keys):
    out = []
    for i in items or []:
        if isinstance(i, str):
            out.append(i)
        elif isinstance(i, dict):
            out += [str(i.get(k) or "") for k in keys]
    return [s for s in out if s.strip()]


def profile_terms(profile):
    """What we know about the person, split by how it is matched."""
    role_text = [profile.headline] + _strings(profile.experience, "role") + _strings(profile.education, "degree")
    return {
        "role_words": words(" ".join(role_text)),
        "skills": list(dict.fromkeys(s.strip() for s in _strings(profile.skills) + _strings(profile.certifications) if s.strip())),
        "location": (profile.location or "").lower(),
    }


def profile_ready(terms):
    return bool(terms["role_words"] or terms["skills"])


def _has(text, phrase):
    """Whole-word / whole-phrase match, so 'java' does not match 'javascript'."""
    return re.search(r"(?<![a-z0-9])" + re.escape(phrase.lower()) + r"(?![a-z0-9])", text) is not None


def score_job(terms, job):
    title_words = words(job.title)
    text = f"{job.title} {job.description}".lower()
    score = 0
    if terms["role_words"]:
        hit = terms["role_words"] & title_words
        score += round(45 * min(1.0, len(hit) / max(1, min(len(terms["role_words"]), 3))))
        score += round(10 * min(1.0, len([w for w in terms["role_words"] if _has(text, w)]) / max(1, min(len(terms["role_words"]), 6))))
    matched = [s for s in terms["skills"] if _has(text, s)]
    if terms["skills"]:
        score += round(40 * min(1.0, len(matched) / max(1, min(len(terms["skills"]), 5))))
    loc = [p.strip() for p in terms["location"].split(",") if len(p.strip()) >= 3]
    if loc and any(p in (job.location or "").lower() for p in loc):
        score += 5
    return min(100, score), matched[:6]