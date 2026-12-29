# Document Chat (RAG)

Upload a PDF, Word or text file and ask questions about it, in English or Urdu. Every answer shows the passages the model was given, so you can check it. Everything runs on your own machine.

![An answer with its source passages](docs/chat.png)

## How it works

```
file -> text by page (OCR for scanned PDF pages) -> overlapping chunks
     -> multilingual embeddings -> one FAISS index per document

question -> 4 closest passages + recent messages -> local LLM (Ollama) -> answer, streamed with its sources
```

- **Backend:** Django, FAISS, sentence-transformers, SQLite
- **Model:** any Ollama chat model (default `qwen3:4b`)
- **Page:** plain HTML and JavaScript

## Run it

Needs Python 3.10+ and [Ollama](https://ollama.com). For scanned PDFs, also install [Tesseract](https://github.com/tesseract-ocr/tesseract).

```bash
pip install -r requirements.txt
cp .env.example .env            # then set DJANGO_SECRET_KEY
ollama pull qwen3:4b
python manage.py migrate
python manage.py runserver      # http://127.0.0.1:8000
```

Tests run offline, without a model: `python -m pytest`

## Retrieval results

`python evaluation/run.py` asks 14 questions (12 English, 2 Urdu) about a short made-up English handbook. Many use different words from the text.

| Chunk size / overlap (words) | Chunks | Right passage first | Right passage in top 4 |
|---|---|---|---|
| 60 / 15 (default) | 8 | 12 of 14 | 14 of 14 |
| 40 / 10 | 12 | 12 of 14 | 14 of 14 |

This is a small check that catches breakage, not a benchmark. With so few chunks, the top 4 covers much of the document. It measures retrieval only, not the quality of the answers.

## One hard problem: keeping documents private and answers checkable

The first version worked, but had problems a demo doesn't show:

| Problem | Fix |
|---|---|
| Changing the ID in a request opened another person's document | Each document belongs to the browser session that uploaded it |
| Indexes were saved with `pickle`, which can run code when loaded | FAISS's own format, with the text in the database |
| Model output was inserted into the page as HTML | Inserted as plain text only |
| Text inside a document could give the model instructions | The prompt marks passages as quoted text. This lowers the risk but doesn't remove it |
| Short documents returned the same passage several times | Empty search results are dropped |

## Known limits

- Answers are slow without a GPU: about 80 seconds on the CPU of the test PC.
- The model can still be wrong or cite the wrong passage. The passages are shown so you can check.
- Clearing your cookies loses access to your documents.
- Files are indexed during the upload, so long scanned PDFs are slow. Limits: 10 MB, 200 pages, 20 scanned pages.
- Tesseract is weak on Urdu Nastaliq scans.
- There are no user accounts or rate limits. Add both before hosting it publicly.
