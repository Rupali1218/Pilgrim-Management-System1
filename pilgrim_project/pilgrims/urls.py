from django.urls import include, path
from rest_framework.authtoken.views import obtain_auth_token
from rest_framework.permissions import AllowAny
from rest_framework.routers import APIRootView, DefaultRouter

from . import views


class PublicAPIRootView(APIRootView):
    """The API home only lists links, so it is open (the data itself is protected)."""
    permission_classes = [AllowAny]


class PmsRouter(DefaultRouter):
    APIRootView = PublicAPIRootView


router = PmsRouter()
router.register("pilgrims", views.PilgrimViewSet, basename="pilgrim")
router.register("packages", views.PackageViewSet, basename="package")
router.register("bookings", views.BookingViewSet, basename="booking")
router.register("batches", views.BatchViewSet, basename="batch")
router.register("payments", views.PaymentViewSet, basename="payment")
router.register("documents", views.DocumentViewSet, basename="document")
router.register("transports", views.TransportViewSet, basename="transport")
router.register("accommodations", views.AccommodationViewSet, basename="accommodation")
router.register("batch-stays", views.BatchAccommodationViewSet, basename="batchstay")

urlpatterns = [
    path("auth/register/", views.register, name="register"),
    path("auth/login/", obtain_auth_token, name="login"),
    path("reports/summary/", views.summary_report, name="summary-report"),
    path("", include(router.urls)),
]
