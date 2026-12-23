"""Mask -> send to the LLM -> restore -> log (data types only).
Usage: python src/proxy.py "my PAN is BNZPM2501F, draft an update request" [--dry-run] [--user=ID]
       python src/proxy.py --chat [--dry-run] [--user=ID]"""
import json, os, sqlite3, sys, urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from detect import mask
from chat import mask_conversation
from store import save, embed_text

ROOT = Path(__file__).resolve().parent.parent
URL = "https://integrate.api.nvidia.com/v1/chat/completions"
SYSTEM = ("Some personal details are replaced by placeholders like <PAN_1>. "
          "Copy placeholders exactly when you need them. Do not guess their values.")

def load_env():
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8-sig").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip("\"'"))

def call_llm(prompt):
    for max_tokens in (4096, 8192):   # reasoning models can use up the first budget
        body = {"model": os.environ["LLM_MODEL"], "max_tokens": max_tokens,
                "messages": [{"role": "system", "content": SYSTEM}] + (
                    prompt if isinstance(prompt, list)
                    else [{"role": "user", "content": prompt}])}
        req = urllib.request.Request(URL, json.dumps(body).encode(), {
            "Authorization": "Bearer " + os.environ["NVIDIA_API_KEY"],
            "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=180) as res:
            choice = json.load(res)["choices"][0]
        answer = choice["message"].get("content")
        if answer:
            return answer
    raise RuntimeError("Model returned an empty answer twice")

def log(user_id, destination, purpose, vault, status):
    (ROOT / "logs").mkdir(exist_ok=True)
    types = Counter(token[1:-1].rsplit("_", 1)[0] for token in vault)
    db = sqlite3.connect(ROOT / "logs" / "audit.db")
    with db:
        db.execute("CREATE TABLE IF NOT EXISTS audit(time TEXT, user_id TEXT, "
                   "destination TEXT, purpose TEXT, masked_types TEXT, status TEXT)")
        db.execute("INSERT INTO audit VALUES (?,?,?,?,?,?)",
                   (datetime.now(timezone.utc).isoformat(), user_id, destination,
                    purpose, json.dumps(types), status))
    db.close()

def ask(message, user_id="demo_user", purpose="chat", llm=call_llm, embed=embed_text):
    safe, vault = mask(message)          # vault stays in memory, never saved
    status = "failed"
    try:
        answer = llm(safe)
        save(user_id, safe, answer, embed)   # masked text only
        status = "ok"
    finally:
        log(user_id, os.environ.get("LLM_MODEL", "unknown"), purpose, vault, status)
    for token, value in vault.items():
        answer = answer.replace(token, value)
    return safe, answer

class Chat:
    """A conversation whose turns are masked together. Values never leave memory."""
    def __init__(self, user_id="demo_user", llm=call_llm, embed=embed_text):
        self.user_id, self.llm, self.embed = user_id, llm, embed
        self.raw, self.replies, self.tokens = [], [], {}   # tokens: value -> placeholder

    def masked_history(self):
        safe = []
        for text, spans in zip(self.raw, mask_conversation(self.raw)):
            for start, end, kind in reversed(spans):
                value = text[start:end]
                if value not in self.tokens:
                    n = 1 + sum(t.startswith(f"<{kind}_") for t in self.tokens.values())
                    self.tokens[value] = f"<{kind}_{n}>"
                text = text[:start] + self.tokens[value] + text[end:]
            safe.append(text)
        return safe

    def send(self, message, dry_run=False):
        self.raw.append(message)
        safe = self.masked_history()
        if dry_run:
            return safe[-1], None
        history = []
        for i, text in enumerate(safe):
            history.append({"role": "user", "content": text})
            if i < len(self.replies):
                history.append({"role": "assistant", "content": self.replies[i]})
        used = {t: v for v, t in self.tokens.items()}
        status = "failed"
        try:
            answer = self.llm(history)
            save(self.user_id, safe[-1], answer, self.embed)   # masked text only
            status = "ok"
        except Exception:
            self.raw.pop()
            raise
        finally:
            log(self.user_id, os.environ.get("LLM_MODEL", "unknown"), "chat", used, status)
        self.replies.append(answer)
        for token, value in used.items():
            answer = answer.replace(token, value)
        return safe[-1], answer

def chat_loop(user_id, dry_run):
    session = Chat(user_id)
    print("Type a message, or 'exit' to stop.")
    while True:
        message = input("YOU   : ").strip()
        if message.lower() == "exit":
            break
        if not message:
            continue
        safe, answer = session.send(message, dry_run)
        print("SENT  :", safe)
        if answer:
            print("ANSWER:", answer)

if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    user = next((a[7:] for a in sys.argv if a.startswith("--user=")), "demo_user")
    if "--chat" in sys.argv:
        load_env()
        chat_loop(user, "--dry-run" in sys.argv)
        sys.exit()
    if not args:
        sys.exit(__doc__)
    if "--dry-run" in sys.argv:
        print("SENT  :", mask(args[0], user_id=user)[0])
    else:
        load_env()
        safe, answer = ask(args[0], user_id=user)
        print("SENT  :", safe)
        print("ANSWER:", answer)