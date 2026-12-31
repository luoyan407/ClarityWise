"""Local phrasing rules and validation for user-supplied review suggestions."""

import re
from multipath import clean

RULES = {
    "due to the fact that": "because",
    "owing to the fact that": "because",
    "in light of the fact that": "because",
    "in spite of the fact that": "although",
    "in the event that": "if",
    "in order to": "to",
    "so as to": "to",
    "at the present time": "now",
    "at this point in time": "now",
    "in the near future": "soon",
    "on a daily basis": "daily",
    "prior to": "before",
    "subsequent to": "after",
    "in the absence of": "without",
    "in close proximity to": "near",
    "a large number of": "many",
    "a small number of": "a few",
    "the vast majority of the": "most of the",
    "the vast majority of": "most",
    "the majority of the": "most of the",
    "the majority of": "most",
    "in the present study": "in this study",
    "in the current study": "in this study",
    "for the purpose of": "for",
    "is able to": "can",
    "are able to": "can",
    "has the ability to": "can",
    "have the ability to": "can",
    "was able to": "could",
    "were able to": "could",
    "is indicative of": "indicates",
    "are indicative of": "indicate",
    "provides an explanation for": "explains",
    "make use of": "use",
    "made use of": "used",
    "making use of": "using",
    "utilize": "use",
    "utilizes": "uses",
    "utilized": "used",
    "utilizing": "using",
    "demonstrated that": "showed that",
    "conducted an analysis of": "analyzed",
    "performed an analysis of": "analyzed",
    "carried out an analysis of": "analyzed",
    "conducted an evaluation of": "evaluated",
    "performed a comparison of": "compared",
    "a total of (?=\\d)": "",
    "it is worth noting that ": "",
    "it should be noted that ": "",
    "it is important to note that ": "",
    "in order for": "for",
}
PATTERN = re.compile(r"\b(?:" + "|".join(RULES) + r")\b", re.I)


def suggest(original):
    edits = []

    def swap(m):
        word = m[0]
        new = RULES.get(word.lower(), "")
        if word[0].isupper() and new:
            new = new[0].upper() + new[1:]
        edits.append(
            "Use “" + new + "” for “" + word + "”." if new else "Remove “" + word.strip() + "”."
        )
        return new

    revised = PATTERN.sub(swap, original)
    if revised and original[0].isupper():
        revised = revised[0].upper() + revised[1:]
    if edits:
        return clean(revised), " ".join(edits), True
    if len(original.split()) > 35:
        return "", "This sentence is long. Consider splitting it where the main claim ends.", False
    return "", "", False


def validate(doc, index, items):
    if not isinstance(items, list) or not 0 < len(items) <= 100:
        raise ValueError("Paste a JSON array with 1 to 100 suggestions.")
    result = {}
    for item in items:
        k = item["id"]
        if k not in index or k in result:
            raise ValueError("Unknown or repeated sentence. Copy a fresh prompt for this project.")
        r = index[k]
        base, _ = doc.tokens(r.raw)
        text = clean(item["revision"])
        if text == base:
            continue
        if re.findall(r"\d+(?:\.\d+)?", text) != re.findall(r"\d+(?:\.\d+)?", base):
            raise ValueError("A suggestion changed numbers or protected items. Check " + r.raw[:90])
        if doc.legacy:
            import multipath

            multipath.restore(text, r.raw)
        else:
            doc.restore(text, r.raw)
        result[k] = [text, clean(item.get("reason", ""))[:450], False]
    return result
