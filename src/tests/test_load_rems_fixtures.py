import json
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from weather.models import RemsWeather, Weather


def _write_fixture(directory: Path, sol: int, **overrides):
    fields = {
        "terrestrial_date": "2024-01-01",
        "sol": sol,
        "sunrise": "06:00",
        "sunset": "18:00",
        "source": "NASA PDS REMS RDR",
        "min_gts_temp": -84,
        "raw_min_gts_temp": -139.77,
    }
    fields.update(overrides)
    path = directory / f"weather_sol_{sol:05d}_{sol:05d}.json"
    path.write_text(
        json.dumps([{"model": "weather.RemsWeather", "fields": fields}]),
        encoding="utf-8",
    )
    return path


class LoadRemsFixturesTests(TestCase):
    def setUp(self):
        temporary_directory = TemporaryDirectory()
        self.addCleanup(temporary_directory.cleanup)
        self.fixture_dir = Path(temporary_directory.name)

    def test_updates_existing_sol_when_explicitly_requested(self):
        inta_record = Weather.objects.create(
            terrestrial_date=date(2024, 1, 1),
            sol=3995,
            sunrise="05:00",
            sunset="17:00",
            source="inta-csic",
            min_gts_temp=-78,
        )
        _write_fixture(self.fixture_dir, 3995)

        call_command(
            "load_rems_fixtures",
            sol=[3995],
            fixture_dir=self.fixture_dir,
            update_existing=True,
        )

        rems = RemsWeather.objects.get(sol=3995)
        self.assertEqual(rems.source, "NASA PDS REMS RDR")
        self.assertEqual(rems.min_gts_temp, -84)
        self.assertEqual(rems.raw_min_gts_temp, -139.77)
        inta_record.refresh_from_db()
        self.assertEqual(inta_record.source, "inta-csic")
        self.assertEqual(inta_record.min_gts_temp, -78)

    def test_refuses_to_replace_existing_sol_without_flag(self):
        Weather.objects.create(
            terrestrial_date=date(2024, 1, 1),
            sol=3995,
            sunrise="05:00",
            sunset="17:00",
            source="inta-csic",
            min_gts_temp=-78,
        )
        existing = RemsWeather.objects.create(
            terrestrial_date=date(2024, 1, 1),
            sol=3995,
            sunrise="06:00",
            sunset="18:00",
            source="NASA PDS REMS RDR",
            min_gts_temp=-81,
        )
        _write_fixture(self.fixture_dir, 3995)

        with self.assertRaisesMessage(CommandError, "--update-existing"):
            call_command(
                "load_rems_fixtures",
                sol=[3995],
                fixture_dir=self.fixture_dir,
            )

        existing.refresh_from_db()
        self.assertEqual(existing.source, "NASA PDS REMS RDR")
        self.assertEqual(existing.min_gts_temp, -81)

    def test_inserts_missing_sol(self):
        _write_fixture(self.fixture_dir, 3996)

        call_command(
            "load_rems_fixtures",
            sol=[3996],
            fixture_dir=self.fixture_dir,
        )

        weather = RemsWeather.objects.get(sol=3996)
        self.assertEqual(weather.source, "NASA PDS REMS RDR")
        self.assertEqual(weather.min_gts_temp, -84)
