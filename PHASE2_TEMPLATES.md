# Phase 2 / Work templates

Work templates are independent of project photos and revision history. Use Templates in the navigation to create a blank scope, add custom items or catalogue items, or save an existing project's work items as a template. Apply to a non-completed project after confirming the append operation, then adjust quantities and prices on that estimate.

Templates copy line prices and provenance, not customer/claim details, project notes, tax or overhead rates. Inspect copied descriptions, areas and sources for customer-specific wording. Template changes never propagate to earlier estimates. Applying twice intentionally appends twice; review duplicates and current prices. No pre-populated or licensed pricing included.

Integration: new app work_templates, app registration in config/settings.py, route prefix in config/urls.py, navigation link in templates/base.html. If Claude adds app registrations/routes, preserve both. No changes to estimates models, views, project template, calculation engine, or existing migration history.

Run migrations and all tests with DJANGO_DEBUG=1. Use fictional data. No production deployment performed.
