# DPDP Shield

A privacy layer that masks Indian personal data before a message reaches an LLM.

## What it does
- Detects Aadhaar, PAN, phone, UPI ID and bank account numbers in English, Hindi and Hinglish
- Sends only placeholders (such as `<PAN_1>`) to the model, then restores the values locally
- Keeps an audit log with data types, destination, purpose and time, never raw values
- Deletes a user's chat history and vectors, and prints a receipt

## Run it
    pip install sentence-transformers
    python src/proxy.py "my PAN is BNZPM2501F, write a mail to my bank" --dry-run
	pip install presidio-analyzer
	python -m spacy download en_core_web_sm

For real calls, create `.env` with `NVIDIA_API_KEY` and `LLM_MODEL`, then:

    python src/proxy.py "your message" --user=u1
    python src/store.py delete u1

## Results
Each batch was scored once before the rules were changed to fit it.

| Batch | Messages | First-run correct | False alarms |
|---|---|---|---|
| 1 | 20 | 11 of 13 | 0 |
| 2 | 20 | 21 of 22 | 1 |
| 3 (harder) | 25 | 13 of 27 | 1 |

On batch 3's first run, Presidio (small English model, Indian recognisers on) got 12 of 27 with 12 false alarms.

After fixes, batch 3 has 26 of 27 values hidden, with 2 harmless numbers also masked. The rules were tuned on these messages, so this is not a measure of accuracy on new ones.

    python src/detect.py data/dpdp_batch3_messages.jsonl
    python src/compare.py data/dpdp_batch3_messages.jsonl

## Limitations
- Names, addresses, emails and dates of birth are not masked, so they can reach the model and be stored
- Unclear long numbers are masked as `<NUMBER_1>`, which can also hide order or transaction IDs
- A mistyped PAN with no "PAN" nearby can be missed
- The test set is small and synthetic
- Deletion covers this project's own stores, not anything the LLM provider keeps
- Audit rows are kept under a random ID. This is a demo choice, not legal advice or a compliance claim
- Command-line only for now
