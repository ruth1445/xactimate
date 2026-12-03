import uuid
from decimal import Decimal
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models
from estimates.models import Project, EstimateLine, PERCENT
from . import geometry

POSITIVE = MinValueValidator(geometry.DIMENSION_STEP)
NONNEG = MinValueValidator(Decimal("0"))
COORD = [MinValueValidator(-geometry.MAX_COORDINATE), MaxValueValidator(geometry.MAX_COORDINATE)]
WALL_CHOICES = [(w, w.title()) for w in geometry.WALLS]
TYPE_CHOICES = [(t, t.title()) for t in geometry.OPENING_TYPES]
QUANTITY_CHOICES = [(key, f"{label} ({unit})") for key, (label, unit) in geometry.QUANTITIES.items()]


def inches(**kwargs):
    return models.DecimalField(max_digits=10, decimal_places=4, **kwargs)


class MeasurementSettings(models.Model):
    project = models.OneToOneField(Project, on_delete=models.CASCADE, related_name="measurement_settings")
    waste_pct = models.DecimalField("Default material waste %", max_digits=5, decimal_places=2,
        default=Decimal("10"), validators=PERCENT,
        help_text="Suggested when converting a measurement to an estimate line. Each line can use its own value.")

    @classmethod
    def for_project(cls, project):
        return cls.objects.get_or_create(project=project)[0]


class Room(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="rooms")
    uid = models.UUIDField(default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=80)
    x = inches(default=0, validators=COORD)
    y = inches(default=0, validators=COORD)
    width = inches(validators=[POSITIVE, MaxValueValidator(geometry.MAX_DIMENSION)], help_text="Inches, west to east (north and south wall length).")
    length = inches(validators=[POSITIVE, MaxValueValidator(geometry.MAX_DIMENSION)], help_text="Inches, north to south (east and west wall length).")
    height = inches(validators=[POSITIVE, MaxValueValidator(geometry.MAX_HEIGHT)], help_text="Ceiling height in inches.")
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["position", "pk"]
        constraints = [models.UniqueConstraint(fields=["project", "uid"], name="unique_room_uid_per_project")]

    def __str__(self):
        return self.name

    def spec(self, openings=None):
        openings = self.openings.all() if openings is None else openings
        return geometry.RoomSpec(self.width, self.length, self.height, tuple(o.spec() for o in openings))

    def quantities(self):
        return geometry.room_quantities(self.spec())

    @property
    def size_label(self):
        return " × ".join(geometry.plain(v) for v in (self.width, self.length, self.height))


class Opening(models.Model):
    room = models.ForeignKey(Room, on_delete=models.CASCADE, related_name="openings")
    uid = models.UUIDField(default=uuid.uuid4, editable=False)
    kind = models.CharField("Type", max_length=10, choices=TYPE_CHOICES)
    wall = models.CharField(max_length=5, choices=WALL_CHOICES)
    offset = inches(validators=[NONNEG, MaxValueValidator(geometry.MAX_DIMENSION)], help_text="Inches from the west end (north/south walls) or north end (east/west walls).")
    width = inches(validators=[POSITIVE, MaxValueValidator(geometry.MAX_DIMENSION)])
    height = inches(validators=[POSITIVE, MaxValueValidator(geometry.MAX_HEIGHT)])
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["position", "pk"]
        constraints = [models.UniqueConstraint(fields=["room", "uid"], name="unique_opening_uid_per_room")]

    def spec(self):
        return geometry.OpeningSpec(self.kind, self.wall, self.offset, self.width, self.height)


class MeasuredLine(models.Model):
    """Records that an estimate line's quantity came from a room measurement.

    Linked by room UUID rather than foreign key so that replacing or deleting
    rooms never cascades into the estimate. Quantities are only rewritten when
    the owner explicitly confirms an update.
    """
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="measured_lines")
    line = models.OneToOneField(EstimateLine, on_delete=models.CASCADE, related_name="measurement_link")
    room_uid = models.UUIDField()
    room_name = models.CharField(max_length=80)
    quantity_kind = models.CharField(max_length=30, choices=QUANTITY_CHOICES)
    waste_pct = models.DecimalField(max_digits=5, decimal_places=2, validators=PERCENT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["pk"]
