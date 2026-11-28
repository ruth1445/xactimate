from django.urls import path
from . import views

app_name = "measurements"
urlpatterns = [
    path("projects/<int:pk>/measurements/", views.index, name="index"),
    path("projects/<int:pk>/measurements/api/", views.api, name="api"),
    path("projects/<int:pk>/measurements/rooms/new/", views.room_edit, name="room_new"),
    path("projects/<int:pk>/measurements/rooms/<int:room_pk>/edit/", views.room_edit, name="room_edit"),
    path("projects/<int:pk>/measurements/rooms/<int:room_pk>/delete/", views.room_delete, name="room_delete"),
    path("projects/<int:pk>/measurements/lines/", views.lines, name="lines"),
    path("projects/<int:pk>/measurements/lines/new/", views.line_new, name="line_new"),
    path("projects/<int:pk>/measurements/lines/<int:link_pk>/unlink/", views.line_unlink, name="line_unlink"),
]
