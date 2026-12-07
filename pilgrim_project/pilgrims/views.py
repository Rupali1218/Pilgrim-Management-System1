from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Count, Sum
from rest_framework import mixins, permissions, status, viewsets
from rest_framework.authtoken.models import Token
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from .models import (
    Accommodation, Batch, BatchAccommodation, Booking, Document, Package,
    Payment, Pilgrim, Transport, User,
)
from .permissions import IsStaffRole
from .serializers import (
    AccommodationSerializer, AssignBatchSerializer, BatchAccommodationSerializer, BatchSerializer,
    BookingSerializer, DocumentSerializer, PackageSerializer, PaymentSerializer, PilgrimSerializer,
    RegisterSerializer, ReviewSerializer, TransportSerializer,
)


def run_rule(func, *args):
    """Model rules raise Django errors; turn them into a clean 400 response."""
    try:
        func(*args)
    except DjangoValidationError as exc:
        raise ValidationError({"detail": exc.messages})


@api_view(["POST"])
@permission_classes([permissions.AllowAny])
def register(request):
    serializer = RegisterSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    pilgrim = serializer.save()
    token, _ = Token.objects.get_or_create(user=pilgrim.user)
    return Response({"token": token.key, "username": pilgrim.user.username, "role": pilgrim.user.role},
                    status=status.HTTP_201_CREATED)


class StaffWriteMixin:
    """Everyone logged in can read; only admin / staff can change."""

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [permissions.IsAuthenticated()]
        return [IsStaffRole()]


# ------------------------------------------------------------------ 1. pilgrims
class PilgrimViewSet(viewsets.ModelViewSet):
    serializer_class = PilgrimSerializer

    def get_queryset(self):
        user = self.request.user
        if user.is_staff_role:
            qs = Pilgrim.objects.all()
            q = self.request.query_params.get("search")
            return qs.filter(full_name__icontains=q) if q else qs
        return Pilgrim.objects.filter(user=user)  # a pilgrim sees only own profile

    def get_permissions(self):
        if self.action in ("create", "destroy"):
            return [IsStaffRole()]
        return [permissions.IsAuthenticated()]

    def create(self, request, *args, **kwargs):
        raise ValidationError({"detail": "Pilgrims register themselves at /api/auth/register/."})


# ------------------------------------------------------------------ 2. packages, bookings, batches
class PackageViewSet(StaffWriteMixin, viewsets.ModelViewSet):
    serializer_class = PackageSerializer

    def get_queryset(self):
        qs = Package.objects.all()
        if not self.request.user.is_staff_role:
            qs = qs.filter(is_active=True)
        return qs

    def perform_destroy(self, instance):
        if instance.bookings.exists():
            raise ValidationError({"detail": "Package has bookings. Deactivate it instead of deleting."})
        instance.delete()


class BookingViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin,
                     mixins.DestroyModelMixin, viewsets.GenericViewSet):
    serializer_class = BookingSerializer

    def get_queryset(self):
        user = self.request.user
        qs = Booking.objects.select_related("pilgrim", "package")
        if not user.is_staff_role:
            qs = qs.filter(pilgrim__user=user)
        p = self.request.query_params
        if p.get("status"):
            qs = qs.filter(status=p["status"].upper())
        if p.get("package"):
            qs = qs.filter(package_id=p["package"])
        return qs

    def get_permissions(self):
        if self.action in ("confirm", "assign_batch", "destroy"):
            return [IsStaffRole()]
        return [permissions.IsAuthenticated()]

    def destroy(self, request, *args, **kwargs):
        booking = self.get_object()
        if booking.payments.exists():
            raise ValidationError({"detail": "Booking has payments. Cancel it instead of deleting."})
        return super().destroy(request, *args, **kwargs)

    @action(detail=True, methods=["post"])
    def confirm(self, request, pk=None):
        booking = self.get_object()
        run_rule(booking.confirm)
        return Response(self.get_serializer(booking).data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        booking = self.get_object()
        run_rule(booking.cancel)
        return Response(self.get_serializer(booking).data)

    @action(detail=True, methods=["post"], url_path="assign-batch")
    def assign_batch(self, request, pk=None):
        booking = self.get_object()
        ser = AssignBatchSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        run_rule(booking.assign_batch, ser.validated_data["batch"])
        return Response(self.get_serializer(booking).data)


class BatchViewSet(StaffWriteMixin, viewsets.ModelViewSet):
    serializer_class = BatchSerializer

    def get_queryset(self):
        user = self.request.user
        qs = Batch.objects.select_related("package")
        if not user.is_staff_role:
            qs = qs.filter(bookings__pilgrim__user=user).exclude(bookings__status=Booking.CANCELLED).distinct()
        return qs

    def perform_destroy(self, instance):
        if instance.bookings.exists():
            raise ValidationError({"detail": "Batch has members. Move them out first."})
        instance.delete()

    @action(detail=True, methods=["get"], permission_classes=[IsStaffRole])
    def members(self, request, pk=None):
        batch = self.get_object()
        rows = batch.bookings.exclude(status=Booking.CANCELLED).select_related("pilgrim")
        return Response([{"booking": b.id, "pilgrim": b.pilgrim.full_name, "phone": b.pilgrim.phone} for b in rows])


# ------------------------------------------------------------------ 3. payments and documents
class PaymentViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin,
                     viewsets.GenericViewSet):
    serializer_class = PaymentSerializer

    def get_queryset(self):
        user = self.request.user
        qs = Payment.objects.select_related("booking")
        if not user.is_staff_role:
            qs = qs.filter(booking__pilgrim__user=user)
        if self.request.query_params.get("status"):
            qs = qs.filter(status=self.request.query_params["status"].upper())
        return qs

    def get_permissions(self):
        if self.action in ("verify", "reject"):
            return [IsStaffRole()]
        return [permissions.IsAuthenticated()]

    @action(detail=True, methods=["post"])
    def verify(self, request, pk=None):
        payment = self.get_object()
        run_rule(payment.review, Payment.VERIFIED, request.user)
        return Response(self.get_serializer(payment).data)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        payment = self.get_object()
        run_rule(payment.review, Payment.REJECTED, request.user)
        return Response(self.get_serializer(payment).data)


class DocumentViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin,
                      viewsets.GenericViewSet):
    serializer_class = DocumentSerializer

    def get_queryset(self):
        user = self.request.user
        qs = Document.objects.select_related("pilgrim")
        if not user.is_staff_role:
            qs = qs.filter(pilgrim__user=user)
        if self.request.query_params.get("status"):
            qs = qs.filter(status=self.request.query_params["status"].upper())
        return qs

    def get_permissions(self):
        if self.action in ("verify", "reject"):
            return [IsStaffRole()]
        return [permissions.IsAuthenticated()]

    def _review(self, request, new_status):
        document = self.get_object()
        ser = ReviewSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        remarks = ser.validated_data.get("remarks", "")
        if new_status == Document.REJECTED and not remarks:
            raise ValidationError({"remarks": "Give a reason when rejecting a document."})
        run_rule(document.review, new_status, request.user, remarks)
        return Response(self.get_serializer(document).data)

    @action(detail=True, methods=["post"])
    def verify(self, request, pk=None):
        return self._review(request, Document.VERIFIED)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        return self._review(request, Document.REJECTED)


# ------------------------------------------------------------------ 4. transport and accommodation
class TransportViewSet(StaffWriteMixin, viewsets.ModelViewSet):
    serializer_class = TransportSerializer

    def get_queryset(self):
        user = self.request.user
        qs = Transport.objects.all()
        if not user.is_staff_role:
            qs = qs.filter(batch__bookings__pilgrim__user=user).distinct()
        return qs


class AccommodationViewSet(viewsets.ModelViewSet):
    serializer_class = AccommodationSerializer
    queryset = Accommodation.objects.all()
    permission_classes = [IsStaffRole]


class BatchAccommodationViewSet(StaffWriteMixin, viewsets.ModelViewSet):
    serializer_class = BatchAccommodationSerializer

    def get_queryset(self):
        user = self.request.user
        qs = BatchAccommodation.objects.select_related("accommodation", "batch")
        if not user.is_staff_role:
            qs = qs.filter(batch__bookings__pilgrim__user=user).distinct()
        return qs


# ------------------------------------------------------------------ 5. dashboard and reports
@api_view(["GET"])
@permission_classes([IsStaffRole])
def summary_report(request):
    booking_counts = dict(Booking.objects.values_list("status").annotate(n=Count("id")))
    revenue = Payment.objects.filter(status=Payment.VERIFIED).aggregate(s=Sum("amount"))["s"] or Decimal("0")
    revenue = Decimal(revenue).quantize(Decimal("0.01"))  # always 2 decimals, like every other amount
    return Response({
        "pilgrims_total": Pilgrim.objects.count(),
        "bookings_by_status": {s: booking_counts.get(s, 0) for s in ("PENDING", "CONFIRMED", "CANCELLED")},
        "revenue_verified": str(revenue),
        "payments_waiting_verification": Payment.objects.filter(status=Payment.PENDING).count(),
        "documents_waiting_verification": Document.objects.filter(status=Document.PENDING).count(),
        "packages": [
            {"id": p.id, "name": p.name, "capacity": p.capacity, "seats_taken": p.seats_taken, "seats_left": p.seats_left}
            for p in Package.objects.all()
        ],
        "batches": [
            {"id": b.id, "name": b.name, "package": b.package.name, "members": b.members_count, "capacity": b.capacity}
            for b in Batch.objects.select_related("package")
        ],
    })
