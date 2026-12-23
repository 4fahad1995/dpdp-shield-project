"""DPDP Shield v1: find, mask and score Indian personal data.
Usage: python detect.py dpdp_dev_messages.jsonl"""
import json, re, sys
from collections import Counter

# 1-to-1 digit swap, so character positions stay the same
DEV = str.maketrans("०१२३४५६७८९", "0123456789")

D = [[(i+j)%5 if i<5 and j<5 else 5+(i+j-5)%5 if i<5 else 5+(i-5-j)%5 if j<5 else (i-j)%5
      for j in range(10)] for i in range(10)]
P = [list(range(10)), [1,5,7,6,2,8,3,0,9,4]]
while len(P) < 8:
    P.append([P[1][x] for x in P[-1]])

def verhoeff(num):
    c = 0
    for i, x in enumerate(reversed(num)):
        c = D[c][P[i % 8][int(x)]]
    return c == 0

UPI = re.compile(r"(?<![\w.@-])[\w.-]{2,}@[a-z]{2,}(?![\w@]|\.[a-z])", re.I)
PAN = re.compile(r"(?<![A-Z0-9])[A-Z]{3}[ABCFGHJLPT][A-Z] ?\d{4} ?[A-Z](?![A-Z0-9])", re.I)
# Any 4th letter is accepted when the message mentions PAN (covers typos)
PAN_LOOSE = re.compile(r"(?<![A-Z0-9])[A-Z]{5} ?\d{4} ?[A-Z](?![A-Z0-9])", re.I)
PAN_WORD = re.compile(r"\bpan\b|पैन", re.I)
NUM = re.compile(r"(?<![\w+])\+?\d(?:[ -]?\d){8,17}(?!\w)")
# Spelled-out digits and letters (English and Hindi)
SPOKEN = {}
for group in ("zero one two three four five six seven eight nine",
              "शून्य एक दो तीन चार पाँच छह सात आठ नौ"):
    SPOKEN.update({w: str(i) for i, w in enumerate(group.split())})
SPOKEN.update({"पांच": "5", "छः": "6"})
SPOKEN.update(zip("ए बी सी डी ई एफ जी एच आई जे के एल एम एन ओ पी क्यू आर एस टी यू वी डब्ल्यू एक्स वाई जेड".split(),
                  "ABCDEFGHIJKLMNOPQRSTUVWXYZ"))
SPOKEN.update({"ज़ेड": "Z", "\u095bेड": "Z"})
TOKEN = re.compile(r"[^\s,.;:!?।\-]+")

def normalise(text):
    """Join runs of 4+ spoken characters. Also return each new character's old position."""
    runs, run = [], []
    for m in TOKEN.finditer(text):
        if m.group().lower() in SPOKEN:
            if run and text[run[-1].end():m.start()].strip(" -"):
                runs.append(run); run = []
            run.append(m)
        else:
            runs.append(run); run = []
    runs.append(run)
    out, spans, last = "", [], 0
    def keep(a, b):
        nonlocal out
        out += text[a:b]
        spans.extend((i, i+1) for i in range(a, b))
    for run in runs:
        if len(run) < 4: continue
        keep(last, run[0].start())
        for m in run:
            out += SPOKEN[m.group().lower()]
            spans.append((m.start(), m.end()))
        last = run[-1].end()
    keep(last, len(text))
    return out, spans

# The closest keyword before a number decides what it probably is
KEYS = re.compile(r"(?P<AADHAAR>aa?dh?a?ar|\buid\b|आधार)"
                  r"|(?P<BANK_ACCOUNT>account|\ba/c\b|\bacc\b|खाता|अकाउंट)"
                  r"|(?P<PHONE>\bph\b|phone|mobile|call|whatsapp|मोबाइल)"
                  r"|(?P<OTHER>order|\butr\b|tracking|invoice|txn|\bpnr\b|ऑर्डर|पीएनआर|रिटर्न|ओटीपी)", re.I)

def context(text, start):
    hits = list(KEYS.finditer(text[max(0, start-35):start]))
    return hits[-1].lastgroup if hits else None

def classify(raw, ctx):
    digits = re.sub(r"\D", "", raw)
    n = len(digits)
    mobile = (n == 10 and digits[0] in "6789") or (n == 12 and digits[:2] == "91" and digits[2] in "6789")
    if ctx == "BANK_ACCOUNT" and 9 <= n <= 18:
        return "BANK_ACCOUNT"
    if ctx == "AADHAAR" and n == 12:   # mask even if mistyped
        return "AADHAAR"
    if ctx == "OTHER":
        return None
    if n == 12 and digits[0] in "23456789" and verhoeff(digits) and not raw.startswith("+"):
        return "AADHAAR"
    # Indian landline: 0 + area code + number, only when a phone word is nearby
    if ctx == "PHONE" and n == 11 and digits[0] == "0":
        return "PHONE"
    if mobile:
        return "PHONE"
    # Long number with no clue: hide it anyway, without guessing what it is
    return "NUMBER" if 9 <= n <= 18 else None

def detect(text):
    t, spans = normalise(text.translate(DEV))
    found = []
    def add(kind, m):
        if not any(m.start() < e["end"] and m.end() > e["start"] for e in found):
            found.append({"type": kind, "start": m.start(), "end": m.end()})
    for m in UPI.finditer(t): add("UPI", m)
    for m in PAN.finditer(t): add("PAN", m)
    if PAN_WORD.search(t):
        for m in PAN_LOOSE.finditer(t): add("PAN", m)
    for m in NUM.finditer(t):
        kind = classify(m.group(), context(t, m.start()))
        if kind: add(kind, m)
    for e in found:   # map back to positions in the original message
        e["start"], e["end"] = spans[e["start"]][0], spans[e["end"]-1][1]
    return sorted(found, key=lambda e: e["start"])

def mask(text):
    """Return masked text and the token -> value map (keep the map local)."""
    vault, out, last, count = {}, "", 0, Counter()
    for e in detect(text):
        count[e["type"]] += 1
        token = f"<{e['type']}_{count[e['type']]}>"
        vault[token] = text[e["start"]:e["end"]]
        out += text[last:e["start"]] + token
        last = e["end"]
    return out + text[last:], vault

def score(path):
    tp, fp, fn, errors = Counter(), Counter(), Counter(), []
    for line in open(path, encoding="utf-8"):
        row = json.loads(line)
        gold = {(e["type"], e["start"], e["end"]) for e in row["entities"]}
        pred = {(e["type"], e["start"], e["end"]) for e in detect(row["text"])}
        for k, *_ in gold & pred: tp[k] += 1
        for k, *_ in pred - gold: fp[k] += 1
        for k, *_ in gold - pred: fn[k] += 1
        if gold != pred: errors.append((row["id"], row["text"]))
    print(f"{'type':14}{'recall':>8}{'precision':>11}{'n':>4}")
    for k in sorted(set(tp) | set(fp) | set(fn)):
        r = tp[k] / (tp[k]+fn[k]) if tp[k]+fn[k] else 0
        p = tp[k] / (tp[k]+fp[k]) if tp[k]+fp[k] else 0
        print(f"{k:14}{r:8.0%}{p:11.0%}{tp[k]+fn[k]:4}")
    rows = [json.loads(l) for l in open(path, encoding="utf-8")]
    gold_all = hidden = extra = 0
    for row in rows:
        pred = detect(row["text"])
        for g in row["entities"]:
            gold_all += 1
            hidden += any(p["start"] <= g["start"] and p["end"] >= g["end"] for p in pred)
        extra += sum(not any(p["start"] < g["end"] and g["start"] < p["end"]
                             for g in row["entities"]) for p in pred)
    print(f"hidden (any type): {hidden}/{gold_all}   harmless values masked: {extra}")
    for i, t in errors:
        print("CHECK", i, t)

if __name__ == "__main__":
    score(sys.argv[1])