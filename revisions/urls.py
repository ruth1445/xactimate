from django.urls import path
from . import views

urlpatterns = [
    path("projects/<int:pk>/revisions/", views.revision_list, name="revision_list"),
    path("projects/<int:pk>/revisions/new/", views.revision_create, name="revision_create"),
    path("projects/<int:pk>/revisions/compare/", views.revision_compare, name="revision_compare"),
    path("projects/<int:pk>/revisions/<int:number>/", views.revision_detail, name="revision_detail"),
    path("projects/<int:pk>/revisions/<int:number>/pdf/", views.revision_pdf, name="revision_pdf"),
]
