from django.urls import path
from . import views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("projects/new/", views.project_edit, name="project_new"),
    path("projects/<int:pk>/", views.project_detail, name="project_detail"),
    path("projects/<int:pk>/edit/", views.project_edit, name="project_edit"),
    path("projects/<int:pk>/lines/new/", views.line_edit, name="line_new"),
    path("projects/<int:pk>/lines/catalogue/", views.line_from_catalogue, name="line_catalogue"),
    path("projects/<int:pk>/lines/<int:line_pk>/edit/", views.line_edit, name="line_edit"),
    path("projects/<int:pk>/lines/<int:line_pk>/delete/", views.line_delete, name="line_delete"),
    path("projects/<int:pk>/pdf/", views.project_pdf, name="project_pdf"),
    path("prices/", views.prices, name="prices"),
    path("prices/new/", views.price_edit, name="price_new"),
    path("prices/<int:pk>/edit/", views.price_edit, name="price_edit"),
]
