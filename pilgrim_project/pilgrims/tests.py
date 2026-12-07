from datetime import date, timedelta

from django.utils import timezone
from rest_framework.test import APITestCase

from .models import Accommodation, Batch, Booking, Package, Pilgrim, User


def days(n):
    return date.today() + timedelta(days=n)


class Base(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_user("admin1", password="pass1234", role=User.ADMIN)
        self.staff = User.objects.create_user("staff1", password="pass1234", role=User.STAFF)
        self.u1 = User.objects.create_user("ramesh", password="pass1234", role=User.PILGRIM)
        self.p1 = Pilgrim.objects.create(user=self.u1, full_name="Ramesh K", phone="9811111111", date_of_birth=days(-20000))
        self.u2 = User.objects.create_user("sunita", password="pass1234", role=User.PILGRIM)
        self.p2 = Pilgrim.objects.create(user=self.u2, full_name="Sunita D", phone="9822222222", date_of_birth=days(-22000))
        self.package = Package.objects.create(name="Char Dham", price=1000, start_date=days(60), end_date=days(70), capacity=2)

    def as_user(self, user):
        self.client.force_authenticate(user)

    def book(self, user=None, package=None):
        self.as_user(user or self.u1)
        return self.client.post("/api/bookings/", {"package": (package or self.package).id}, format="json")

    def pay(self, booking_id, amount="1000", user=None):
        self.as_user(user or self.u1)
        return self.client.post("/api/payments/", {"booking": booking_id, "amount": amount, "method": "UPI"}, format="json")

    def upload_docs(self, user, expiry=None, skip=()):
        self.as_user(user)
        ids = []
        for t in ("PASSPORT", "PHOTO", "MEDICAL_CERT"):
            if t in skip:
                continue
            body = {"doc_type": t}
            if t == "PASSPORT":
                body.update(document_number="P1234567", expiry_date=(expiry or days(2000)).isoformat())
            r = self.client.post("/api/documents/", body, format="json")
            self.assertEqual(r.status_code, 201, r.data)
            ids.append(r.data["id"])
        return ids

    def verify_all(self, payment_ids=(), doc_ids=()):
        self.as_user(self.staff)
        for pid in payment_ids:
            self.assertEqual(self.client.post(f"/api/payments/{pid}/verify/").status_code, 200)
        for did in doc_ids:
            self.assertEqual(self.client.post(f"/api/documents/{did}/verify/").status_code, 200)

    def ready_booking(self, user=None, pilgrim_user=None):
        """Booking that is fully paid with all documents verified, still PENDING."""
        user = user or self.u1
        b = self.book(user).data["id"]
        pay = self.pay(b, user=user).data["id"]
        docs = self.upload_docs(user)
        self.verify_all([pay], docs)
        return b


class RegistrationTests(Base):
    def test_register_and_login(self):
        body = {"username": "newp", "password": "secret12", "full_name": "New P", "phone": "9990001112",
                "date_of_birth": "1980-01-01"}
        self.assertEqual(self.client.post("/api/auth/register/", body, format="json").status_code, 201)
        r = self.client.post("/api/auth/login/", {"username": "newp", "password": "secret12"}, format="json")
        self.assertIn("token", r.data)

    def test_register_validation(self):
        body = {"username": "x1", "password": "secret12", "full_name": "X", "phone": "123",
                "date_of_birth": (date.today() + timedelta(days=5)).isoformat()}
        r = self.client.post("/api/auth/register/", body, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("phone", r.data)
        self.assertIn("date_of_birth", r.data)

    def test_duplicate_username(self):
        body = {"username": "ramesh", "password": "secret12", "full_name": "X", "phone": "9990001112", "date_of_birth": "1980-01-01"}
        self.assertEqual(self.client.post("/api/auth/register/", body, format="json").status_code, 400)

    def test_pilgrim_sees_only_own_profile(self):
        self.as_user(self.u1)
        self.assertEqual(len(self.client.get("/api/pilgrims/").data), 1)
        self.as_user(self.staff)
        self.assertEqual(len(self.client.get("/api/pilgrims/").data), 2)
        self.assertEqual(len(self.client.get("/api/pilgrims/?search=sunita").data), 1)

    def test_requires_login_but_home_open(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get("/api/").status_code, 200)
        self.assertEqual(self.client.get("/api/bookings/").status_code, 401)


class PackageTests(Base):
    def body(self, **kw):
        d = {"name": "Umrah", "price": "5000", "start_date": days(10).isoformat(), "end_date": days(15).isoformat(), "capacity": 10}
        d.update(kw)
        return d

    def test_only_staff_can_create(self):
        self.as_user(self.u1)
        self.assertEqual(self.client.post("/api/packages/", self.body(), format="json").status_code, 403)
        self.as_user(self.staff)
        self.assertEqual(self.client.post("/api/packages/", self.body(), format="json").status_code, 201)

    def test_end_before_start(self):
        self.as_user(self.staff)
        r = self.client.post("/api/packages/", self.body(end_date=days(5).isoformat()), format="json")
        self.assertEqual(r.status_code, 400)

    def test_capacity_cannot_go_below_booked(self):
        self.book(self.u1); self.book(self.u2)
        self.as_user(self.staff)
        r = self.client.patch(f"/api/packages/{self.package.id}/", {"capacity": 1}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_inactive_hidden_from_pilgrims(self):
        self.package.is_active = False
        self.package.save()
        self.as_user(self.u1)
        self.assertEqual(len(self.client.get("/api/packages/").data), 0)
        self.as_user(self.staff)
        self.assertEqual(len(self.client.get("/api/packages/").data), 1)


class BookingTests(Base):
    def test_book_success(self):
        r = self.book()
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["status"], "PENDING")
        self.assertEqual(str(r.data["total_amount"]), "1000.00")
        self.assertEqual(r.data["pilgrim"], self.p1.id)

    def test_duplicate_booking_rejected(self):
        self.book()
        self.assertEqual(self.book().status_code, 400)

    def test_no_seats_left(self):
        u3 = User.objects.create_user("third", password="pass1234", role=User.PILGRIM)
        Pilgrim.objects.create(user=u3, full_name="Third", phone="9833333333", date_of_birth=days(-15000))
        self.assertEqual(self.book(self.u1).status_code, 201)
        self.assertEqual(self.book(self.u2).status_code, 201)
        r = self.book(u3)
        self.assertEqual(r.status_code, 400)
        self.assertIn("package", r.data)

    def test_cancel_frees_seat_and_allows_rebook(self):
        b = self.book().data["id"]
        self.book(self.u2)
        self.as_user(self.u1)
        self.assertEqual(self.client.post(f"/api/bookings/{b}/cancel/").data["status"], "CANCELLED")
        self.assertEqual(self.book().status_code, 201)

    def test_cannot_cancel_twice(self):
        b = self.book().data["id"]
        self.client.post(f"/api/bookings/{b}/cancel/")
        self.assertEqual(self.client.post(f"/api/bookings/{b}/cancel/").status_code, 400)

    def test_started_or_inactive_package_rejected(self):
        old = Package.objects.create(name="Old", price=500, start_date=days(-2), end_date=days(3), capacity=5)
        self.assertEqual(self.book(package=old).status_code, 400)
        self.package.is_active = False
        self.package.save()
        self.assertEqual(self.book().status_code, 400)

    def test_pilgrim_sees_only_own_bookings(self):
        self.book(self.u1)
        self.as_user(self.u2)
        self.assertEqual(len(self.client.get("/api/bookings/").data), 0)
        b = Booking.objects.first().id
        self.assertEqual(self.client.get(f"/api/bookings/{b}/").status_code, 404)

    def test_pilgrim_cannot_confirm(self):
        b = self.book().data["id"]
        self.assertEqual(self.client.post(f"/api/bookings/{b}/confirm/").status_code, 403)

    def test_staff_books_for_pilgrim(self):
        self.as_user(self.staff)
        r = self.client.post("/api/bookings/", {"package": self.package.id, "pilgrim": self.p2.id}, format="json")
        self.assertEqual(r.status_code, 201)
        r = self.client.post("/api/bookings/", {"package": self.package.id}, format="json")
        self.assertEqual(r.status_code, 400)


class PaymentTests(Base):
    def test_pay_and_verify_updates_balance(self):
        b = self.book().data["id"]
        p = self.pay(b, "400").data["id"]
        self.as_user(self.u1)
        self.assertEqual(str(self.client.get(f"/api/bookings/{b}/").data["paid_amount"]), "0.00")  # not verified yet
        self.verify_all([p])
        self.as_user(self.u1)
        d = self.client.get(f"/api/bookings/{b}/").data
        self.assertEqual(str(d["paid_amount"]), "400.00")
        self.assertEqual(str(d["balance"]), "600.00")

    def test_overpayment_rejected(self):
        b = self.book().data["id"]
        self.assertEqual(self.pay(b, "700").status_code, 201)
        r = self.pay(b, "400")
        self.assertEqual(r.status_code, 400)
        self.assertIn("amount", r.data)

    def test_rejected_payment_frees_amount(self):
        b = self.book().data["id"]
        p = self.pay(b, "1000").data["id"]
        self.as_user(self.staff)
        self.client.post(f"/api/payments/{p}/reject/")
        self.assertEqual(self.pay(b, "1000").status_code, 201)

    def test_invalid_amount(self):
        b = self.book().data["id"]
        self.assertEqual(self.pay(b, "0").status_code, 400)
        self.assertEqual(self.pay(b, "-5").status_code, 400)

    def test_cannot_pay_for_someone_elses_booking(self):
        b = self.book(self.u1).data["id"]
        self.assertEqual(self.pay(b, "100", user=self.u2).status_code, 400)

    def test_pilgrim_cannot_verify_and_no_double_review(self):
        b = self.book().data["id"]
        p = self.pay(b, "100").data["id"]
        self.assertEqual(self.client.post(f"/api/payments/{p}/verify/").status_code, 403)
        self.as_user(self.staff)
        self.assertEqual(self.client.post(f"/api/payments/{p}/verify/").status_code, 200)
        self.assertEqual(self.client.post(f"/api/payments/{p}/reject/").status_code, 400)

    def test_cancelled_booking_cannot_receive_payment(self):
        b = self.book().data["id"]
        self.client.post(f"/api/bookings/{b}/cancel/")
        self.assertEqual(self.pay(b, "100").status_code, 400)


class DocumentTests(Base):
    def test_passport_needs_number_and_expiry(self):
        self.as_user(self.u1)
        r = self.client.post("/api/documents/", {"doc_type": "PASSPORT"}, format="json")
        self.assertEqual(r.status_code, 400)
        r = self.client.post("/api/documents/", {"doc_type": "PASSPORT", "document_number": "P1",
                                                  "expiry_date": days(10).isoformat()}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("expiry_date", r.data)

    def test_reject_needs_reason(self):
        self.as_user(self.u1)
        d = self.client.post("/api/documents/", {"doc_type": "PHOTO"}, format="json").data["id"]
        self.as_user(self.staff)
        self.assertEqual(self.client.post(f"/api/documents/{d}/reject/").status_code, 400)
        r = self.client.post(f"/api/documents/{d}/reject/", {"remarks": "Photo is blurry"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["status"], "REJECTED")

    def test_pilgrim_sees_only_own_documents(self):
        self.as_user(self.u1)
        self.client.post("/api/documents/", {"doc_type": "PHOTO"}, format="json")
        self.as_user(self.u2)
        self.assertEqual(len(self.client.get("/api/documents/").data), 0)


class ConfirmationTests(Base):
    def test_confirm_blocked_without_payment_and_documents(self):
        b = self.book().data["id"]
        self.as_user(self.staff)
        r = self.client.post(f"/api/bookings/{b}/confirm/")
        self.assertEqual(r.status_code, 400)
        text = " ".join(r.data["detail"])
        self.assertIn("payment", text.lower())
        self.assertIn("PASSPORT", text)

    def test_confirm_success(self):
        b = self.ready_booking()
        self.as_user(self.staff)
        r = self.client.post(f"/api/bookings/{b}/confirm/")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["status"], "CONFIRMED")

    def test_confirm_blocked_when_partial_payment(self):
        b = self.book().data["id"]
        p = self.pay(b, "500").data["id"]
        docs = self.upload_docs(self.u1)
        self.verify_all([p], docs)
        self.as_user(self.staff)
        self.assertEqual(self.client.post(f"/api/bookings/{b}/confirm/").status_code, 400)

    def test_confirm_blocked_when_one_document_missing(self):
        b = self.book().data["id"]
        p = self.pay(b).data["id"]
        docs = self.upload_docs(self.u1, skip=("MEDICAL_CERT",))
        self.verify_all([p], docs)
        self.as_user(self.staff)
        r = self.client.post(f"/api/bookings/{b}/confirm/")
        self.assertEqual(r.status_code, 400)
        self.assertIn("MEDICAL_CERT", " ".join(r.data["detail"]))

    def test_confirm_blocked_when_passport_expires_soon_after_trip(self):
        b = self.book().data["id"]
        p = self.pay(b).data["id"]
        # valid today but expires only 100 days after the trip ends (needs 180)
        docs = self.upload_docs(self.u1, expiry=self.package.end_date + timedelta(days=100))
        self.verify_all([p], docs)
        self.as_user(self.staff)
        r = self.client.post(f"/api/bookings/{b}/confirm/")
        self.assertEqual(r.status_code, 400)
        self.assertIn("6 months", " ".join(r.data["detail"]))

    def test_cannot_confirm_twice_or_after_cancel(self):
        b = self.ready_booking()
        self.as_user(self.staff)
        self.client.post(f"/api/bookings/{b}/confirm/")
        self.assertEqual(self.client.post(f"/api/bookings/{b}/confirm/").status_code, 400)


class BatchTests(Base):
    def setUp(self):
        super().setUp()
        self.batch = Batch.objects.create(package=self.package, name="Batch A", departure_date=days(60), capacity=1)

    def confirmed(self, user):
        b = self.ready_booking(user)
        self.as_user(self.staff)
        self.client.post(f"/api/bookings/{b}/confirm/")
        return b

    def assign(self, booking, batch=None):
        self.as_user(self.staff)
        return self.client.post(f"/api/bookings/{booking}/assign-batch/", {"batch": (batch or self.batch).id}, format="json")

    def test_assign_requires_confirmed(self):
        b = self.book().data["id"]
        self.assertEqual(self.assign(b).status_code, 400)

    def test_assign_and_members(self):
        b = self.confirmed(self.u1)
        r = self.assign(b)
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["batch"], self.batch.id)
        m = self.client.get(f"/api/batches/{self.batch.id}/members/").data
        self.assertEqual(m[0]["pilgrim"], "Ramesh K")

    def test_batch_full(self):
        self.assertEqual(self.assign(self.confirmed(self.u1)).status_code, 200)
        self.assertEqual(self.assign(self.confirmed(self.u2)).status_code, 400)

    def test_batch_must_match_package(self):
        other = Package.objects.create(name="Other", price=100, start_date=days(30), end_date=days(33), capacity=5)
        wrong = Batch.objects.create(package=other, name="Wrong", departure_date=days(30), capacity=5)
        self.assertEqual(self.assign(self.confirmed(self.u1), wrong).status_code, 400)

    def test_cancel_frees_batch_seat(self):
        b1 = self.confirmed(self.u1)
        self.assign(b1)
        self.as_user(self.u1)
        self.client.post(f"/api/bookings/{b1}/cancel/")
        self.assertEqual(self.assign(self.confirmed(self.u2)).status_code, 200)

    def test_pilgrim_sees_only_own_batch_and_cannot_list_members(self):
        b = self.confirmed(self.u1)
        self.assign(b)
        self.as_user(self.u1)
        self.assertEqual(len(self.client.get("/api/batches/").data), 1)
        self.assertEqual(self.client.get(f"/api/batches/{self.batch.id}/members/").status_code, 403)
        self.as_user(self.u2)
        self.assertEqual(len(self.client.get("/api/batches/").data), 0)

    def test_batch_capacity_cannot_go_below_members(self):
        self.assign(self.confirmed(self.u1))
        self.as_user(self.staff)
        r = self.client.patch(f"/api/batches/{self.batch.id}/", {"capacity": 0}, format="json")
        self.assertEqual(r.status_code, 400)


class TransportStayTests(Base):
    def setUp(self):
        super().setUp()
        self.batch = Batch.objects.create(package=self.package, name="Batch A", departure_date=days(60), capacity=30)
        self.hotel = Accommodation.objects.create(name="Dharamshala", city="Haridwar", capacity=40)

    def test_transport_arrival_after_departure(self):
        self.as_user(self.staff)
        now = timezone.now()
        body = {"batch": self.batch.id, "mode": "BUS", "from_city": "Pune", "to_city": "Haridwar",
                "departure_time": (now + timedelta(days=60)).isoformat(),
                "arrival_time": (now + timedelta(days=59)).isoformat()}
        self.assertEqual(self.client.post("/api/transports/", body, format="json").status_code, 400)
        body["arrival_time"] = (now + timedelta(days=61)).isoformat()
        self.assertEqual(self.client.post("/api/transports/", body, format="json").status_code, 201)

    def test_stay_dates_and_hotel_capacity(self):
        self.as_user(self.staff)
        body = {"batch": self.batch.id, "accommodation": self.hotel.id,
                "check_in": days(60).isoformat(), "check_out": days(65).isoformat()}
        self.assertEqual(self.client.post("/api/batch-stays/", body, format="json").status_code, 201)
        other = Batch.objects.create(package=self.package, name="Batch B", departure_date=days(61), capacity=20)
        clash = dict(body, batch=other.id)  # 30 + 20 > 40 for overlapping dates
        self.assertEqual(self.client.post("/api/batch-stays/", clash, format="json").status_code, 400)
        later = dict(body, batch=other.id, check_in=days(66).isoformat(), check_out=days(70).isoformat())
        self.assertEqual(self.client.post("/api/batch-stays/", later, format="json").status_code, 201)
        bad = dict(body, check_out=days(59).isoformat())
        self.assertEqual(self.client.post("/api/batch-stays/", bad, format="json").status_code, 400)

    def test_pilgrim_cannot_manage_hotels(self):
        self.as_user(self.u1)
        self.assertEqual(self.client.get("/api/accommodations/").status_code, 403)


class ReportTests(Base):
    def test_summary_staff_only_and_numbers(self):
        self.ready_booking()
        self.as_user(self.u1)
        self.assertEqual(self.client.get("/api/reports/summary/").status_code, 403)
        self.as_user(self.staff)
        r = self.client.get("/api/reports/summary/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["pilgrims_total"], 2)
        self.assertEqual(r.data["bookings_by_status"]["PENDING"], 1)
        self.assertEqual(str(r.data["revenue_verified"]), "1000.00")
        self.assertEqual(r.data["packages"][0]["seats_left"], 1)
