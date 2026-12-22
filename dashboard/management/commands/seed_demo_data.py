"""Create clearly labelled FICTIONAL sample data for local development only.

    python manage.py seed_demo_data

Every record created here is marked as a SAMPLE. These are not real RAB records.
Do not run this command on a production database.
"""
from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from bookings.models import Booking
from bookings.services import accept_booking, create_booking
from machinery.models import Machinery, MachineryCategory
from maintenance.services import report_maintenance, update_maintenance_status
from tracking.models import MachineryLocation
from tracking.services import record_location

SAMPLE_PASSWORD = "SamplePass!2026"
SAMPLE_EMAIL_DOMAIN = "example.test"


class Command(BaseCommand):
    help = "Create fictional, clearly labelled sample data for development."

    @transaction.atomic
    def handle(self, *args, **options):
        if User.objects.filter(username="sample_owner1").exists():
            self.stdout.write(self.style.WARNING(
                "Sample data already exists. Nothing was changed."
            ))
            return

        # ---------- categories
        categories = {}
        for name, description in [
            ("Tractors", "Four-wheel tractors for land preparation and transport."),
            ("Power Tillers", "Two-wheel walk-behind tillers for small farms."),
            ("Cultivators", "Inter-row cultivation and weeding machinery."),
            ("Ploughing Machinery", "Ploughs and disc harrows."),
            ("Harvesters", "Crop harvesting machinery."),
            ("Sprayers", "Crop protection spraying equipment."),
            ("Water Pumps", "Water pumping machines for irrigation."),
        ]:
            categories[name], _ = MachineryCategory.objects.get_or_create(
                name=name, defaults={"description": description}
            )

        # ---------- sample users (fictional names and contact details)
        def sample_user(username, role, full_name, district, province, phone):
            user = User.objects.create_user(
                username=username,
                email=f"{username}@{SAMPLE_EMAIL_DOMAIN}",
                password=SAMPLE_PASSWORD,
                role=role,
                phone=phone,
            )
            profile = user.profile
            profile.full_name = full_name
            profile.phone = phone
            profile.province = province
            profile.district = district
            profile.sector = "Sample Sector"
            profile.cell = "Sample Cell"
            profile.address = "Sample address (fictional)"
            profile.save()
            return user

        owner1 = sample_user("sample_owner1", User.Role.OWNER, "SAMPLE Owner One (fictional)",
                             "Kayonza", "Eastern", "+250 000 000 101")
        owner2 = sample_user("sample_owner2", User.Role.OWNER, "SAMPLE Owner Two (fictional)",
                             "Rwamagana", "Eastern", "+250 000 000 102")
        owner3 = sample_user("sample_owner3", User.Role.OWNER, "SAMPLE Owner Three (fictional)",
                             "Musanze", "Northern", "+250 000 000 103")
        customer1 = sample_user("sample_customer1", User.Role.CUSTOMER, "SAMPLE Farmer One (fictional)",
                                "Gasabo", "Kigali City", "+250 000 000 201")
        customer2 = sample_user("sample_customer2", User.Role.CUSTOMER, "SAMPLE Farmer Two (fictional)",
                                "Huye", "Southern", "+250 000 000 202")

        owner1.owner_profile.organization_name = "SAMPLE Cooperative A (fictional)"
        owner1.owner_profile.save()

        # ---------- machinery (names start with SAMPLE)
        def sample_machine(**kwargs):
            description = "SAMPLE RECORD - fictional demonstration machinery. Not a real RAB record."
            kwargs.setdefault("category", categories["Tractors"])
            kwargs["description"] = description
            return Machinery.objects.create(**kwargs)

        m1 = sample_machine(
            name="SAMPLE Tractor A", category=categories["Tractors"],
            machinery_type=Machinery.Type.TRACTOR, registration_number="SAMPLE-REG-001",
            manufacturer="SampleMake", model="S-100", year_of_manufacture=2019,
            owner=owner1.owner_profile, province="Eastern", district="Kayonza",
            sector="Sample Sector", cell="Sample Cell",
            latitude=Decimal("-1.883300"), longitude=Decimal("30.616700"),
            daily_price=Decimal("45000.00"), weekly_price=Decimal("250000.00"),
        )
        m2 = sample_machine(
            name="SAMPLE Power Tiller B", category=categories["Power Tillers"],
            machinery_type=Machinery.Type.POWER_TILLER, registration_number="SAMPLE-REG-002",
            manufacturer="SampleMake", model="PT-7", year_of_manufacture=2021,
            owner=owner1.owner_profile, province="Eastern", district="Rwamagana",
            sector="Sample Sector", cell="Sample Cell",
            latitude=Decimal("-1.948600"), longitude=Decimal("30.434700"),
            daily_price=Decimal("20000.00"), weekly_price=Decimal("110000.00"),
        )
        m3 = sample_machine(
            name="SAMPLE Cultivator C", category=categories["Cultivators"],
            machinery_type=Machinery.Type.CULTIVATOR, registration_number="SAMPLE-REG-003",
            manufacturer="SampleMake", model="C-20", year_of_manufacture=2020,
            owner=owner2.owner_profile, province="Eastern", district="Ngoma",
            sector="Sample Sector", cell="Sample Cell",
            latitude=Decimal("-2.183300"), longitude=Decimal("30.500000"),
            daily_price=Decimal("18000.00"), weekly_price=Decimal("95000.00"),
        )
        m4 = sample_machine(
            name="SAMPLE Plough D", category=categories["Ploughing Machinery"],
            machinery_type=Machinery.Type.PLOUGH, registration_number="SAMPLE-REG-004",
            manufacturer="SampleMake", model="P-3", year_of_manufacture=2018,
            owner=owner2.owner_profile, province="Eastern", district="Rwamagana",
            sector="Sample Sector", cell="Sample Cell",
            latitude=Decimal("-1.950000"), longitude=Decimal("30.430000"),
            daily_price=Decimal("15000.00"), weekly_price=Decimal("80000.00"),
        )
        m5 = sample_machine(
            name="SAMPLE Harvester E", category=categories["Harvesters"],
            machinery_type=Machinery.Type.HARVESTER, registration_number="SAMPLE-REG-005",
            manufacturer="SampleMake", model="H-9", year_of_manufacture=2022,
            owner=owner3.owner_profile, province="Northern", district="Musanze",
            sector="Sample Sector", cell="Sample Cell",
            latitude=Decimal("-1.499800"), longitude=Decimal("29.634900"),
            daily_price=Decimal("80000.00"), weekly_price=Decimal("450000.00"),
        )
        m6 = sample_machine(
            name="SAMPLE Water Pump F", category=categories["Water Pumps"],
            machinery_type=Machinery.Type.WATER_PUMP, registration_number="SAMPLE-REG-006",
            manufacturer="SampleMake", model="WP-4", year_of_manufacture=2022,
            owner=owner1.owner_profile, province="Eastern", district="Kayonza",
            sector="Sample Sector", cell="Sample Cell",
            latitude=Decimal("-1.883300"), longitude=Decimal("30.616700"),
            daily_price=Decimal("25000.00"), weekly_price=Decimal("130000.00"),
        )

        # Manual location records by the owners (these are sample coordinates, not GPS data).
        record_location(m1, m1.latitude, m1.longitude, source=MachineryLocation.Source.MANUAL, recorded_by=owner1)
        record_location(m2, m2.latitude, m2.longitude, source=MachineryLocation.Source.MANUAL, recorded_by=owner1)
        record_location(m3, m3.latitude, m3.longitude, source=MachineryLocation.Source.MANUAL, recorded_by=owner2)
        record_location(m4, m4.latitude, m4.longitude, source=MachineryLocation.Source.MANUAL, recorded_by=owner2)
        record_location(m5, m5.latitude, m5.longitude, source=MachineryLocation.Source.MANUAL, recorded_by=owner3)

        # ---------- bookings
        now = timezone.now()
        # Pending request from customer1 for m1.
        create_booking(
            m1.pk, customer1.customer_profile, Booking.RentalType.DAILY,
            now + timedelta(days=3), now + timedelta(days=5),
            note="SAMPLE booking request (fictional).",
        )
        # Confirmed weekly booking from customer2 for m3.
        confirmed = create_booking(
            m3.pk, customer2.customer_profile, Booking.RentalType.WEEKLY,
            now + timedelta(days=7), now + timedelta(days=12),
            note="SAMPLE weekly booking (fictional).",
        )
        accept_booking(confirmed, owner2)

        # ---------- maintenance
        # m4: reported and under repair.
        rec4 = report_maintenance(m4, owner2, "SAMPLE Hydraulic leak (fictional)",
                                  "Sample problem description for development.")
        update_maintenance_status(rec4, "under_repair", "Sample workshop visit planned.")
        # m5: reported, repaired and resolved (machine returns to service).
        rec5 = report_maintenance(m5, owner3, "SAMPLE Belt replacement (fictional)",
                                  "Sample problem description for development.")
        update_maintenance_status(rec5, "under_repair", "Sample belt ordered.")
        update_maintenance_status(rec5, "resolved", "Sample belt replaced; machine tested.")

        self.stdout.write(self.style.SUCCESS(
            "\nSample data created. ALL records are fictional and marked SAMPLE.\n"
            f"Password for every sample account: {SAMPLE_PASSWORD}\n"
            "  Owners:    sample_owner1, sample_owner2, sample_owner3\n"
            "  Customers: sample_customer1, sample_customer2\n"
            "Create a RAB administrator with: python manage.py create_rab_admin --username rabadmin --email rab@example.org\n"
        ))
