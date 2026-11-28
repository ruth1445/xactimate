from decimal import Decimal, InvalidOperation
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Max, Prefetch
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST
from estimates.models import Project, EstimateLine
from . import geometry, payload
from .forms import WasteForm, RoomForm, OpeningFormSet, ConvertForm, check_room
from .models import MeasurementSettings, Room, Opening, MeasuredLine


def get_project(request, pk):
    return get_object_or_404(Project, pk=pk, owner=request.user)


def rooms_of(project):
    return Room.objects.filter(project=project).prefetch_related(Prefetch("openings", queryset=Opening.objects.all()))


def json_error(status, message, errors=None):
    return JsonResponse({"errors": errors or [{"path": "", "message": message}]}, status=status)


# ---------- JSON API for the graphical editor ----------

@require_http_methods(["GET", "PUT"])
def api(request, pk):
    if not request.user.is_authenticated:
        return json_error(401, "Sign in required.")
    project = Project.objects.filter(pk=pk, owner=request.user).first()
    if project is None:
        return json_error(404, "Project not found.")
    settings = MeasurementSettings.for_project(project)
    if request.method == "PUT":
        if request.content_type != "application/json":
            return json_error(415, "Content-Type must be application/json.")
        try:
            declared = int(request.META.get("CONTENT_LENGTH") or 0)
        except ValueError:
            declared = 0
        if declared > payload.MAX_PAYLOAD_BYTES:
            return json_error(413, f"Payload exceeds {payload.MAX_PAYLOAD_BYTES} bytes.")
        body = request.body
        if len(body) > payload.MAX_PAYLOAD_BYTES:
            return json_error(413, f"Payload exceeds {payload.MAX_PAYLOAD_BYTES} bytes.")
        try:
            rooms = payload.parse_rooms(payload.loads(body))
        except payload.PayloadError as exc:
            return json_error(400, "Invalid measurements.", exc.errors)
        replace_rooms(project, rooms)
    return JsonResponse(payload.serialize(rooms_of(project), settings.waste_pct))


@transaction.atomic
def replace_rooms(project, rooms):
    """Replace all rooms for the project. Estimate lines are never touched here."""
    Room.objects.filter(project=project).delete()
    for position, data in enumerate(rooms):
        room = Room.objects.create(project=project, position=position, uid=data["uid"], name=data["name"],
            **{k: data[k] for k in ("x", "y", "width", "length", "height")})
        Opening.objects.bulk_create([Opening(room=room, position=i, uid=o["uid"], kind=o["type"], wall=o["wall"],
            offset=o["offset"], width=o["width"], height=o["height"]) for i, o in enumerate(data["openings"])])


# ---------- Manual measurement pages ----------

def link_rows(project):
    """Each measured estimate line with its current recalculated quantity and status."""
    rooms = {room.uid: room for room in rooms_of(project)}
    rows = []
    for link in MeasuredLine.objects.filter(project=project).select_related("line"):
        room = rooms.get(link.room_uid)
        new = geometry.with_waste(room.quantities()[link.quantity_kind], link.waste_pct) if room else None
        if room is None:
            status = "room removed"
        elif new == link.line.quantity:
            status = "up to date"
        elif new < geometry.QUANTITY_STEP:
            status = "measurement is zero"
        else:
            status = "changed"
        rows.append({"link": link, "room": room, "new": new, "status": status,
                     "label": geometry.QUANTITIES[link.quantity_kind][0], "can_update": status == "changed"})
    return rows


@login_required
@require_http_methods(["GET", "POST"])
def index(request, pk):
    project = get_project(request, pk)
    settings = MeasurementSettings.for_project(project)
    form = WasteForm(request.POST if request.method == "POST" else None, instance=settings)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Default waste saved. Existing estimate lines have not changed.")
        return redirect("measurements:index", pk=pk)
    keys = list(geometry.QUANTITIES)
    rooms = [(room, list(room.quantities().values())) for room in rooms_of(project)]
    totals = [sum((values[i] for _, values in rooms), Decimal("0")) for i in range(len(keys))]
    rows = link_rows(project)
    return render(request, "measurements/index.html", {"project": project, "form": form, "rooms": rooms,
        "totals": totals, "columns": list(geometry.QUANTITIES.values()), "changed": sum(r["can_update"] for r in rows),
        "link_count": len(rows)})


@login_required
@require_http_methods(["GET", "POST"])
def room_edit(request, pk, room_pk=None):
    project = get_project(request, pk)
    room = get_object_or_404(Room, pk=room_pk, project=project) if room_pk else Room(project=project)
    data = request.POST if request.method == "POST" else None
    form = RoomForm(data, instance=room)
    formset = OpeningFormSet(data, instance=room)
    if request.method == "POST" and form.is_valid() and formset.is_valid() and check_room(form, formset):
        if not room_pk and Room.objects.filter(project=project).count() >= geometry.MAX_ROOMS:
            messages.error(request, f"A project can have at most {geometry.MAX_ROOMS} rooms.")
            return redirect("measurements:index", pk=pk)
        with transaction.atomic():
            if not room_pk:
                last = Room.objects.filter(project=project).aggregate(p=Max("position"))["p"]
                room.position = 0 if last is None else last + 1
                room.x = next_free_x(project)
            form.save()
            formset.save()
        messages.success(request, "Room saved. Linked estimate lines are only updated when you confirm it.")
        return redirect("measurements:index", pk=pk)
    return render(request, "measurements/room_form.html", {"project": project, "form": form, "formset": formset,
        "title": "Edit room" if room_pk else "Add room"})


def next_free_x(project):
    """Place manually added rooms to the right of existing ones so they don't stack in the sketch."""
    right = max((room.x + room.width for room in Room.objects.filter(project=project)), default=None)
    return Decimal("0") if right is None else min(right + 24, geometry.MAX_COORDINATE - geometry.MAX_DIMENSION)


@login_required
@require_POST
def room_delete(request, pk, room_pk):
    project = get_project(request, pk)
    get_object_or_404(Room, pk=room_pk, project=project).delete()
    messages.success(request, "Room deleted. Estimate lines created from it were not changed.")
    return redirect("measurements:index", pk=pk)


# ---------- Measurement -> estimate line conversion ----------

@login_required
@require_http_methods(["GET", "POST"])
def line_new(request, pk):
    project = get_project(request, pk)
    settings = MeasurementSettings.for_project(project)
    initial = {"waste_pct": settings.waste_pct, "room": request.GET.get("room"), "quantity_kind": request.GET.get("kind")}
    form = ConvertForm(request.POST if request.method == "POST" else None, project=project, initial=initial)
    if request.method != "POST" or not form.is_valid() or request.POST.get("confirm") == "no":
        return render(request, "measurements/convert.html", {"project": project, "form": form})
    data = form.cleaned_data
    confirmed = request.POST.get("confirm") == "yes"
    if confirmed and request.POST.get("expected_quantity") != str(data["quantity"]):
        messages.warning(request, "The measurement changed since the preview. Review the new quantity before confirming.")
        confirmed = False
    if not confirmed:
        item = data["item"]
        return render(request, "measurements/convert_preview.html", {"project": project, "form": form, "data": data,
            "label": geometry.QUANTITIES[data["quantity_kind"]][0], "amount": EstimateLine(quantity=data["quantity"], unit_price=item.unit_price).amount})
    item = data["item"]
    with transaction.atomic():
        line = EstimateLine.objects.create(project=project, area=data["area"], description=item.description,
            unit=item.unit, quantity=data["quantity"], unit_price=item.unit_price, source=item.source,
            region=item.region, price_date=item.updated_at)
        MeasuredLine.objects.create(project=project, line=line, room_uid=data["room"].uid, room_name=data["room"].name,
            quantity_kind=data["quantity_kind"], waste_pct=data["waste_pct"])
        Project.objects.filter(pk=pk).update(updated_at=timezone.now())
    messages.success(request, "Measured line added to the estimate. Its price was copied from your library and will not change automatically.")
    return redirect("project_detail", pk=pk)


@login_required
@require_http_methods(["GET", "POST"])
def lines(request, pk):
    project = get_project(request, pk)
    if request.method == "POST":
        selected = set(request.POST.getlist("update"))
        updated = skipped = 0
        with transaction.atomic():
            for row in link_rows(project):
                link = row["link"]
                if str(link.pk) not in selected:
                    continue
                try:
                    expected = Decimal(request.POST.get(f"expected_{link.pk}", ""))
                except InvalidOperation:
                    expected = None
                if not row["can_update"] or expected != row["new"]:
                    skipped += 1
                    continue
                EstimateLine.objects.filter(pk=link.line.pk).update(quantity=row["new"])
                updated += 1
            if updated:
                Project.objects.filter(pk=pk).update(updated_at=timezone.now())
        if updated:
            messages.success(request, f"Updated the quantity on {updated} estimate line(s). Unit prices were not changed.")
        if skipped:
            messages.warning(request, f"Skipped {skipped} line(s) because the measurement changed after you reviewed it or can no longer be applied. Review again.")
        if not selected:
            messages.info(request, "No lines selected; nothing was changed.")
        return redirect("measurements:lines", pk=pk)
    return render(request, "measurements/lines.html", {"project": project, "rows": link_rows(project)})


@login_required
@require_POST
def line_unlink(request, pk, link_pk):
    project = get_project(request, pk)
    get_object_or_404(MeasuredLine, pk=link_pk, project=project).delete()
    messages.success(request, "Line unlinked from its measurement. The estimate line itself was kept unchanged.")
    return redirect("measurements:lines", pk=pk)
