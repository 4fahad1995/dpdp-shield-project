"""Chat history + vector store (masked text only) and the delete button.
Usage: python src/store.py show USER_ID
       python src/store.py delete USER_ID"""
import json, sqlite3, sys, uuid
from contextlib import contextmanager
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "logs"
HISTORY = ("history.db", "history", "user_id TEXT, question TEXT, answer TEXT")
VECTORS = ("vectors.db", "vectors", "user_id TEXT, text TEXT, vector TEXT")
_model = None

@contextmanager
def open_db(spec):
    name, table, columns = spec
    DATA.mkdir(exist_ok=True)
    db = sqlite3.connect(DATA / name)
    db.execute("PRAGMA secure_delete = ON")   # overwrite deleted rows on disk
    try:
        with db:
            db.execute(f"CREATE TABLE IF NOT EXISTS {table}({columns})")
            yield db
    finally:
        db.close()

def embed_text(text):
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        _model = SentenceTransformer("all-MiniLM-L6-v2")
    return _model.encode(text).tolist()

def save(user_id, question, answer, embed=embed_text):
    vector = json.dumps(embed(question))
    with open_db(HISTORY) as db:
        db.execute("INSERT INTO history VALUES (?,?,?)", (user_id, question, answer))
    with open_db(VECTORS) as db:
        db.execute("INSERT INTO vectors VALUES (?,?,?)", (user_id, question, vector))

def count(user_id):
    out = {}
    for spec in (HISTORY, VECTORS):
        with open_db(spec) as db:
            out[spec[1]] = db.execute(
                f"SELECT COUNT(*) FROM {spec[1]} WHERE user_id = ?", (user_id,)).fetchone()[0]
    return out

def delete_user(user_id):
    before = count(user_id)
    for spec in (HISTORY, VECTORS):
        with open_db(spec) as db:
            db.execute(f"DELETE FROM {spec[1]} WHERE user_id = ?", (user_id,))
    kept = 0
    if (DATA / "audit.db").exists():
        db = sqlite3.connect(DATA / "audit.db")
        with db:
            kept = db.execute("UPDATE audit SET user_id = ? WHERE user_id = ?",
                              ("deleted-" + uuid.uuid4().hex[:8], user_id)).rowcount
        db.close()
    remaining = count(user_id)
    return {"deleted": before, "remaining": remaining,
            "audit_rows_kept": kept,
            "why_kept": "Demo choice: data types only, user ID replaced, for audit history",
            "verified": not any(remaining.values())}

if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("show", "delete"):
        sys.exit(__doc__)
    action = count if sys.argv[1] == "show" else delete_user
    print(json.dumps(action(sys.argv[2]), indent=2))