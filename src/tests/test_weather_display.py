from datetime import date

import pytest
from django.urls import reverse

from weather.models import RemsWeather, Weather


@pytest.mark.django_db
def test_weather_pages_separate_inta_and_rems_data(client):
    Weather.objects.create(
        terrestrial_date=date(2023, 11, 4),
        sol=3997,
        ls=100,
        season="Month 3",
        min_temp=-76,
        max_temp=-10,
        min_gts_temp=-83,
        max_gts_temp=2,
        pressure=693,
        pressure_string="Higher",
        sunrise="05:38",
        sunset="17:50",
        local_uv_irradiance_index="Moderate",
    )
    RemsWeather.objects.create(
        terrestrial_date=date(2023, 11, 4),
        sol=3997,
        min_temp=-76,
        max_temp=-10,
        mean_temp=-49.04,
        min_gts_temp=-83,
        mean_gts_temp=-44.07,
        raw_min_gts_temp=-116.11,
        max_gts_temp=2,
        pressure=693,
        min_pressure=655.95,
        max_pressure=725.46,
        sunrise="05:38",
        sunset="17:50",
        uv_abc_daylight_mean=5.0834,
        uv_abc_daylight_peak=10.7,
        rems_quality_summary={
            "confidence_policy": "All non-missing values are included.",
            "products": {"rmd_samples": 10, "adr_samples": 10},
            "metrics": {
                "air_temperature": {
                    "valid_samples": 10,
                    "total_samples": 10,
                    "confidence_flag_counts": {"111": 10},
                },
                "ground_temperature": {
                    "valid_samples": 9,
                    "total_samples": 10,
                    "burst_count": 2,
                    "coldest_burst_valid_samples": 3,
                    "coldest_burst_mean_celsius": -83.3,
                    "confidence_flag_counts": {"0111": 9, "XXXX": 1},
                },
                "pressure": {
                    "valid_samples": 10,
                    "total_samples": 10,
                    "confidence_flag_counts": {"11": 10},
                },
                "uv_abc_daylight": {
                    "valid_samples": 5,
                    "total_samples": 10,
                    "daylight_samples": 6,
                    "confidence_flag_counts": {"01110": 5},
                },
            },
            "product_staging": {
                "RMD": {"routed_in_rows": 2, "duplicate_rows_removed": 0},
                "ADR": {"routed_in_rows": 2, "duplicate_rows_removed": 0},
            },
        },
    )

    list_response = client.get(reverse("weather:weather_list"))
    detail_response = client.get(reverse("weather:weather_detail", args=(3997,)))
    index_response = client.get(reverse("core:index"))
    assert index_response.context["recent_sol_source"] == "INTA"

    for response in (list_response, index_response):
        assert response.status_code == 200
        content = response.content.decode()
        assert "-83 °C" in content
        assert "-49.04 °C" not in content
        assert "-44.07 °C" not in content
        assert "-116.11 °C" not in content
        assert "5.0834 W/m²" not in content
        assert "Solar longitude" not in content
        assert "Pressure category" not in content
        assert "UV irradiance index" not in content

    assert detail_response.status_code == 200
    detail_content = detail_response.content.decode()
    assert "INTA weather measurements" in detail_content
    assert "REMS measurements" in detail_content
    assert "-83 °C" in detail_content
    assert "-49.04 °C" in detail_content
    assert "-44.07 °C" in detail_content
    assert "-116.11 °C" in detail_content
    assert "5.0834 W/m²" in detail_content
    assert "REMS processing and quality summary" in detail_content
    assert "9 / 10 valid samples" in detail_content
    assert "0111: 9" in detail_content
    assert "2 acquisition bursts" in detail_content
    assert "RMD rows routed in: 2" in detail_content


@pytest.mark.django_db
def test_rems_only_sols_are_not_in_inta_pages_but_show_as_most_recent(client):
    Weather.objects.create(
        terrestrial_date=date(2023, 11, 4),
        sol=10,
        min_temp=-80,
        max_temp=-20,
        min_gts_temp=-110,
        max_gts_temp=5,
        pressure=800,
        sunrise="05:30",
        sunset="17:30",
    )
    RemsWeather.objects.create(
        terrestrial_date=date(2023, 11, 5),
        sol=3998,
        min_temp=-75,
        max_temp=-9,
        mean_temp=-48.0,
        sunrise="05:39",
        sunset="17:49",
    )
    Weather.objects.create(
        terrestrial_date=date(2023, 11, 5),
        sol=3998,
        min_temp=-75,
        max_temp=-9,
        pressure=700,
        sunrise="05:39",
        sunset="17:49",
        source="NASA PDS REMS RDR",
    )

    list_response = client.get(reverse("weather:weather_list"))
    index_response = client.get(reverse("core:index"))
    detail_response = client.get(reverse("weather:weather_detail", args=(3998,)))
    plot_response = client.get(reverse("weather:generate_weather_plot"))

    assert list_response.status_code == 200
    assert b"Sol 3998" not in list_response.content
    assert index_response.status_code == 200
    assert b"Sol 3998" in index_response.content
    assert b"Source: REMS" in index_response.content
    assert detail_response.status_code == 200
    assert b"No INTA weather record is available for this sol." in detail_response.content
    assert b"REMS measurements" in detail_response.content
    assert plot_response.status_code == 200
    assert b"Whole available period" in plot_response.content
    assert b"Select database" in plot_response.content
