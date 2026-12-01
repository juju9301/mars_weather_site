import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch


SCRIPT_PATH = Path(__file__).resolve().parents[2] / "scripts" / "parse_rems.py"
SPEC = importlib.util.spec_from_file_location("parse_rems_cli", SCRIPT_PATH)
parse_rems_cli = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(parse_rems_cli)


def test_discovers_sols_and_writes_fixture_batches_of_at_most_100():
    with TemporaryDirectory() as temporary_directory:
        root = Path(temporary_directory)
        data_root = root / "data"
        data_root.mkdir()
        output_dir = root / "fixtures"
        for sol in range(1, 102):
            (data_root / f"SOL{sol:05d}").mkdir()

        def fake_parse_weather_records(_data_root, sols, *, logger):
            return [
                {
                    "model": "weather.RemsWeather",
                    "fields": {"sol": sol},
                }
                for sol in sols
            ]

        with patch.object(
            parse_rems_cli,
            "parse_weather_records",
            side_effect=fake_parse_weather_records,
        ):
            result = parse_rems_cli.main([
                "--data-root",
                str(data_root),
                "--output-dir",
                str(output_dir),
            ])

        assert result == 0
        first_fixture = output_dir / "weather_sol_00001_00100.json"
        second_fixture = output_dir / "weather_sol_00101_00101.json"
        assert first_fixture.exists()
        assert second_fixture.exists()
        assert len(json.loads(first_fixture.read_text(encoding="utf-8"))) == 100
        assert json.loads(second_fixture.read_text(encoding="utf-8"))[0]["fields"] == {
            "sol": 101
        }
