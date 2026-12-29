import uuid

from django.db import models


class Document(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.CharField(max_length=40, db_index=True)   # the browser session that uploaded it
    title = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)


class Chunk(models.Model):
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="chunks")
    position = models.PositiveIntegerField()                 # row in the document's FAISS index
    page = models.PositiveIntegerField(null=True)
    text = models.TextField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["document", "position"], name="unique_chunk_position")]


class Message(models.Model):
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=10, choices=[("user", "User"), ("assistant", "Assistant")])
    text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
