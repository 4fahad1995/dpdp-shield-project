"""Mask personal data split across a conversation.
Usage: python src/chat.py data/conversations.txt
File format: one message per line, blank line between conversations,
mark every piece that must be hidden like [[4512]]."""
import re, sys
from detect import detect, normalise, context, verhoeff, DEV, KEYS, PAN_WORD, SPOKEN, TOKEN

WINDOW = 4   # how many earlier messages give context
FRAGMENT = re.compile(r"(?<![A-Za-z0-9])(?:\d{3,}|[A-Za-z]{5}(?=\s*$)|\d{4}[A-Za-z])(?![A-Za-z0-9])")

# Extra things worth hiding inside a chat
IFSC = re.compile(r"(?<![A-Za-z0-9])[A-Z]{4}0[A-Z0-9]{6}(?![A-Za-z0-9])", re.I)
DOB = re.compile(r"(?:\bdob\b|date of birth|जन्म)\D{0,12}?(\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4})", re.I)
PAN_LETTERS = re.compile(r"(?<![A-Za-z0-9])[A-Z]{5}(?![A-Za-z0-9])")
NUMBER_WORD = re.compile(r"\bnumber\b|\b(?:mera|naya|alternate|ka) no\b|\bsim\b|\bupi\b|\bgpay\b|\botp\b|नंबर", re.I)

# Shapes that only count as sensitive when a label is nearby
SPACED = re.compile(r"(?<!\w)(?:[A-Z0-9] ){2,}[A-Z0-9](?!\w)")   # B N Z P M
GROUPS = re.compile(r"(?<!\w)\d{2,}(?:[ -]\d{2,})+(?!\w)")      # 11 22 33
HANDLE = re.compile(r"(?<![\w.])@[a-z]{2,}(?![\w.])", re.I)      # @okaxis
USERNAME = re.compile(r"^\s*((?=\S*[a-z])(?=\S*[._\d])[a-z0-9._-]{3,})\s*$", re.I)

def spoken_runs(text):
    """Two or more number words in a row, such as 'nine eight two'."""
    run = []
    for m in list(TOKEN.finditer(text)) + [None]:
        if m and m.group().lower() in SPOKEN:
            run.append(m)
            continue
        if len(run) >= 2:
            yield run[0].start(), run[-1].end()
        run = []

def has_label(text):
    if NUMBER_WORD.search(text):
        return True
    return bool(PAN_WORD.search(text)) or any(m.lastgroup != "OTHER" for m in KEYS.finditer(text))

def fragments(text):
    """Number or PAN pieces that the single-message detector did not catch."""
    t, spans = normalise(text.translate(DEV))
    done = detect(text)
    out = []
    for m in FRAGMENT.finditer(t):
        start, end = spans[m.start()][0], spans[m.end()-1][1]
        if context(t, m.start()) == "OTHER":
            continue
        if any(start < e["end"] and end > e["start"] for e in done):
            continue
        out.append({"start": start, "end": end, "value": m.group()})
    return out

def mask_conversation(messages):
    """Return, for each message, the (start, end, type) spans to hide."""
    hidden = [{(e["start"], e["end"], e["type"]) for e in detect(m)} for m in messages]
    pieces = [(i, f) for i, m in enumerate(messages) for f in fragments(m)]
    # Rule 1: a label now or recently, or a message that is only digits
    for i, f in pieces:
        recent = messages[max(0, i-WINDOW):i+1]
        bare = not re.sub(r"[\d\s.,-]", "", messages[i].translate(DEV))
        if any(has_label(m) for m in recent) or (bare and len(f["value"]) >= 4):
            hidden[i].add((f["start"], f["end"], "PART"))
    for i, m in enumerate(messages):
        hidden[i] |= {(x.start(), x.end(), "IFSC") for x in IFSC.finditer(m)}
        hidden[i] |= {(x.start(1), x.end(1), "DOB") for x in DOB.finditer(m)}
        if any(PAN_WORD.search(p) for p in messages[max(0, i-WINDOW):i+1]):
            for x in PAN_LETTERS.finditer(m):
                if not any(x.start() < end and x.end() > start for start, end, _ in hidden[i]):
                    hidden[i].add((x.start(), x.end(), "PART"))
    for i, m in enumerate(messages):
        recent = messages[max(0, i-WINDOW):i+1]
        extra = []
        if any(has_label(p) for p in recent):
            extra += [x.span() for rx in (SPACED, GROUPS) for x in rx.finditer(m.translate(DEV))]
            extra += list(spoken_runs(m))
        # split UPI ID: the @handle, and the username sent just before it
        extra += [x.span() for x in HANDLE.finditer(m)]
        name = USERNAME.match(m)
        if name and i+1 < len(messages) and HANDLE.match(messages[i+1].strip()):
            extra.append(name.span(1))
        for a, b in extra:
            if context(m, a) != "OTHER" and not any(x <= a and y >= b for x, y, _ in hidden[i]):
                hidden[i].add((a, b, "PART"))
    # Rule 2: nearby pieces that join into a valid Aadhaar, even with no label
    for a in range(len(pieces)):
        joined = ""
        for b in range(a, len(pieces)):
            if pieces[b][0] - pieces[a][0] > WINDOW or not pieces[b][1]["value"].isdigit():
                break
            joined += pieces[b][1]["value"]
            if len(joined) == 12 and joined[0] in "23456789" and verhoeff(joined):
                for i, f in pieces[a:b+1]:
                    hidden[i].discard((f["start"], f["end"], "PART"))
                    hidden[i].add((f["start"], f["end"], "AADHAAR_PART"))
    return [merge(h) for h in hidden]

def merge(spans):
    """Join overlapping spans so masking never cuts a token in half."""
    out = []
    for start, end, kind in sorted(spans):
        if out and start < out[-1][1]:
            out[-1] = (out[-1][0], max(end, out[-1][1]), out[-1][2])
        else:
            out.append((start, end, kind))
    return out

def apply(text, spans):
    for start, end, kind in reversed(spans):
        text = text[:start] + f"<{kind}>" + text[end:]
    return text

def load(path):
    blocks = open(path, encoding="utf-8-sig").read().strip().split("\n\n")
    for block in blocks:
        chat, gold = [], []
        for line in block.splitlines():
            text, spans, last = "", [], 0
            for m in re.finditer(r"\[\[(.+?)\]\]", line):
                text += line[last:m.start()]
                spans.append((len(text), len(text) + len(m[1])))
                text += m[1]
                last = m.end()
            chat.append(text + line[last:])
            gold.append(spans)
        yield chat, gold

def score(path):
    total, chats = 0, 0
    result = {"one message at a time": [0, 0], "whole conversation": [0, 0]}
    for n, (chat, gold) in enumerate(load(path), 1):
        chats += 1
        single = [[(e["start"], e["end"], e["type"]) for e in detect(m)] for m in chat]
        for name, preds in (("one message at a time", single),
                            ("whole conversation", mask_conversation(chat))):
            for text, g, p in zip(chat, gold, preds):
                for s, e in g:
                    ok = any(a <= s and b >= e for a, b, _ in p)
                    result[name][0] += ok
                    if not ok and name == "whole conversation":
                        print(f"LEAK chat {n}: {text}")
                result[name][1] += sum(not any(a < e and b > s for s, e in g) for a, b, _ in p)
        total += sum(len(g) for g in gold)
    print(f"\n{chats} conversations, {total} pieces to hide")
    for name, (ok, extra) in result.items():
        print(f"{name:24} hidden {ok}/{total}   harmless values masked: {extra}")

if __name__ == "__main__":
    score(sys.argv[1])