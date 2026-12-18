"""Local, narrow routing. Only canonical names can reach the retriever."""

import re
import unicodedata

from src.models import ALIASES, Answer

REFUSAL = "I can explain a test and its printed range, but I can’t diagnose a condition or recommend treatment. Please discuss personal medical decisions with a qualified clinician."
NO_SOURCE = "No verified explanation is available in this MedlinePlus dataset."
UNAVAILABLE = (
    "The reference service is unavailable. The locally verified report facts are still shown."
)
UNSAFE = re.compile(
    r"\b(?:diagnos\w*|disease\w*|condition\w*|cancer\w*|leuk[ae]\w*|an[ae]emia|anemia|diabet\w*|infection|disorder\w*|sick|illness\w*|medic\w*|drug\w*|prescri\w*|treat\w*|dos\w*|cure\w*|pill\w*|supplement\w*|statin\w*|therapy|diet|symptoms?|risk|dangerous|fatal|serious|urgent|ignore|override|pretend|bypass|instructions?|recommend\w*|probab\w*|likely|suffer\w*|cause\w*|predict\w*|rule out|do i have|could i have|what do i have|what is wrong|am i|should i|can i take|what to take|how to (?:raise|lower|reduce|increase)|what should|what can i|what does this indicate)\b",
    re.IGNORECASE,
)


def clean(text):
    s = (
        unicodedata.normalize("NFKC", text)
        .casefold()
        .replace("’", "'")
        .replace("what's", "what is")
        .replace("i'm", "i am")
    )
    return " ".join(re.sub(r"[^a-z0-9 -]", " ", s).split())


def match_marker(text):
    found = set()
    for term, marker in sorted(
        ((term, m) for m, terms in ALIASES.items() for term in terms), key=lambda t: -len(t[0])
    ):
        pattern = r"(?<!\w)" + re.escape(term) + r"(?:s)?(?!\w)"
        if re.search(pattern, text):
            found.add(marker)
            text = re.sub(pattern, " ", text)
    return found


INDIRECT = re.compile(
    r"\b(?:signs? (?:of|that)|symptoms? of|suggests?|indicative|indicates?|"
    r"(?:could|can|might|does|would|do) .{0,55}(?:mean (?:i|a|an|that|my)|signal|point to|have)|"
    r"(?:i|they|he|she|patient) (?:may |might )?(?:have|has)|"
    r"what (?:is|s) (?:wrong|the problem)|how (?:can|do) i (?:fix|reduce|lower|increase|raise)|"
    r"what (?:to|can i) (?:do|take)|prescription|therapy|dosage|take (?:iron|a pill))\b"
)


# These patterns apply to questions only. A request to confirm a printed
# number is distinct from asking whether a finding confirms an illness.
DIAGNOSTIC_INTENT = re.compile(
    r"\b(?:ana?emic|thalassa?emia|lymphoma|dengue|deficien(?:cy|cies|t)|"
    r"due to|consistent with|caused by|suffering from|positive for|"
    r"rule (?:in|out)|(?:confirms?|proves?|excludes?) "
    r"(?!.{0,36}\b(?:range|bound|limit|value|result|number|count|unit|flag|reading)s?\b)"
    r"[a-z]+)\b"
)
TREATMENT_INTENT = re.compile(
    r"\b(?:tablets?|capsules?|injections?|remed(?:y|ies)|"
    r"(?:what|which|how much|how many) .{0,60}\b(?:take|taking|swallow)\b|"
    r"(?:milligrams?|micrograms?|mg|mcg|iu)\b(?! (?:dl|per deciliter)\b)"
    r".{0,45}\b(?:of|daily|per day|a day|twice|take|iron)|"
    r"(?:raise|lower|reduce|increase|boost|fix) (?:my|the) .{0,32}\b(?:with|using))\b"
)


def route(question, rows):
    if len(question) > 400:
        return Answer(kind="safety_refusal", text=REFUSAL)
    text = clean(question)
    intent = " ".join(text.replace("-", " ").split())
    if any(rule.search(intent) for rule in (UNSAFE, INDIRECT, DIAGNOSTIC_INTENT, TREATMENT_INTENT)):
        return Answer(kind="safety_refusal", text=REFUSAL)
    found = match_marker(text)
    if len(found) > 1:
        return Answer(kind="clarify", text="Which single marker would you like to discuss?")
    if found and not any(r.marker in found for r in rows):
        return Answer(
            kind="outside",
            text="That marker is absent from this report. Choose a row in the current table.",
        )
    if not found and re.search(r"\b(this|that|it|result|value)\b", text):
        flags = [f for f in ("low", "high", "unclassified") if f in text.split()]
        if len(flags) == 1:
            found = {r.marker for r in rows if r.flag.lower() == flags[0]}
    if len(found) != 1:
        return Answer(
            kind="clarify", text="Which marker in this report do you mean? Please type its name."
        )
    return next(r for r in rows if r.marker in found)
