"""Compare detect.py with Microsoft Presidio on one labelled file.
Usage: python src/compare.py data/dpdp_batch3_messages.jsonl"""
import json, sys
from collections import Counter
from presidio_analyzer import AnalyzerEngine
from presidio_analyzer.nlp_engine import NlpEngineProvider
from presidio_analyzer.predefined_recognizers import (InAadhaarRecognizer,
    InPanRecognizer, PhoneRecognizer)
from detect import detect

nlp = NlpEngineProvider(nlp_configuration={"nlp_engine_name": "spacy",
      "models": [{"lang_code": "en", "model_name": "en_core_web_sm"}]}).create_engine()
engine = AnalyzerEngine(nlp_engine=nlp, supported_languages=["en"])
engine.registry.add_recognizer(InAadhaarRecognizer())   # off by default
engine.registry.add_recognizer(InPanRecognizer())       # off by default
engine.registry.remove_recognizer("PhoneRecognizer")
engine.registry.add_recognizer(PhoneRecognizer(supported_regions=["IN"]))

NAMES = {"IN_AADHAAR": "AADHAAR", "IN_PAN": "PAN", "PHONE_NUMBER": "PHONE",
         "US_BANK_NUMBER": "BANK_ACCOUNT"}   # no built-in UPI type

def presidio(text):
    return [{"type": NAMES[r.entity_type], "start": r.start, "end": r.end}
            for r in engine.analyze(text=text, language="en", entities=list(NAMES))]

def covers(a, b):   # same type and a hides all of b
    return a["type"] == b["type"] and a["start"] <= b["start"] and a["end"] >= b["end"]

rows = [json.loads(l) for l in open(sys.argv[1], encoding="utf-8")]
total = Counter(e["type"] for r in rows for e in r["entities"])
results = {}
for name, fn in (("ours", detect), ("presidio", presidio)):
    hit, false = Counter(), 0
    for r in rows:
        pred = fn(r["text"])
        for g in r["entities"]:
            hit[g["type"]] += any(covers(p, g) for p in pred)
        false += sum(not any(covers(p, g) for g in r["entities"]) for p in pred)
    results[name] = (hit, false)

print(f"{'type':14}{'ours':>8}{'presidio':>10}")
for k in sorted(total):
    print(f"{k:14}" + "".join(f"{f'{results[n][0][k]}/{total[k]}':>{w}}" for n, w in (("ours", 8), ("presidio", 10))))
print(f"{'ALL':14}{sum(results['ours'][0].values()):>5}/{sum(total.values())}{sum(results['presidio'][0].values()):>7}/{sum(total.values())}")
print(f"{'false alarms':14}{results['ours'][1]:>8}{results['presidio'][1]:>10}")