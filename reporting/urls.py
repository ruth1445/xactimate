from django.urls import path
from . import views

app_name = "reporting"
urlpatterns = [
    path("reports/company/", views.branding, name="branding"),
    path("reports/company/logo/", views.logo, name="logo"),
    path("projects/<int:pk>/report/", views.report_options, name="options"),
    path("projects/<int:pk>/report/pdf/", views.report_pdf, name="pdf"),
    path("projects/<int:pk>/report/csv/", views.report_csv, name="csv"),
]
