import json
from django.core.management.base import BaseCommand
from accounts.models import RwandaLocation


class Command(BaseCommand):
    help = "Load Rwanda administrative locations from a JSON file."

    def add_arguments(self, parser):
        parser.add_argument("json_path", help="Path to locations JSON file")

    def handle(self, *args, **options):
        with open(options["json_path"], encoding="utf-8") as f:
            data = json.load(f)
        created = 0
        cache = {}

        def get_node(level, code, name, parent):
            nonlocal created
            key = (level, code)
            if key in cache:
                return cache[key]
            node, was_created = RwandaLocation.objects.get_or_create(
                code=str(code), defaults={"level": level, "name": name, "parent": parent}
            )
            if was_created:
                created += 1
            cache[key] = node
            return node

        for row in data:
            prov = get_node("province", row["province_code"], row["province_name"].title(), None)
            dist = get_node("district", row["district_code"], row["district_name"].title(), prov)
            sect = get_node("sector", row["sector_code"], row["sector_name"].title(), dist)
            cell = get_node("cell", row["cell_code"], row["cell_name"].title(), sect)
            get_node("village", row["village_code"], row["village_name"].title(), cell)

        self.stdout.write(self.style.SUCCESS(f"Loaded Rwanda locations. New nodes: {created}"))
