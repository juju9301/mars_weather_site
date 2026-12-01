import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from django.core.management import call_command
from django.test import TestCase

from weather.rems_parser import discover_sols, fixture_json, parse_weather_record


SOL = 4843
RMD_COLUMNS = [
    "TIMESTAMP",
    "LMST",
    "LTST",
    "BRIGHTNESS_TEMP",
    "GTS_CONFIDENCE_LEVEL",
    "AMBIENT_TEMP",
    "AMBIENT_TEMP_CONFIDENCE_LEVEL",
    "UV_ABC",
    "UVS_CONFIDENCE_LEVEL",
    "PRESSURE",
    "PS_CONFIDENCE_LEVEL",
]
ADR_COLUMNS = [
    "TIMESTAMP",
    "LMST",
    "LTST",
    "SOLAR_LONGITUDE_ANGLE",
    "SOLAR_ZENITHAL_ANGLE",
]


def _write_product(
    directory: Path, product: str, columns: list[str], rows, sol: int = SOL
):
    stem = f"RME_TEST{product}{sol}"
    xml_fields = "".join(
        f"<Field_Character><name>{name}</name></Field_Character>"
        for name in columns
    )
    (directory / f"{stem}.xml").write_text(
        "<Product_Observational><File_Area_Observational>"
        f"<Table_Character><records>{len(rows)}</records>{xml_fields}"
        "</Table_Character></File_Area_Observational></Product_Observational>",
        encoding="utf-8",
    )
    with (directory / f"{stem}.TAB").open("w", encoding="ascii", newline="") as out:
        csv.writer(out).writerows(rows)


class RemsParserTests(TestCase):
    def setUp(self):
        temporary_directory = TemporaryDirectory()
        self.addCleanup(temporary_directory.cleanup)
        self.data_root = Path(temporary_directory.name)
        self.directory = self.data_root / str(SOL)
        self.directory.mkdir()
        (self.directory / f"RME_TESTRMD{SOL}.LBL").write_text(
            "PLANET_DAY_NUMBER = 4843\n"
            "STOP_TIME = 2026-03-22T12:03:18.021\n",
            encoding="utf-8",
        )

    def _write_sample_tables(self, rmd_rows):
        _write_product(self.directory, "RMD", RMD_COLUMNS, rmd_rows)
        _write_product(
            self.directory,
            "ADR",
            ADR_COLUMNS,
            [
                ["1", "04843M05:00:00", "04843 05:00:00", "247", "100"],
                ["2", "04843M06:00:00", "04843 06:00:00", "247", "80"],
                ["3", "04843M17:00:00", "04843 17:00:00", "247", "80"],
                ["4", "04843M18:00:00", "04843 18:00:00", "247", "100"],
            ],
        )

    def test_builds_fixture_values_from_labeled_tables(self):
        self._write_sample_tables(
            [
                [
                    "1", "04843M05:00:00", "04843 05:00:00",
                    "180", "0111", "200", "111111111", "-999", "11001",
                    "800", "11",
                ],
                [
                    "2", "04843M05:00:30", "04843 05:00:30",
                    "182", "0111", "202", "111111111", "-999", "11001",
                    "810", "11",
                ],
                [
                    "2", "04843M12:00:00", "04843 12:00:00",
                    "200", "0111", "220", "111111111", "1.2", "11001",
                    "1000", "11",
                ],
                [
                    "3", "04843M13:00:00", "04843 13:00:00",
                    "-999", "XXXX", "-999", "XXXXXXXXX", "-999", "XXXXX",
                    "-999", "XX",
                ],
            ],
        )

        record = parse_weather_record(self.data_root, SOL)
        fields = record["fields"]
        self.assertEqual(record["model"], "weather.RemsWeather")
        self.assertEqual(fields["terrestrial_date"], "2026-03-22")
        self.assertEqual((fields["min_temp"], fields["max_temp"]), (-73, -53))
        self.assertAlmostEqual(fields["mean_temp"], -65.82)
        self.assertEqual(fields["pressure"], 870)
        self.assertEqual((fields["min_pressure"], fields["max_pressure"]), (800, 1000))
        self.assertEqual((fields["sunrise"], fields["sunset"]), ("05:30", "17:30"))
        self.assertEqual((fields["min_gts_temp"], fields["max_gts_temp"]), (-92, -73))
        self.assertAlmostEqual(fields["mean_gts_temp"], -85.82)
        self.assertEqual(fields["raw_min_gts_temp"], -93.15)
        self.assertEqual(fields["uv_abc_daylight_mean"], 1.2)
        self.assertEqual(fields["uv_abc_daylight_peak"], 1.2)
        quality = fields["rems_quality_summary"]
        self.assertEqual(
            quality["metrics"]["ground_temperature"]["valid_samples"], 3
        )
        self.assertEqual(
            quality["metrics"]["ground_temperature"]["confidence_flag_counts"],
            {"0111": 3, "XXXX": 1},
        )
        self.assertEqual(
            quality["metrics"]["ground_temperature"]["burst_count"], 2
        )
        self.assertEqual(
            quality["metrics"]["ground_temperature"]["coldest_burst_valid_samples"],
            2,
        )
        self.assertEqual(
            quality["metrics"]["ground_temperature"]["coldest_burst_mean_celsius"],
            -92.15,
        )
        self.assertEqual(
            quality["metrics"]["uv_abc_daylight"]["daylight_samples"], 2
        )
        self.assertIn("not used to filter", quality["confidence_policy"])
        self.assertNotIn("abs_humidity", fields)
        self.assertNotIn("wind_speed", fields)
        self.assertNotIn("wind_direction", fields)
        self.assertNotIn("atmo_opacity", fields)
        self.assertNotIn("ls", fields)
        self.assertNotIn("season", fields)
        self.assertNotIn("pressure_string", fields)
        self.assertNotIn("local_uv_irradiance_index", fields)

    def test_missing_solar_crossings_leave_sunrise_and_uv_unavailable(self):
        self._write_sample_tables(
            [[
                "1", "04843M05:00:00", "04843 05:00:00",
                "180", "0111", "200", "111111111", "1.2", "11001",
                "800", "11",
            ]],
        )
        _write_product(
            self.directory,
            "ADR",
            ADR_COLUMNS,
            [
                ["1", "04843M05:00:00", "04843 05:00:00", "247", "40"],
                ["2", "04843M06:00:00", "04843 06:00:00", "247", "50"],
            ],
        )

        fields = parse_weather_record(self.data_root, SOL)["fields"]

        self.assertIsNone(fields["sunrise"])
        self.assertIsNone(fields["sunset"])
        self.assertIsNone(fields["uv_abc_daylight_mean"])
        self.assertIsNone(fields["uv_abc_daylight_peak"])

    def test_generated_fixture_loads_without_a_source_primary_key(self):
        self._write_sample_tables(
            [[
                "1", "04843M05:00:00", "04843 05:00:00",
                "180", "0111", "200", "111111111", "-999", "11001",
                "800", "11",
            ]],
        )
        record = parse_weather_record(self.data_root, SOL)
        fixture_path = self.directory / "weather_sol_4843.json"
        fixture_path.write_text(fixture_json(record), encoding="utf-8")

        call_command("loaddata", str(fixture_path), verbosity=0)

        from weather.models import RemsWeather

        weather = RemsWeather.objects.get(sol=SOL)
        self.assertEqual(weather.source, "NASA PDS REMS RDR")
        self.assertEqual(weather.raw_min_gts_temp, -93.15)

    def test_reads_padded_sol_directory_names(self):
        self._write_sample_tables(
            [[
                "1", "04843M05:00:00", "04843 05:00:00",
                "180", "0111", "200", "111111111", "-999", "11001",
                "800", "11",
            ]],
        )
        self.directory.rename(self.data_root / "SOL04843")

        record = parse_weather_record(self.data_root, SOL)

        self.assertEqual(record["fields"]["sol"], SOL)

    def test_discovers_numeric_and_pds_style_sol_directories(self):
        (self.data_root / "SOL04842").mkdir()
        (self.data_root / "4841").mkdir()
        (self.data_root / "SOL_00001_00089").mkdir()

        self.assertEqual(discover_sols(self.data_root), [4841, 4842, 4843])

    def test_reads_text_label_fallback_when_no_label_is_present(self):
        self._write_sample_tables(
            [[
                "1", "04843M05:00:00", "04843 05:00:00",
                "180", "0111", "200", "111111111", "-999", "11001",
                "800", "11",
            ]],
        )
        label_path = self.directory / f"RME_TESTRMD{SOL}.LBL"
        label_path.rename(label_path.with_suffix(".LBL.txt"))

        record = parse_weather_record(self.data_root, SOL)

        self.assertEqual(record["fields"]["sol"], SOL)

    def test_excludes_rows_from_adjacent_sols(self):
        self._write_sample_tables(
            [
                [
                    "1", "04843M05:00:00", "04843 05:00:00",
                    "180", "0111", "200", "111111111", "-999", "11001",
                    "800", "11",
                ],
                [
                    "2", "04843M05:00:01", "04844 00:00:00",
                    "-999", "XXXX", "999", "XXXXXXXXX", "999", "XXXXX",
                    "9999", "XX",
                ],
            ],
        )

        record = parse_weather_record(self.data_root, SOL)
        fields = record["fields"]
        products = fields["rems_quality_summary"]["products"]

        self.assertEqual((fields["min_temp"], fields["max_temp"]), (-73, -73))
        self.assertEqual(fields["pressure"], 800)
        self.assertEqual(fields["uv_abc_daylight_peak"], None)
        self.assertEqual(products["rmd_samples"], 1)
        self.assertEqual(
            fields["rems_quality_summary"]["excluded_other_sol_rows"]["rmd"],
            {"04844": 1},
        )
        self.assertEqual(
            fields["rems_quality_summary"]["excluded_other_sol_rows"]["adr"], {}
        )

    def test_merges_rows_from_previous_sol_product(self):
        self._write_sample_tables(
            [[
                "2", "04843M05:00:30", "04843 05:00:30",
                "182", "0111", "202", "111111111", "-999", "11001",
                "810", "11",
            ]],
        )
        previous_directory = self.data_root / str(SOL - 1)
        previous_directory.mkdir()
        _write_product(
            previous_directory,
            "RMD",
            RMD_COLUMNS,
            [
                [
                    "1", "04843M05:00:00", "04843 05:00:00",
                    "180", "0111", "200", "111111111", "-999", "11001",
                    "800", "11",
                ],
                [
                    "2", "04843M05:00:29", "04843 05:00:29",
                    "181", "0111", "201", "111111111", "-999", "11001",
                    "805", "11",
                ],
            ],
            sol=SOL - 1,
        )
        _write_product(
            previous_directory,
            "ADR",
            ADR_COLUMNS,
            [
                ["1", "04842M05:00:00", "04842 05:00:00", "247", "100"],
                ["2", "04842M06:00:00", "04842 06:00:00", "247", "80"],
                ["3", "04842M17:00:00", "04842 17:00:00", "247", "80"],
                ["4", "04842M18:00:00", "04842 18:00:00", "247", "100"],
            ],
            sol=SOL - 1,
        )

        record = parse_weather_record(self.data_root, SOL)
        fields = record["fields"]
        staging = fields["rems_quality_summary"]["product_staging"]["RMD"]

        self.assertEqual(fields["min_temp"], -73)
        self.assertEqual(fields["max_temp"], -71)
        self.assertEqual(fields["pressure"], 805)
        self.assertEqual(
            fields["rems_quality_summary"]["metrics"]["air_temperature"][
                "valid_samples"
            ],
            2,
        )
        self.assertEqual(staging["routed_in_rows"], 2)
        self.assertEqual(
            staging["rows_by_source_sol"], {"04842": 2, "04843": 1}
        )
        self.assertEqual(staging["duplicate_rows_removed"], 1)
        self.assertEqual(
            fields["rems_quality_summary"]["products"]["rmd_samples"], 2
        )

    def test_all_ci_weather_fixtures_load_together(self):
        fixture_dir = Path(__file__).resolve().parents[1] / "weather" / "fixtures"
        fixture_paths = [
            fixture_dir / "weather_fixture.json",
            *sorted(fixture_dir.glob("weather_sol_*.json")),
        ]
        call_command("loaddata", *(str(path) for path in fixture_paths), verbosity=0)

        from weather.models import RemsWeather, Weather

        expected_count = sum(
            len(json.loads(path.read_text(encoding="utf-8")))
            for path in fixture_paths
        )
        self.assertEqual(
            Weather.objects.count(),
            len(json.loads(fixture_paths[0].read_text(encoding="utf-8"))),
        )
        self.assertEqual(
            RemsWeather.objects.count(),
            expected_count - Weather.objects.count(),
        )
        self.assertTrue(RemsWeather.objects.filter(sol=3995).exists())
