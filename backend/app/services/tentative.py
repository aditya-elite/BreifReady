"""English clause-level modality checks shared by proposed and local items."""
import re
from app.services.textnorm import normalise

HEDGE = re.compile(r"\b(?:maybe|perhaps|if possible|ideally|could|might|nice[ -]to[ -]have|not sure|we(?: are|'re) thinking)\b")
# Keep 'if possible, add X' together. Split only at a new decision.
BOUNDARY = re.compile(
    r"[.!?;\u0964]+(?=\s|$)|\n+|\b(?:but|however|whereas|yet)\b|"
    r"(?:,\s*|\band\s+)(?=(?:maybe|perhaps|ideally|if possible|we |i |(?:[\w-]+ ){1,4}(?:must|shall|is required|could|might)\b))"
)
def tentative_only(source, quotes, title):
    parts=[]
    for raw in BOUNDARY.split(source.casefold()):
        part=normalise(raw).strip(" ,.")
        if not part: continue
        if parts and HEDGE.fullmatch(parts[-1]):
            parts[-1]+=" "+part
        else:
            parts.append(part)
    terms=set(normalise(title).split())-set("a an the add include build create we need and must is".split())
    for q in quotes:
        needle=normalise(q).strip(" ,.")
        matches=[p for p in parts if needle and needle in p]
        if not matches:
            matches=[p for p in parts if p in needle and terms.intersection(p.split())] or [needle]
        # An unrelated clear quote cannot rescue a tentative feature.
        if any(not HEDGE.search(p) and (not terms or any(
                re.search(r"\b"+re.escape(word)+r"\b", p) for word in terms
        )) for p in matches):
            return False
    return bool(quotes) and any(HEDGE.search(p) and any(normalise(q).strip(" ,.") in p or p in normalise(q) for q in quotes) for p in parts)
