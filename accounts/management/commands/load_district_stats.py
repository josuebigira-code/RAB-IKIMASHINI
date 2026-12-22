from django.core.management.base import BaseCommand
from accounts.models import DistrictStat

DATA = [
 ("Kigali City", "Nyarugenge", 374319, 315899, 58420),
 ("Kigali City", "Gasabo", 879505, 714069, 165436),
 ("Kigali City", "Kicukiro", 491731, 487200, 4531),
 ("Southern", "Nyanza", 365718, 33765, 331953),
 ("Southern", "Gisagara", 397051, 13513, 383538),
 ("Southern", "Nyaruguru", 318126, 7641, 310485),
 ("Southern", "Huye", 381900, 79744, 302156),
 ("Southern", "Nyamagabe", 371501, 40592, 330909),
 ("Southern", "Ruhango", 359121, 39079, 320042),
 ("Southern", "Muhanga", 358433, 87252, 271181),
 ("Southern", "Kamonyi", 450849, 142520, 308329),
 ("Western", "Karongi", 373869, 33542, 340327),
 ("Western", "Rutsiro", 369180, 20606, 348574),
 ("Western", "Rubavu", 546683, 294448, 252235),
 ("Western", "Nyabihu", 319047, 78027, 241020),
 ("Western", "Ngororero", 367955, 18142, 349813),
 ("Western", "Rusizi", 485529, 162165, 323364),
 ("Western", "Nyamasheke", 434221, 33377, 400844),
 ("Northern", "Rulindo", 360144, 38110, 322034),
 ("Northern", "Gakenke", 365292, 14788, 350504),
 ("Northern", "Musanze", 476522, 234258, 242264),
 ("Northern", "Burera", 387729, 38442, 349287),
 ("Northern", "Gicumbi", 448824, 28131, 420693),
 ("Eastern", "Rwamagana", 484953, 180056, 304897),
 ("Eastern", "Nyagatare", 653861, 157894, 495967),
 ("Eastern", "Gatsibo", 551164, 55351, 495813),
 ("Eastern", "Kayonza", 457156, 65071, 392085),
 ("Eastern", "Kirehe", 460860, 29039, 431821),
 ("Eastern", "Ngoma", 404048, 37297, 366751),
 ("Eastern", "Bugesera", 551103, 221227, 329876),
]

class Command(BaseCommand):
    help = "Load district population stats (RPHC 2022)."

    def handle(self, *args, **options):
        created = 0
        for province, district, total, urban, rural in DATA:
            _, was_created = DistrictStat.objects.update_or_create(
                district=district,
                defaults={"province": province, "total_population": total, "urban_population": urban, "rural_population": rural},
            )
            if was_created:
                created += 1
        self.stdout.write(self.style.SUCCESS(f"Loaded district stats. New: {created}"))


