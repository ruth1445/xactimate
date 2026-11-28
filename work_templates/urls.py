from django.urls import path
from . import views

app_name = "work_templates"
urlpatterns = [
    path("", views.index, name="index"),
    path("new/", views.edit, name="new"),
    path("from-project/", views.from_project, name="from_project"),
    path("<int:pk>/", views.detail, name="detail"),
    path("<int:pk>/edit/", views.edit, name="edit"),
    path("<int:pk>/delete/", views.delete, name="delete"),
    path("<int:pk>/apply/", views.apply, name="apply"),
    path("<int:pk>/lines/new/", views.line_edit, name="line_new"),
    path("<int:pk>/lines/catalogue/", views.catalogue, name="catalogue"),
    path("<int:pk>/lines/<int:line_pk>/edit/", views.line_edit, name="line_edit"),
    path("<int:pk>/lines/<int:line_pk>/delete/", views.line_delete, name="line_delete"),
]
