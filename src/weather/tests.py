from django.test import TestCase
from django.urls import reverse

from .models import RemsWeather, Weather


class WeatherPlotViewTests(TestCase):
    def setUp(self):
        for sol, offset in ((10, 0), (12, 2), (15, 5)):
            Weather.objects.create(
                terrestrial_date=f"2020-01-{offset + 1:02d}",
                sol=sol,
                ls=100 + offset,
                min_temp=-70 + offset,
                max_temp=-20 + offset,
                min_gts_temp=-110 + offset,
                max_gts_temp=5 + offset,
                pressure=800 + offset,
                sunrise=f"05:{30 + offset:02d}",
                sunset=f"17:{20 + offset:02d}",
            )
            RemsWeather.objects.create(
                terrestrial_date=f"2020-01-{offset + 1:02d}",
                sol=sol,
                min_temp=-80 + offset,
                max_temp=-15 + offset,
                mean_temp=-45 + offset,
                min_gts_temp=-115 + offset,
                max_gts_temp=8 + offset,
                mean_gts_temp=-45 + offset,
                raw_min_gts_temp=-130 + offset,
                pressure=810 + offset,
                min_pressure=790 + offset,
                max_pressure=830 + offset,
                sunrise=f"05:{30 + offset:02d}",
                sunset=f"17:{20 + offset:02d}",
                uv_abc_daylight_mean=5.1 + offset,
                uv_abc_daylight_peak=10.2 + offset,
            )

    def test_plot_form_shows_period_and_database_specific_parameters(self):
        response = self.client.get(reverse("weather:generate_weather_plot"))

        self.assertContains(response, "Whole available period")
        self.assertContains(response, 'name="database_1"')
        self.assertContains(response, "Select database")
        self.assertContains(response, "Select parameter")
        self.assertContains(response, "Add another parameter option")
        self.assertContains(response, "Coldest burst mean")
        self.assertNotContains(response, 'name="sol_from"')
        self.assertContains(
            response,
            '<a class="block py-2 md:py-0 text-gray-700 hover:text-orange-600" href="/plot">Plot</a>',
        )

    def test_generates_whole_period_plots_and_groups_matching_units(self):
        url = reverse("weather:generate_weather_plot")
        cases = (
            (
                {
                    "period": "whole",
                    "database_1": "inta",
                    "parameter_1": "min_temp",
                    "database_2": "inta",
                    "parameter_2": "max_temp",
                },
                1,
                2,
            ),
            (
                {
                    "period": "whole",
                    "database_1": "inta",
                    "parameter_1": "min_temp",
                    "database_2": "rems",
                    "parameter_2": "mean_temp",
                },
                1,
                2,
            ),
            (
                {
                    "period": "whole",
                    "database_1": "inta",
                    "parameter_1": "min_temp",
                    "database_2": "rems",
                    "parameter_2": "pressure",
                    "database_3": "rems",
                    "parameter_3": "uv_abc_daylight_mean",
                },
                3,
                3,
            ),
            (
                {
                    "period": "whole",
                    "database_1": "inta",
                    "parameter_1": "sunrise",
                    "database_2": "rems",
                    "parameter_2": "sunset",
                },
                1,
                2,
            ),
        )

        for query, panel_count, series_count in cases:
            with self.subTest(query=query):
                response = self.client.get(url, query)
                self.assertEqual(response.status_code, 200)
                self.assertTrue(
                    response.context["plot_image"].startswith(
                        "data:image/png;base64,"
                    )
                )
                self.assertEqual(response.context["plot_panel_count"], panel_count)
                self.assertEqual(response.context["plot_series_count"], series_count)
                self.assertEqual(response.context["plot_sol_from"], 10)
                self.assertEqual(response.context["plot_sol_to"], 15)

    def test_rems_parameter_options_include_available_numeric_measurements(self):
        url = reverse("weather:generate_weather_plot")
        response = self.client.get(url, {"database_1": "rems"})
        self.assertContains(response, "Mean air temperature")
        self.assertContains(response, "Minimum pressure")
        self.assertContains(response, "Daylight peak UV_ABC irradiance")

    def test_reports_when_selected_parameter_has_no_data(self):
        Weather.objects.all().update(ls=None)

        response = self.client.get(
            reverse("weather:generate_weather_plot"),
            {
                "period": "whole",
                "database_1": "inta",
                "parameter_1": "ls",
            },
        )

        self.assertContains(response, "No data is available for the selected parameters.")
        self.assertIsNone(response.context.get("plot_image"))

    def test_requires_at_least_one_parameter_and_rejects_duplicate_selection(self):
        url = reverse("weather:generate_weather_plot")
        empty_response = self.client.get(url, {"period": "whole"})
        self.assertContains(empty_response, "Select at least one parameter to plot.")

        duplicate_response = self.client.get(
            url,
            {
                "period": "whole",
                "database_1": "inta",
                "parameter_1": "min_temp",
                "database_2": "inta",
                "parameter_2": "min_temp",
            },
        )
        self.assertContains(
            duplicate_response,
            "This parameter is already selected.",
        )

    def test_handles_an_empty_database(self):
        Weather.objects.all().delete()
        RemsWeather.objects.all().delete()

        response = self.client.get(reverse("weather:generate_weather_plot"))

        self.assertContains(response, "Select database")
