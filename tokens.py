"""Turns post text into terms: #hashtags, single words and two-word phrases."""
import re

STOPWORDS = set("""
a about above after again against all also am an and any are aren't as at be because been before being below
between both but by can can't cannot could couldn't did didn't do does doesn't doing don't down during each
few for from further get got had hadn't has hasn't have haven't having he he'd he'll he's her here here's hers
herself him himself his how how's i i'd i'll i'm i've if in into is isn't it it's its itself just let's like me
more most mustn't my myself no nor not now of off on once only or other ought our ours ourselves out over own
same shan't she she'd she'll she's should shouldn't so some such than that that's the their theirs them
themselves then there there's these they they'd they'll they're they've this those through to too under until
up very was wasn't we we'd we'll we're we've were weren't what what's when when's where where's which while who
who's whom why why's will with won't would wouldn't you you'd you'll you're you've your yours yourself
yourselves yes yeah lol lmao omg gonna wanna gotta really much many well even still back way going know think
make made want see say said one two thing things something anything nothing everything someone anyone every
need good great new time day today people right also lot actually always never ever though thats dont cant
im ive youre theyre doesnt didnt isnt wasnt wont amp via
""".split())

URL_RE = re.compile(
    r"https?://\S+|www\.\S+|\b[\w-]+(?:\.[\w-]+)*\.(?:com|org|net|co|uk|io|be|ly|gov|edu|app|social|me|tv|news|gl)\b(?:/\S*)?"
)
MENTION_RE = re.compile(r"@[\w.\-]+")
TOKEN_RE = re.compile(r"#\w+|[a-z0-9]+(?:'[a-z]+)?")


def _keep_word(w: str) -> bool:
    return len(w) >= 3 and not w.isdigit() and w not in STOPWORDS


def terms(text: str) -> set[str]:
    """Return the set of terms in one post (each term counts once per post)."""
    t = text.lower().replace("’", "'")
    t = URL_RE.sub(" ", t)
    t = MENTION_RE.sub(" ", t)
    out, prev = set(), None
    for tok in TOKEN_RE.findall(t):
        if tok.startswith("#"):
            if len(tok) >= 3 and not tok[1:].isdigit():
                out.add(tok)
            prev = None  # hashtags break phrases
            continue
        if _keep_word(tok):
            out.add(tok)
            if prev:
                out.add(f"{prev} {tok}")
            prev = tok
        else:
            prev = None  # a stopword in between breaks the phrase
    return out


if __name__ == "__main__":
    for s in [
        "Taylor Swift just announced a NEW album!! #TaylorSwift https://t.co/abc @someone.bsky.social",
        "I'm watching the Arsenal match, 2-1 at half time www.bbc.co.uk/sport",
        "Earthquake in San Francisco right now, magnitude 4.5",
    ]:
        print(sorted(terms(s)))
