import json

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client

from documents.models import Document, Message
from rag import index, llm

pytestmark = pytest.mark.django_db
TEXT = b"The mould temperature is 80 degrees. " * 5 + b"The warranty lasts two years."


def upload(client, name="notes.txt", data=TEXT):
    return client.post("/documents/", {"file": SimpleUploadedFile(name, data)})


def lines(response):
    return [json.loads(x) for x in b"".join(response.streaming_content).splitlines()]


@pytest.fixture
def answering(monkeypatch):
    calls = []

    def answer(messages):
        calls.append(messages)
        yield "Two "
        yield "years [1]."
    monkeypatch.setattr(llm, "stream_answer", answer)
    return calls


def test_upload_then_ask_streams_sources_and_answer(client, answering):
    doc = upload(client).json()
    out = lines(client.post(f"/documents/{doc['id']}/ask/", {"question": "How long is the warranty?"}))
    assert "warranty" in out[0]["sources"][0]["text"]
    assert "".join(x.get("token", "") for x in out) == "Two years [1]."
    assert list(Message.objects.order_by("id").values_list("role", flat=True)) == ["user", "assistant"]


def test_follow_up_includes_the_earlier_exchange(client, answering):
    url = f"/documents/{upload(client).json()['id']}/ask/"
    lines(client.post(url, {"question": "First?"}))
    lines(client.post(url, {"question": "Second?"}))
    assert [m["content"] for m in answering[1][1:3]] == ["First?", "Two years [1]."]


@pytest.mark.parametrize("action", ["ask", "delete"])
def test_another_visitor_cannot_use_a_document(client, action):
    doc = upload(client).json()
    stranger = Client()
    upload(stranger)
    assert stranger.post(f"/documents/{doc['id']}/{action}/", {"question": "x"}).status_code == 404
    assert Client().post(f"/documents/{doc['id']}/{action}/", {"question": "x"}).status_code == 404
    assert Document.objects.filter(id=doc["id"]).exists()


def test_delete_removes_text_and_index(client, settings):
    doc = upload(client).json()
    assert client.post(f"/documents/{doc['id']}/delete/").status_code == 200
    assert not Document.objects.exists() and not list(settings.INDEX_DIR.iterdir())


def test_model_failure_is_shown_and_not_saved(client, monkeypatch):
    def fail(messages):
        raise llm.LLMError("http://internal-host refused")
        yield
    monkeypatch.setattr(llm, "stream_answer", fail)
    out = lines(client.post(f"/documents/{upload(client).json()['id']}/ask/", {"question": "x"}))
    assert "not available" in out[-1]["error"] and "internal-host" not in str(out)
    assert not Message.objects.exists()


def test_failed_indexing_leaves_no_document(client, monkeypatch):
    def fail(*args):
        raise RuntimeError("disk full")
    monkeypatch.setattr(index, "build", fail)
    client.raise_request_exception = False
    assert upload(client).status_code == 500 and not Document.objects.exists()


def test_bad_requests(client, settings):
    assert client.post("/documents/").status_code == 400
    assert upload(client, "x.exe").status_code == 422
    url = f"/documents/{upload(client).json()['id']}/ask/"
    assert client.post(url, {"question": " "}).status_code == 400
    assert client.post(url, {"question": "x" * 1001}).status_code == 400
    assert client.get(url).status_code == 405
    settings.MAX_UPLOAD_BYTES = 10
    assert upload(client).status_code == 413


def test_csrf_is_enforced():
    assert upload(Client(enforce_csrf_checks=True)).status_code == 403
