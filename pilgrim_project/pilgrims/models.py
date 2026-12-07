from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models
from django.db.models import Q, Sum

phone_validator = RegexValidator(r"^\d{10}$", "Phone must be exactly 10 digits.")

# Documents that must be VERIFIED before a booking can be confirmed.
REQUIRED_DOCS = ("PASSPORT", "PHOTO", "MEDICAL_CERT")


# --------------------------------------------------------------------------- users
class User(AbstractUser):
    """One login table. The role decides what the user may do."""

    ADMIN, STAFF, PILGRIM = "ADMIN", "STAFF", "PILGRIM"
    ROLE_CHOICES = [(ADMIN, "Admin"), (STAFF, "Operations staff"), (PILGRIM, "Pilgrim")]
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default=PILGRIM)

    @property
    def is_staff_role(self):
        """Admin and operations staff can manage everything."""
        return self.role in (self.ADMIN, self.STAFF) or self.is_superuser


# --------------------------------------------------------------------------- 1. pilgrim profile
class Pilgrim(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="pilgrim_profile")
    full_name = models.CharField(max_length=100)
    phone = models.CharField(max_length=10, validators=[phone_validator])
    date_of_birth = models.DateField()
    gender = models.CharField(max_length=10, blank=True)
    nationality = models.CharField(max_length=50, default="Indian")
    passport_number = models.CharField(max_length=20, unique=True, null=True, blank=True)
    address = models.TextField(blank=True)
    emergency_contact_name = models.CharField(max_length=100, blank=True)
    emergency_contact_phone = models.CharField(max_length=10, blank=True, validators=[phone_validator])
    medical_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["full_name"]

    def __str__(self):
        return self.full_name


# --------------------------------------------------------------------------- 2. packages
class Package(models.Model):
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("1"))])
    start_date = models.DateField()
    end_date = models.DateField()
    capacity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["start_date"]

    @property
    def seats_taken(self):
        return self.bookings.exclude(status=Booking.CANCELLED).count()

    @property
    def seats_left(self):
        return self.capacity - self.seats_taken

    def __str__(self):
        return self.name


class Batch(models.Model):
    """A group of confirmed pilgrims of one package who travel together."""

    package = models.ForeignKey(Package, on_delete=models.PROTECT, related_name="batches")
    name = models.CharField(max_length=80)
    departure_date = models.DateField()
    capacity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    leader_name = models.CharField(max_length=100, blank=True)
    leader_phone = models.CharField(max_length=10, blank=True, validators=[phone_validator])

    class Meta:
        ordering = ["departure_date", "name"]

    @property
    def members_count(self):
        return self.bookings.exclude(status=Booking.CANCELLED).count()

    @property
    def seats_left(self):
        return self.capacity - self.members_count

    def __str__(self):
        return f"{self.name} ({self.package.name})"


class Booking(models.Model):
    PENDING, CONFIRMED, CANCELLED = "PENDING", "CONFIRMED", "CANCELLED"
    STATUS_CHOICES = [(PENDING, "Pending"), (CONFIRMED, "Confirmed"), (CANCELLED, "Cancelled")]

    pilgrim = models.ForeignKey(Pilgrim, on_delete=models.PROTECT, related_name="bookings")
    package = models.ForeignKey(Package, on_delete=models.PROTECT, related_name="bookings")
    batch = models.ForeignKey(Batch, null=True, blank=True, on_delete=models.SET_NULL, related_name="bookings")
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=PENDING)
    total_amount = models.DecimalField(max_digits=10, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            # One live booking per pilgrim per package (a cancelled one does not count).
            models.UniqueConstraint(
                fields=["pilgrim", "package"],
                condition=~Q(status="CANCELLED"),
                name="one_active_booking_per_pilgrim_package",
            )
        ]

    def __str__(self):
        return f"{self.pilgrim} -> {self.package} [{self.status}]"

    @property
    def paid_amount(self):
        total = self.payments.filter(status=Payment.VERIFIED).aggregate(s=Sum("amount"))["s"]
        return total or Decimal("0")

    @property
    def balance(self):
        return self.total_amount - self.paid_amount

    # ---- business rules --------------------------------------------------
    def confirm(self):
        """PENDING -> CONFIRMED, only when fully paid and all required documents are verified."""
        if self.status != self.PENDING:
            raise ValidationError(f"Only PENDING bookings can be confirmed (this one is {self.status}).")
        errors = []
        if self.balance > 0:
            errors.append(f"Full payment is not verified yet. Balance: {self.balance}")
        verified = self.pilgrim.documents.filter(status=Document.VERIFIED)
        missing = [d for d in REQUIRED_DOCS if not verified.filter(doc_type=d).exists()]
        if missing:
            errors.append("These documents are not verified yet: " + ", ".join(missing))
        passport = verified.filter(doc_type="PASSPORT").order_by("-id").first()
        if passport and passport.expiry_date and passport.expiry_date < self.package.end_date + timedelta(days=180):
            errors.append("Passport must be valid for at least 6 months after the trip ends.")
        if errors:
            raise ValidationError(errors)
        self.status = self.CONFIRMED
        self.save(update_fields=["status"])

    def cancel(self):
        if self.status == self.CANCELLED:
            raise ValidationError("This booking is already cancelled.")
        self.status = self.CANCELLED
        self.batch = None  # frees the batch seat
        self.save(update_fields=["status", "batch"])

    def assign_batch(self, batch):
        if self.status != self.CONFIRMED:
            raise ValidationError("Only CONFIRMED bookings can be added to a batch.")
        if batch.package_id != self.package_id:
            raise ValidationError("This batch belongs to a different package.")
        if self.batch_id != batch.id and batch.seats_left <= 0:
            raise ValidationError("This batch is full.")
        self.batch = batch
        self.save(update_fields=["batch"])


# --------------------------------------------------------------------------- 3. payment and documents
class Payment(models.Model):
    PENDING, VERIFIED, REJECTED = "PENDING", "VERIFIED", "REJECTED"
    STATUS_CHOICES = [(PENDING, "Pending"), (VERIFIED, "Verified"), (REJECTED, "Rejected")]
    METHOD_CHOICES = [("CASH", "Cash"), ("UPI", "UPI"), ("CARD", "Card"), ("BANK", "Bank transfer")]

    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="payments")
    amount = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    method = models.CharField(max_length=10, choices=METHOD_CHOICES)
    reference = models.CharField(max_length=60, blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=PENDING)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def review(self, new_status, by):
        if self.status != self.PENDING:
            raise ValidationError(f"This payment is already {self.status}.")
        self.status = new_status
        self.verified_by = by
        self.save(update_fields=["status", "verified_by"])


class Document(models.Model):
    PENDING, VERIFIED, REJECTED = "PENDING", "VERIFIED", "REJECTED"
    STATUS_CHOICES = [(PENDING, "Pending"), (VERIFIED, "Verified"), (REJECTED, "Rejected")]
    TYPE_CHOICES = [
        ("PASSPORT", "Passport"), ("PHOTO", "Passport photo"), ("ID_PROOF", "ID proof"),
        ("MEDICAL_CERT", "Medical certificate"), ("VACCINATION", "Vaccination certificate"),
    ]

    pilgrim = models.ForeignKey(Pilgrim, on_delete=models.CASCADE, related_name="documents")
    doc_type = models.CharField(max_length=15, choices=TYPE_CHOICES)
    document_number = models.CharField(max_length=40, blank=True)
    expiry_date = models.DateField(null=True, blank=True)
    file = models.FileField(upload_to="documents/", blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=PENDING)
    remarks = models.CharField(max_length=200, blank=True)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-uploaded_at"]

    def review(self, new_status, by, remarks=""):
        if self.status != self.PENDING:
            raise ValidationError(f"This document is already {self.status}.")
        self.status = new_status
        self.verified_by = by
        self.remarks = remarks
        self.save(update_fields=["status", "verified_by", "remarks"])


# --------------------------------------------------------------------------- 4. transport and accommodation
class Transport(models.Model):
    MODE_CHOICES = [("FLIGHT", "Flight"), ("BUS", "Bus"), ("TRAIN", "Train")]

    batch = models.ForeignKey(Batch, on_delete=models.CASCADE, related_name="transports")
    mode = models.CharField(max_length=10, choices=MODE_CHOICES)
    from_city = models.CharField(max_length=60)
    to_city = models.CharField(max_length=60)
    departure_time = models.DateTimeField()
    arrival_time = models.DateTimeField()
    vehicle_details = models.CharField(max_length=120, blank=True)

    class Meta:
        ordering = ["departure_time"]


class Accommodation(models.Model):
    name = models.CharField(max_length=120)
    city = models.CharField(max_length=60)
    address = models.TextField(blank=True)
    capacity = models.PositiveIntegerField(validators=[MinValueValidator(1)])

    def __str__(self):
        return f"{self.name}, {self.city}"


class BatchAccommodation(models.Model):
    """Which hotel a batch stays in, and for which dates."""

    batch = models.ForeignKey(Batch, on_delete=models.CASCADE, related_name="stays")
    accommodation = models.ForeignKey(Accommodation, on_delete=models.PROTECT, related_name="stays")
    check_in = models.DateField()
    check_out = models.DateField()

    class Meta:
        ordering = ["check_in"]
