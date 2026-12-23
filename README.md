# DPDP Shield
 
A prototype privacy layer that masks Indian personal data before it reaches an LLM, including data split across several chat messages.
 
## What it does
- Detects Aadhaar, PAN, phone, UPI ID and bank account numbers in English, Hindi and Hinglish
- In chat mode, also catches pieces split across messages, plus IFSC codes and labelled dates of birth
- Sends placeholders (such as `<PAN_1>`) to the model and restores the values locally
- Logs data types, destination, purpose and time, never raw values
- Deletes a user's chat history and vectors, and prints a receipt
 
## Run it
    pip install sentence-transformers
    python src/proxy.py "my PAN is BNZPM2501F, write a mail to my bank" --dry-run
    python src/proxy.py --chat --dry-run --user=u1
 
For real calls, add `.env` with `NVIDIA_API_KEY` and `LLM_MODEL`, and drop `--dry-run`.
 
    python src/store.py delete u1
 
## Results: single messages
Each batch was scored once before the rules were changed to fit it.
 
| Batch | Messages | First-run correct | False alarms |
|---|---|---|---|
| 1 | 20 | 11 of 13 | 0 |
| 2 | 20 | 21 of 22 | 1 |
| 3 (harder) | 25 | 13 of 27 | 1 |
 
On batch 3, Presidio (small English model, Indian recognisers on) got 12 of 27 with 12 false alarms. It was better on bank accounts, while this project was better on UPI.
 
## Results: split messages (first runs)
| Set | Chats | One message at a time | Whole conversation | Harmless masked |
|---|---|---|---|---|
| 1 | 20 | 7 of 28 | 23 of 28 | 0 |
| 2 (messier) | 20 | 7 of 40 | 22 of 40 | 0 |
 
After fixes, all 68 pieces are hidden, with 2 harmless amounts also masked. The rules were tuned on these chats, so this is not a measure of accuracy on new ones.
 
## Reproduce
    python src/detect.py data/dpdp_batch3_messages.jsonl
    python src/chat.py data/conversations2.txt
 
For the Presidio comparison:
 
    pip install presidio-analyzer
    python -m spacy download en_core_web_sm
    python src/compare.py data/dpdp_batch3_messages.jsonl
 
## Limitations
- A piece sent before anything marks it as sensitive has already reached the model
- Names, addresses and emails are not masked
- Unclear numbers may be masked even when harmless
- Test sets are small and synthetic
- Deletion covers this project's own stores, not anything the LLM provider keeps
- Audit rows are kept under a random ID. This is a demo choice, not a compliance claim
- Command-line only
 
## Note
The code was written with AI assistance.