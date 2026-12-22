from django.core.management.base import BaseCommand
from accounts.models import RABStation

STATIONS = [
    {"name": "Rubirizi Station", "province": "Kigali City", "district": "Kicukiro", "sector": "Kanombe", "cell": "Rubilizi", "manager_name": "AYINKAMIYE Agnes", "coverage_districts": "Kicukiro, Nyarugenge, Gasabo, Rwamagana, Bugesera", "latitude": -1.9706, "longitude": 30.1044},
    {"name": "Nyagatare Station", "province": "Eastern", "district": "Nyagatare", "sector": "Nyagatare", "cell": "Nyagatare", "manager_name": "KAYUMBA B. John", "coverage_districts": "Nyagatare, Gatsibo", "latitude": -1.3000, "longitude": 30.3250},
    {"name": "Ngoma Station", "province": "Eastern", "district": "Ngoma", "sector": "Kibungo", "cell": "", "manager_name": "", "coverage_districts": "Ngoma, Kirehe, Kayonza, Rwamagana", "latitude": -2.1833, "longitude": 30.5000},
    {"name": "Musanze Station", "province": "Northern", "district": "Musanze", "sector": "", "cell": "", "manager_name": "", "coverage_districts": "Musanze, Burera, Gicumbi, Gakenke, Rulindo", "latitude": -1.4998, "longitude": 29.6349},
    {"name": "Rwerere Station", "province": "Northern", "district": "Burera", "sector": "Rwerere", "cell": "Gashoro", "manager_name": "MUGIRANEZA Dieudonne", "coverage_districts": "Burera, Gicumbi", "latitude": -1.4667, "longitude": 29.8833},
    {"name": "Rubona Station (HQ)", "province": "Southern", "district": "Huye", "sector": "Rusatira", "cell": "Kiruhura", "village": "Rubona", "manager_name": "KAGWA Evalde", "coverage_districts": "Huye, Gisagara, Nyanza", "latitude": -2.5967, "longitude": 29.7394},
    {"name": "Muhanga Station", "province": "Southern", "district": "Muhanga", "sector": "Muhanga", "cell": "", "manager_name": "GASANA A. Parfait", "coverage_districts": "Muhanga, Kamonyi, Ruhango", "latitude": -2.0667, "longitude": 29.7500},
    {"name": "Nyamagabe Station", "province": "Southern", "district": "Nyamagabe", "sector": "Gasaka", "cell": "Ngiryi", "village": "Munyege", "manager_name": "", "coverage_districts": "Nyamagabe, Nyaruguru", "latitude": -2.4667, "longitude": 29.4667},
    {"name": "Songa Station", "province": "Southern", "district": "Huye", "sector": "", "cell": "", "manager_name": "", "coverage_districts": "Southern Province (Songa area)", "latitude": -2.5500, "longitude": 29.8333},
    {"name": "Gakuta Station", "province": "Western", "district": "Karongi", "sector": "Twumba", "cell": "Gakuta", "manager_name": "KIMENYI Martin", "coverage_districts": "Karongi, Rutsiro", "latitude": -2.0000, "longitude": 29.3500},
    {"name": "Gishwati Station", "province": "Western", "district": "Nyabihu", "sector": "Mulinga", "cell": "Gakamba", "manager_name": "", "coverage_districts": "Nyabihu, Ngororero", "latitude": -1.6500, "longitude": 29.5000},
    {"name": "Tamira Station", "province": "Western", "district": "Rusizi", "sector": "", "cell": "", "manager_name": "", "coverage_districts": "Rusizi, Nyamasheke", "latitude": -2.4833, "longitude": 29.0000},
    {"name": "Ntendezi Station", "province": "Western", "district": "Nyamasheke", "sector": "", "cell": "", "manager_name": "", "coverage_districts": "Nyamasheke, Karongi, Rutsiro", "latitude": -2.3500, "longitude": 29.1500},
]


class Command(BaseCommand):
    help = "Load RAB station reference data."

    def handle(self, *args, **options):
        created = 0
        for s in STATIONS:
            _, was_created = RABStation.objects.get_or_create(name=s["name"], defaults=s)
            if was_created:
                created += 1
        self.stdout.write(self.style.SUCCESS(f"Loaded RAB stations. New: {created}"))


