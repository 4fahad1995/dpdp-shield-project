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

For real calls, create `.env` with `NVIDIA_API_KEY` and `LLM_MODEL`, then:

    python src/proxy.py "your message" --user=u1
    python src/store.py delete u1

## Results
Each batch was scored once before the rules were changed to fit it.

| Batch (20 messages each) | First-run recall | False alarms |
|---|---|---|
| 1 | 11 of 13 | 0 |
| 2 | 21 of 22 | 1 |

After fixes, all 70 messages (including 30 development messages) pass. That is not a measure of accuracy on new messages.

    python src/detect.py data/dpdp_batch2_messages.jsonl

## Limitations
- Names, addresses, emails and dates of birth are not masked, so they can reach the model and be stored
- The test set is small, synthetic and mostly has a label near each number
- Hindi number words are not detected
- Deletion covers this project's own stores, not anything the LLM provider keeps
- Audit rows are kept under a random ID. This is a demo choice, not legal advice or a compliance claim
- Command-line only for now

## Note
The code was written with AI assistance.
