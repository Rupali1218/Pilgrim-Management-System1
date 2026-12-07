from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from rest_framework import serializers

from .models import (
    Accommodation, Batch, BatchAccommodation, Booking, Document, Package,
    Payment, Pilgrim, Transport, User,
)


def _past_date(value, message):
    if value >= timezone.localdate():
        raise serializers.ValidationError(message)
    return value


# ------------------------------------------------------------------ 1. users and pilgrims
class RegisterSerializer(serializers.ModelSerializer):
    """Pilgrim self-registration: creates the login and the profile together."""

    username = serializers.CharField(max_length=150, write_only=True)
    password = serializers.CharField(write_only=True, min_length=6)

    class Meta:
        model = Pilgrim
        fields = ["username", "password", "full_name", "phone", "date_of_birth", "gender", "nationality",
                  "passport_number", "address", "emergency_contact_name", "emergency_contact_phone", "medical_notes"]

    def validate_username(self, value):
        if User.objects.filter(username=value).exists():
            raise serializers.ValidationError("Username already taken.")
        return value

    def validate_date_of_birth(self, value):
        return _past_date(value, "Date of birth must be in the past.")

    def validate_passport_number(self, value):
        return value or None

    @transaction.atomic
    def create(self, data):
        user = User.objects.create_user(data.pop("username"), password=data.pop("password"), role=User.PILGRIM)
        return Pilgrim.objects.create(user=user, **data)


class PilgrimSerializer(serializers.ModelSerializer):
    class Meta:
        model = Pilgrim
        fields = ["id", "full_name", "phone", "date_of_birth", "gender", "nationality", "passport_number",
                  "address", "emergency_contact_name", "emergency_contact_phone", "medical_notes", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate_date_of_birth(self, value):
        return _past_date(value, "Date of birth must be in the past.")

    def validate_passport_number(self, value):
        return value or None


# ------------------------------------------------------------------ 2. packages, bookings, batches
class PackageSerializer(serializers.ModelSerializer):
    seats_taken = serializers.IntegerField(read_only=True)
    seats_left = serializers.IntegerField(read_only=True)

    class Meta:
        model = Package
        fields = ["id", "name", "description", "price", "start_date", "end_date", "capacity",
                  "is_active", "seats_taken", "seats_left"]
        read_only_fields = ["id"]

    def validate(self, attrs):
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end = attrs.get("end_date", getattr(self.instance, "end_date", None))
        if start and end and end < start:
            raise serializers.ValidationError({"end_date": "End date cannot be before start date."})
        capacity = attrs.get("capacity")
        if self.instance and capacity is not None and capacity < self.instance.seats_taken:
            raise serializers.ValidationError(
                {"capacity": f"Capacity cannot be below the seats already booked ({self.instance.seats_taken})."})
        return attrs


class BookingSerializer(serializers.ModelSerializer):
    pilgrim_name = serializers.CharField(source="pilgrim.full_name", read_only=True)
    package_name = serializers.CharField(source="package.name", read_only=True)
    paid_amount = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    balance = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)

    class Meta:
        model = Booking
        fields = ["id", "pilgrim", "pilgrim_name", "package", "package_name", "batch", "status",
                  "total_amount", "paid_amount", "balance", "created_at"]
        read_only_fields = ["id", "batch", "status", "total_amount", "created_at"]
        extra_kwargs = {"pilgrim": {"required": False}}
        validators = []  # duplicate check is done below, with a clearer message

    def validate_package(self, package):
        if not package.is_active:
            raise serializers.ValidationError("This package is not open for booking.")
        if package.start_date <= timezone.localdate():
            raise serializers.ValidationError("This package has already started.")
        return package

    def validate(self, attrs):
        user = self.context["request"].user
        if user.role == User.PILGRIM:
            profile = getattr(user, "pilgrim_profile", None)
            if profile is None:
                raise serializers.ValidationError("No pilgrim profile found for this user.")
            attrs["pilgrim"] = profile
        elif "pilgrim" not in attrs:
            raise serializers.ValidationError({"pilgrim": "This field is required."})

        if Booking.objects.filter(pilgrim=attrs["pilgrim"], package=attrs["package"]).exclude(
                status=Booking.CANCELLED).exists():
            raise serializers.ValidationError("This pilgrim already has a booking for this package.")
        return attrs

    def create(self, data):
        # Lock the package row so two people cannot take the last seat at the same time.
        with transaction.atomic():
            package = Package.objects.select_for_update().get(pk=data["package"].pk)
            if package.seats_left <= 0:
                raise serializers.ValidationError({"package": "No seats left in this package."})
            return Booking.objects.create(total_amount=package.price, **data)


class BatchSerializer(serializers.ModelSerializer):
    members_count = serializers.IntegerField(read_only=True)
    seats_left = serializers.IntegerField(read_only=True)

    class Meta:
        model = Batch
        fields = ["id", "package", "name", "departure_date", "capacity", "leader_name", "leader_phone",
                  "members_count", "seats_left"]
        read_only_fields = ["id"]

    def validate(self, attrs):
        capacity = attrs.get("capacity")
        if self.instance and capacity is not None and capacity < self.instance.members_count:
            raise serializers.ValidationError(
                {"capacity": f"Capacity cannot be below current members ({self.instance.members_count})."})
        return attrs


class AssignBatchSerializer(serializers.Serializer):
    batch = serializers.PrimaryKeyRelatedField(queryset=Batch.objects.all())


# ------------------------------------------------------------------ 3. payments and documents
class PaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = ["id", "booking", "amount", "method", "reference", "status", "verified_by", "created_at"]
        read_only_fields = ["id", "status", "verified_by", "created_at"]

    def validate_booking(self, booking):
        user = self.context["request"].user
        if user.role == User.PILGRIM and booking.pilgrim.user_id != user.id:
            raise serializers.ValidationError("You can pay only for your own booking.")
        if booking.status == Booking.CANCELLED:
            raise serializers.ValidationError("This booking is cancelled.")
        return booking

    def validate(self, attrs):
        booking = attrs["booking"]
        # Money already paid or waiting for verification counts against the total.
        committed = booking.payments.exclude(status=Payment.REJECTED).aggregate(s=Sum("amount"))["s"] or Decimal("0")
        remaining = booking.total_amount - committed
        if attrs["amount"] > remaining:
            raise serializers.ValidationError({"amount": f"Amount is more than the remaining balance ({remaining})."})
        return attrs


class DocumentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Document
        fields = ["id", "pilgrim", "doc_type", "document_number", "expiry_date", "file", "status",
                  "remarks", "verified_by", "uploaded_at"]
        read_only_fields = ["id", "status", "remarks", "verified_by", "uploaded_at"]
        extra_kwargs = {"pilgrim": {"required": False}}

    def validate(self, attrs):
        user = self.context["request"].user
        if user.role == User.PILGRIM:
            profile = getattr(user, "pilgrim_profile", None)
            if profile is None:
                raise serializers.ValidationError("No pilgrim profile found for this user.")
            attrs["pilgrim"] = profile
        elif "pilgrim" not in attrs:
            raise serializers.ValidationError({"pilgrim": "This field is required."})

        if attrs["doc_type"] == "PASSPORT":
            if not attrs.get("document_number"):
                raise serializers.ValidationError({"document_number": "Passport number is required."})
            expiry = attrs.get("expiry_date")
            if not expiry:
                raise serializers.ValidationError({"expiry_date": "Passport expiry date is required."})
            if expiry <= timezone.localdate() + timedelta(days=30):
                raise serializers.ValidationError({"expiry_date": "Passport is expired or about to expire."})
        return attrs


class ReviewSerializer(serializers.Serializer):
    remarks = serializers.CharField(required=False, allow_blank=True, max_length=200)


# ------------------------------------------------------------------ 4. transport and accommodation
class TransportSerializer(serializers.ModelSerializer):
    class Meta:
        model = Transport
        fields = ["id", "batch", "mode", "from_city", "to_city", "departure_time", "arrival_time", "vehicle_details"]
        read_only_fields = ["id"]

    def validate(self, attrs):
        dep = attrs.get("departure_time", getattr(self.instance, "departure_time", None))
        arr = attrs.get("arrival_time", getattr(self.instance, "arrival_time", None))
        if dep and arr and arr <= dep:
            raise serializers.ValidationError({"arrival_time": "Arrival must be after departure."})
        return attrs


class AccommodationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Accommodation
        fields = ["id", "name", "city", "address", "capacity"]
        read_only_fields = ["id"]


class BatchAccommodationSerializer(serializers.ModelSerializer):
    hotel_name = serializers.CharField(source="accommodation.name", read_only=True)

    class Meta:
        model = BatchAccommodation
        fields = ["id", "batch", "accommodation", "hotel_name", "check_in", "check_out"]
        read_only_fields = ["id"]

    def validate(self, attrs):
        get = lambda k: attrs.get(k, getattr(self.instance, k, None))  # noqa: E731
        check_in, check_out, hotel, batch = get("check_in"), get("check_out"), get("accommodation"), get("batch")
        if check_out <= check_in:
            raise serializers.ValidationError({"check_out": "Check-out must be after check-in."})
        # The hotel must have room for every batch that overlaps in these dates.
        overlapping = BatchAccommodation.objects.filter(
            accommodation=hotel, check_in__lt=check_out, check_out__gt=check_in).select_related("batch")
        if self.instance:
            overlapping = overlapping.exclude(pk=self.instance.pk)
        needed = batch.capacity + sum(s.batch.capacity for s in overlapping)
        if needed > hotel.capacity:
            raise serializers.ValidationError(
                f"Hotel capacity ({hotel.capacity}) exceeded for these dates (would need {needed}).")
        return attrs
