from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods, require_POST
from estimates.models import PriceItem
from .forms import ConfirmForm, SearchForm, UploadForm
from .models import PENDING_LIFETIME, PriceImport
from .parsing import CSVFileError, MAX_REPORTED_ERRORS, parse_text, read_upload, sample_csv
from .services import ImportBlocked, apply_import, plan_rows

PREVIEW_ROWS = 200

def _owned(request, pk):
    return get_object_or_404(PriceImport, pk=pk, owner=request.user)

def _discard_stale(user):
    PriceImport.objects.filter(owner=user, status=PriceImport.PENDING,
        created_at__lt=timezone.now() - PENDING_LIFETIME).update(status=PriceImport.CANCELLED, rows=[])

@login_required
@require_http_methods(["GET", "POST"])
def upload(request):
    _discard_stale(request.user)
    form = UploadForm(*((request.POST, request.FILES) if request.method == "POST" else ()))
    errors, total_errors = [], 0
    if request.method == "POST" and form.is_valid():
        f = form.cleaned_data["file"]
        try:
            rows, row_errors = parse_text(read_upload(f))
        except CSVFileError as exc:
            form.add_error("file", str(exc))
        else:
            if row_errors:
                total_errors, errors = len(row_errors), row_errors[:MAX_REPORTED_ERRORS]
            else:
                imp = PriceImport.objects.create(owner=request.user, filename=(f.name or "prices.csv")[:120],
                                                 rows=rows, row_count=len(rows))
                return redirect("price_imports:preview", pk=imp.pk)
    status = 400 if request.method == "POST" else 200
    return render(request, "price_imports/upload.html", {"form": form, "errors": errors, "total_errors": total_errors,
        "imports": PriceImport.objects.filter(owner=request.user)[:15]}, status=status)

@login_required
@require_GET
def sample(request):
    resp = HttpResponse(sample_csv(), content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = 'attachment; filename="price-import-sample.csv"'
    return resp

def _preview_context(request, imp, form=None):
    ctx = {"imp": imp}
    if imp.status == PriceImport.PENDING:
        plans = plan_rows(request.user, imp.rows)
        dups = [p for p in plans if p.is_duplicate]
        ctx.update(plans=plans[:PREVIEW_ROWS], more=max(0, len(plans) - PREVIEW_ROWS), duplicates=dups,
            new_count=len(plans) - len(dups), ambiguous=[p for p in dups if len(p.matches) > 1],
            form=form or ConfirmForm(has_duplicates=bool(dups)))
    else:
        ctx["records"] = imp.records.select_related("price_item")[:PREVIEW_ROWS]
    return ctx

@login_required
@require_GET
def preview(request, pk):
    imp = _owned(request, pk)
    return render(request, "price_imports/preview.html", _preview_context(request, imp))

@login_required
@require_POST
def confirm(request, pk):
    imp = _owned(request, pk)
    if imp.status != PriceImport.PENDING:
        messages.error(request, "This import has already been processed or cancelled.")
        return redirect("price_imports:preview", pk=pk)
    dups = any(p.is_duplicate for p in plan_rows(request.user, imp.rows))
    form = ConfirmForm(request.POST, has_duplicates=dups)
    if not form.is_valid():
        return render(request, "price_imports/preview.html", _preview_context(request, imp, form), status=400)
    try:
        imp = apply_import(imp, form.cleaned_data["duplicate_mode"])
    except ImportBlocked as exc:
        messages.error(request, f"Nothing was imported. {exc}")
        return redirect("price_imports:preview", pk=pk)
    messages.success(request, f"Import complete: {imp.created_count} added, {imp.updated_count} updated, "
                     f"{imp.skipped_count} skipped. Existing estimates and revisions keep their prices.")
    return redirect(reverse("price_imports:search") + f"?batch={imp.pk}")

@login_required
@require_POST
def cancel(request, pk):
    n = PriceImport.objects.filter(pk=_owned(request, pk).pk, status=PriceImport.PENDING).update(
        status=PriceImport.CANCELLED, rows=[])
    if n:
        messages.success(request, "Import cancelled. No prices were changed.")
    return redirect("price_imports:upload")

@login_required
@require_GET
def search(request):
    base = PriceItem.objects.filter(owner=request.user)
    imports = PriceImport.objects.filter(owner=request.user, status=PriceImport.COMPLETED)
    form = SearchForm(request.GET or None, categories=base.order_by("category").values_list("category", flat=True).distinct(),
        regions=base.order_by("region").values_list("region", flat=True).distinct(), imports=imports)
    items = base
    if form.is_bound and form.is_valid():
        d = form.cleaned_data
        if d["q"]:
            items = items.filter(Q(description__icontains=d["q"]) | Q(source__icontains=d["q"]) | Q(category__icontains=d["q"]))
        if d["category"]:
            items = items.filter(category=d["category"])
        if d["region"] == SearchForm.NO_REGION:
            items = items.filter(region="")
        elif d["region"]:
            items = items.filter(region=d["region"])
        if d["batch"] == "imported":
            items = items.filter(import_records__isnull=False).distinct()
        elif d["batch"]:
            items = items.filter(import_records__price_import_id=int(d["batch"])).distinct()
    page = Paginator(items, 100).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    return render(request, "price_imports/search.html", {"form": form, "page": page, "params": params.urlencode(),
        "total": base.count()})
