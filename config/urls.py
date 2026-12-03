from django.urls import path, include
from django.contrib.auth import views as auth_views

urlpatterns = [
    path("login/", auth_views.LoginView.as_view(template_name="login.html"), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("work-templates/", include("work_templates.urls")),
    path("", include("estimates.urls")),
    path("", include("photos.urls")),  # Phase 2 (claude)
    path("", include("revisions.urls")),  # Phase 2 (claude)
    path("", include("measurements.urls")),
    path("", include("sketcher.urls")),
    path("", include("reporting.urls")),
    path("price-catalogue/", include("price_imports.urls")),
]
