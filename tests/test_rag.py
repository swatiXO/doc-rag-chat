import io
import json

import httpx
import pytest
from docx import Document as Docx

from rag import index, llm
from rag.chunking import chunk_pages
from rag.extraction import ExtractionError, extract


def test_chunks_respect_the_limit_and_keep_every_word():
    words = [f"w{n}" for n in range(500)]
    chunks = chunk_pages([(1, " ".join(words))], max_words=100, overlap_words=20)
    assert all(len(text.split()) <= 100 for _, text in chunks)
    assert {w for _, text in chunks for w in text.split()} == set(words)
    assert chunks[0][1].split()[-20:] == chunks[1][1].split()[:20]


def test_chunks_keep_their_page():
    assert [page for page, _ in chunk_pages([(1, "One."), (4, "Four.")])] == [1, 4]


def test_urdu_sentences_are_split():
    text = "یہ پہلا جملہ ہے۔ یہ دوسرا جملہ ہے۔"
    assert chunk_pages([(1, text)], max_words=6, overlap_words=0)[0][1] == "یہ پہلا جملہ ہے۔"


def test_search_ranks_the_matching_passage_first():
    index.build("doc", ["cats sleep all day", "the invoice total is 500 rupees", "rain falls in july"])
    hits = index.search("doc", "invoice total", top_k=2)
    assert hits[0][0] == 1 and len(hits) == 2


def test_search_on_a_short_document_returns_no_padding():
    index.build("doc", ["only passage"])
    assert [p for p, _ in index.search("doc", "anything", top_k=4)] == [0]


def test_word_tables_are_read_in_order():
    docx = Docx()
    docx.add_paragraph("Before")
    table = docx.add_table(rows=1, cols=2)
    table.cell(0, 0).text, table.cell(0, 1).text = "Mould", "80 C"
    docx.add_paragraph("After")
    buffer = io.BytesIO()
    docx.save(buffer)
    assert extract(buffer.getvalue(), ".docx") == [(None, "Before\nMould | 80 C\nAfter")]


@pytest.mark.parametrize("data, extension", [(b"MZ", ".exe"), (b"not a pdf", ".pdf"), (b"  ", ".txt"), (b"\xff\xfe\x00", ".txt")])
def test_unreadable_files_give_a_clear_error(data, extension):
    with pytest.raises(ExtractionError):
        extract(data, extension)


def test_prompt_numbers_passages_and_keeps_history_before_the_question():
    messages = llm.build_messages("Why?", ["first", "second"], [("user", "Hi"), ("assistant", "Hello")])
    assert [m["role"] for m in messages] == ["system", "user", "assistant", "user"]
    assert "[1] first" in messages[-1]["content"] and "[2] second" in messages[-1]["content"]


def test_llm_connection_failure_is_reported(monkeypatch):
    def refuse(*args, **kwargs):
        raise httpx.ConnectError("refused")
    monkeypatch.setattr(httpx, "stream", refuse)
    with pytest.raises(llm.LLMError):
        list(llm.stream_answer([]))


def test_reasoning_is_kept_out_of_the_answer(monkeypatch):
    lines = ['{"message": {"content": "", "thinking": "Hmm, the user wants"}}', '{"message": {"content": "500 cycles [1]."}}']

    def handler(request):
        assert "think" not in json.loads(request.content)
        return httpx.Response(200, text="\n".join(lines))
    client = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(httpx, "stream", client.stream)
    assert "".join(llm.stream_answer([])) == "500 cycles [1]."
