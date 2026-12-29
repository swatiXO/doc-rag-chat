from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("documents/", views.upload, name="upload"),
    path("documents/<uuid:document_id>/ask/", views.ask, name="ask"),
    path("documents/<uuid:document_id>/delete/", views.delete, name="delete"),
]
