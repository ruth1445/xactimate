from django.urls import path
from . import views

app_name = "price_imports"
urlpatterns = [
    path("import/", views.upload, name="upload"),
    path("import/sample.csv", views.sample, name="sample"),
    path("import/<int:pk>/", views.preview, name="preview"),
    path("import/<int:pk>/confirm/", views.confirm, name="confirm"),
    path("import/<int:pk>/cancel/", views.cancel, name="cancel"),
    path("search/", views.search, name="search"),
]
