import json
import logging
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.http import JsonResponse, StreamingHttpResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from rag import index, llm
from rag.chunking import chunk_pages
from rag.extraction import ExtractionError, extract

from .models import Chunk, Document, Message

logger = logging.getLogger(__name__)
HISTORY_MESSAGES = 6


def _error(message, status=400):
    return JsonResponse({"error": message}, status=status)


def _own_document(request, document_id):
    """Another visitor's document looks the same as one that does not exist."""
    return get_object_or_404(Document, id=document_id, owner=request.session.session_key or "-")


@require_GET
@ensure_csrf_cookie
def home(request):
    return render(request, "documents/index.html")


@require_POST
def upload(request):
    file = request.FILES.get("file")
    if file is None:
        return _error("Choose a file first.")
    if file.size > settings.MAX_UPLOAD_BYTES:
        return _error(f"Files can be at most {settings.MAX_UPLOAD_BYTES // 1024 ** 2} MB.", 413)
    try:
        pages = extract(file.read(), Path(file.name).suffix.lower())   # read in memory, never saved or served
    except ExtractionError as exc:
        return _error(str(exc), 422)
    chunks = chunk_pages(pages)

    if not request.session.session_key:
        request.session.create()
    with transaction.atomic():
        document = Document.objects.create(owner=request.session.session_key, title=Path(file.name).name[:200])
        Chunk.objects.bulk_create(
            Chunk(document=document, position=n, page=page, text=text) for n, (page, text) in enumerate(chunks))
        index.build(document.id, [text for _, text in chunks])
    return JsonResponse({"id": str(document.id), "title": document.title, "chunks": len(chunks)}, status=201)


@require_POST
def ask(request, document_id):
    document = _own_document(request, document_id)
    question = request.POST.get("question", "").strip()
    if not question:
        return _error("Type a question first.")
    if len(question) > settings.MAX_QUESTION_CHARS:
        return _error(f"Questions can be at most {settings.MAX_QUESTION_CHARS} characters.")

    hits = index.search(document.id, question)
    chunks = {c.position: c for c in document.chunks.filter(position__in=[p for p, _ in hits])}
    sources = [{"n": n, "page": chunks[p].page, "score": round(score, 3), "text": chunks[p].text}
               for n, (p, score) in enumerate(hits, 1)]
    recent = document.messages.order_by("-id")[:HISTORY_MESSAGES]
    history = [(m.role, m.text) for m in reversed(recent)]
    messages = llm.build_messages(question, [s["text"] for s in sources], history)

    def events():
        """One JSON object per line: the sources first, then the answer as it is written."""
        yield json.dumps({"sources": sources}) + "\n"
        answer = ""
        try:
            for token in llm.stream_answer(messages):
                answer += token
                yield json.dumps({"token": token}) + "\n"
        except llm.LLMError as exc:
            logger.error("Ollama request failed: %s", exc)
            yield json.dumps({"error": "The language model is not available. Is Ollama running?"}) + "\n"
            return
        Message.objects.bulk_create([Message(document=document, role="user", text=question),
                                     Message(document=document, role="assistant", text=answer)])

    return StreamingHttpResponse(events(), content_type="application/x-ndjson")


@require_POST
def delete(request, document_id):
    document = _own_document(request, document_id)
    index.delete(document.id)
    document.delete()
    return JsonResponse({"deleted": True})
