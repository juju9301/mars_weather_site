import json
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from weather.models import RemsWeather


FIXTURES_DIR = Path(__file__).resolve().parents[2] / "fixtures"


class Command(BaseCommand):
    help = "Insert or explicitly update REMS rows from generated fixtures."

    def add_arguments(self, parser):
        parser.add_argument("--sol", type=int, nargs="+", required=True)
        parser.add_argument(
            "--fixture-dir",
            type=Path,
            default=FIXTURES_DIR,
            help="Directory containing weather_sol_<sol>.json files.",
        )
        parser.add_argument(
            "--update-existing",
            action="store_true",
            help="Replace fields on existing REMS sols.",
        )

    def handle(self, *args, **options):
        sols = options["sol"]
        if any(sol < 0 for sol in sols):
            raise CommandError("Sol numbers must be non-negative.")
        if len(set(sols)) != len(sols):
            raise CommandError("Sol numbers must be unique.")

        fixtures = self._read_fixtures(options["fixture_dir"], sols)
        existing_sols = set(
            RemsWeather.objects.filter(sol__in=sols).values_list("sol", flat=True)
        )
        conflicts = sorted(existing_sols)
        if conflicts and not options["update_existing"]:
            formatted = ", ".join(str(sol) for sol in conflicts)
            raise CommandError(
                f"Sol(s) {formatted} already exist. Re-run with "
                "--update-existing to replace their REMS records."
            )

        with transaction.atomic():
            for sol in sols:
                fields = fixtures[sol]
                defaults = {
                    key: value for key, value in fields.items() if key != "sol"
                }
                weather, created = RemsWeather.objects.update_or_create(
                    sol=sol,
                    defaults=defaults,
                )
                action = "Created" if created else "Updated"
                self.stdout.write(
                    self.style.SUCCESS(
                        f"{action} REMS Sol {sol} (database id {weather.pk})."
                    )
                )

    @staticmethod
    def _read_fixtures(fixture_dir: Path, sols: list[int]) -> dict[int, dict[str, Any]]:
        requested_sols = set(sols)
        fixtures = {}
        fixture_paths = sorted(fixture_dir.glob("weather_sol_*.json"))
        for fixture_path in fixture_paths:
            try:
                records = json.loads(fixture_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise CommandError(
                    f"Could not read fixture {fixture_path}: {exc}"
                ) from exc
            if not isinstance(records, list):
                raise CommandError(
                    f"Expected a list of fixture records in {fixture_path}."
                )
            for record in records:
                if not isinstance(record, dict):
                    raise CommandError(
                        f"Expected fixture records to be objects in {fixture_path}."
                    )
                fields = record.get("fields")
                if not isinstance(fields, dict):
                    raise CommandError(
                        f"Fixture record in {fixture_path} has no fields object."
                    )
                try:
                    sol = int(fields["sol"])
                except (KeyError, TypeError, ValueError) as exc:
                    raise CommandError(
                        f"Fixture record in {fixture_path} has an invalid sol."
                    ) from exc
                if sol not in requested_sols:
                    continue
                if record.get("model") != "weather.RemsWeather":
                    raise CommandError(
                        f"Fixture {fixture_path} must contain "
                        "weather.RemsWeather records."
                    )
                if sol in fixtures:
                    raise CommandError(
                        f"Sol {sol} appears in more than one REMS fixture."
                    )
                fixtures[sol] = fields

        missing_sols = sorted(requested_sols - fixtures.keys())
        if missing_sols:
            formatted = ", ".join(str(sol) for sol in missing_sols)
            raise CommandError(
                f"No REMS fixture records found for sol(s): {formatted} "
                f"in {fixture_dir}."
            )
        model_fields = {
            field.name
            for field in RemsWeather._meta.concrete_fields
            if not field.primary_key
        }
        for sol, fields in fixtures.items():
            unknown_fields = set(fields) - model_fields
            if unknown_fields:
                raise CommandError(
                    f"Fixture record for sol {sol} contains unknown REMS fields: "
                    f"{', '.join(sorted(unknown_fields))}."
                )
        return fixtures
