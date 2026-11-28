from django.urls import path
from . import views

app_name = "sketcher"
urlpatterns = [
    path("projects/<int:pk>/sketch/", views.editor, name="editor"),
    path("projects/<int:pk>/sketch/mock-api/", views.mock_api, name="mock_api"),
]
