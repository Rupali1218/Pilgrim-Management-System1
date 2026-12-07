from datetime import date, datetime, timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from pilgrims.models import Accommodation, Batch, Package, Pilgrim, Transport, User


class Command(BaseCommand):
    help = "Create demo data: admin, staff, 2 pilgrims, 2 packages, a batch, a hotel (password: demo12345)."

    def handle(self, *args, **options):
        pw = "demo12345"
        if not User.objects.filter(username="admin").exists():
            User.objects.create_superuser("admin", "admin@example.com", pw, role=User.ADMIN)
        if not User.objects.filter(username="staff1").exists():
            User.objects.create_user("staff1", password=pw, role=User.STAFF)

        for username, name, phone, dob in [
            ("ramesh", "Ramesh Kulkarni", "9811111111", date(1970, 5, 14)),
            ("sunita", "Sunita Deshmukh", "9822222222", date(1965, 9, 2)),
        ]:
            if not User.objects.filter(username=username).exists():
                u = User.objects.create_user(username, password=pw, role=User.PILGRIM)
                Pilgrim.objects.create(user=u, full_name=name, phone=phone, date_of_birth=dob)

        if not Package.objects.exists():
            today = date.today()
            p1 = Package.objects.create(
                name="Char Dham Yatra 12 days", description="Yamunotri, Gangotri, Kedarnath, Badrinath",
                price=65000, start_date=today + timedelta(days=60), end_date=today + timedelta(days=72), capacity=40)
            Package.objects.create(
                name="Varanasi and Prayagraj 5 days", description="Ganga aarti, Sangam snan",
                price=22000, start_date=today + timedelta(days=45), end_date=today + timedelta(days=50), capacity=25)
            batch = Batch.objects.create(package=p1, name="Batch A", departure_date=p1.start_date,
                                         capacity=20, leader_name="Mohan Rao", leader_phone="9800000001")
            dep = timezone.make_aware(datetime.combine(p1.start_date, datetime.min.time())) + timedelta(hours=6)
            Transport.objects.create(batch=batch, mode="BUS", from_city="Pune", to_city="Haridwar",
                                     departure_time=dep, arrival_time=dep + timedelta(hours=30),
                                     vehicle_details="AC Volvo, 2 buses")
            Accommodation.objects.create(name="Ganga View Dharamshala", city="Haridwar",
                                         address="Har Ki Pauri road", capacity=60)

        self.stdout.write(self.style.SUCCESS(
            "Demo data ready. Users: admin, staff1 (staff), ramesh, sunita (pilgrims) | password: demo12345"))
