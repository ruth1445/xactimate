from django.urls import path
from . import views

urlpatterns = [
    path("projects/<int:pk>/photos/", views.photo_list, name="photo_list"),
    path("projects/<int:pk>/photos/pdf/", views.project_pdf_with_photos, name="project_pdf_photos"),
    path("projects/<int:pk>/photos/<int:photo_pk>/edit/", views.photo_edit, name="photo_edit"),
    path("projects/<int:pk>/photos/<int:photo_pk>/delete/", views.photo_delete, name="photo_delete"),
    path("projects/<int:pk>/photos/<int:photo_pk>/image/", views.photo_image, name="photo_image"),
    path("projects/<int:pk>/photos/<int:photo_pk>/thumb/", views.photo_thumb, name="photo_thumb"),
    path("projects/<int:pk>/photos/<int:photo_pk>/download/", views.photo_download, name="photo_download"),
]
