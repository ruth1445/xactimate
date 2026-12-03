from django.conf import settings
from django.db import models

class CompanyProfile(models.Model):
    """Per-user branding used only by the Phase 4 professional report and CSV export."""
    owner = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="company_profile")
    company_name = models.CharField(max_length=120)
    contact_name = models.CharField(max_length=120, blank=True, help_text="Person preparing estimates.")
    address = models.TextField(max_length=300, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    email = models.EmailField(blank=True)
    website = models.CharField(max_length=200, blank=True)
    license_number = models.CharField(max_length=80, blank=True, verbose_name="Licence / registration number")
    report_footer = models.TextField(max_length=600, blank=True, verbose_name="Report terms or closing note",
        help_text="Printed at the end of professional reports.")
    logo = models.CharField(max_length=255, blank=True, help_text="Name inside private storage.")
    logo_content_type = models.CharField(max_length=20, blank=True)
    logo_width = models.PositiveIntegerField(default=0)
    logo_height = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.company_name

    def contact_lines(self):
        """Non-empty contact details in display order."""
        lines = [self.contact_name] + [l.strip() for l in self.address.splitlines()]
        lines += [self.phone, self.email, self.website]
        if self.license_number:
            lines.append(f"Licence: {self.license_number}")
        return [l for l in lines if l]
