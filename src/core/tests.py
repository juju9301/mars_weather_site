from django.test import TestCase
from django.urls import reverse

from weather.models import RemsWeather, Weather


class LandingPageWeatherSummaryTests(TestCase):
    def setUp(self):
        Weather.objects.create(
            terrestrial_date="2020-01-01",
            sol=10,
            min_temp=-80,
            max_temp=-20,
            min_gts_temp=-110,
            max_gts_temp=5,
            pressure=800,
            sunrise="05:30",
            sunset="17:30",
        )
        Weather.objects.create(
            terrestrial_date="2020-01-03",
            sol=12,
            min_temp=-90,
            max_temp=-10,
            min_gts_temp=-120,
            max_gts_temp=10,
            pressure=850,
            sunrise="05:29",
            sunset="17:31",
        )
        Weather.objects.create(
            terrestrial_date="2020-01-05",
            sol=14,
            min_temp=-70,
            max_temp=-30,
            min_gts_temp=-100,
            max_gts_temp=2,
            pressure=780,
            sunrise="05:28",
            sunset="17:32",
        )
        RemsWeather.objects.create(
            terrestrial_date="2020-01-02",
            sol=11,
            min_temp=-85,
            max_temp=-18,
            min_gts_temp=-115,
            max_gts_temp=8,
            pressure=820,
            sunrise="05:30",
            sunset="17:30",
        )
        RemsWeather.objects.create(
            terrestrial_date="2020-01-06",
            sol=15,
            min_temp=-95,
            max_temp=-5,
            min_gts_temp=-125,
            max_gts_temp=15,
            pressure=860,
            sunrise="05:27",
            sunset="17:33",
        )

    def test_shows_coverage_champions_and_latest_source_separately(self):
        response = self.client.get(reverse("core:index"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["coverage"]["INTA"], {
            "record_count": 3,
            "min_sol": 10,
            "max_sol": 14,
            "sol_span": 5,
            "missing_count": 2,
            "percentage": 60.0,
        })
        self.assertEqual(response.context["coverage"]["REMS"], {
            "record_count": 2,
            "min_sol": 11,
            "max_sol": 15,
            "sol_span": 5,
            "missing_count": 3,
            "percentage": 40.0,
        })
        champions = {
            champion["label"]: champion
            for champion in response.context["champions"]
        }
        self.assertEqual(champions["Warmest air"]["sources"]["INTA"]["record"].sol, 12)
        self.assertEqual(champions["Warmest air"]["sources"]["REMS"]["record"].sol, 15)
        self.assertEqual(champions["Coldest air"]["sources"]["INTA"]["record"].sol, 12)
        self.assertEqual(champions["Coldest air"]["sources"]["REMS"]["record"].sol, 15)
        self.assertEqual(champions["Warmest ground"]["sources"]["INTA"]["record"].sol, 12)
        self.assertEqual(champions["Warmest ground"]["sources"]["REMS"]["record"].sol, 15)
        self.assertEqual(champions["Coldest ground"]["sources"]["INTA"]["record"].sol, 12)
        self.assertEqual(champions["Coldest ground"]["sources"]["REMS"]["record"].sol, 15)
        self.assertEqual(champions["Highest pressure"]["sources"]["INTA"]["record"].sol, 12)
        self.assertEqual(champions["Highest pressure"]["sources"]["REMS"]["record"].sol, 15)
        self.assertEqual(champions["Lowest pressure"]["sources"]["INTA"]["record"].sol, 14)
        self.assertEqual(champions["Lowest pressure"]["sources"]["REMS"]["record"].sol, 11)
        self.assertEqual(response.context["recent_sol"].sol, 15)
        self.assertEqual(response.context["recent_sol_source"], "REMS")

        self.assertContains(response, "Current Champions")
        self.assertContains(response, "Data Coverage")
        self.assertContains(response, "Missing sols in range")
        self.assertContains(response, "Source: REMS")
        self.assertContains(response, "INTA")
        self.assertContains(response, "REMS")

    def test_handles_empty_and_null_measurements(self):
        Weather.objects.all().delete()
        RemsWeather.objects.all().delete()
        empty_response = self.client.get(reverse("core:index"))
        self.assertIsNone(empty_response.context["coverage"])
        self.assertContains(empty_response, "No weather observations are currently available.")

        Weather.objects.create(
            terrestrial_date="2020-01-01",
            sol=10,
            min_temp=None,
            max_temp=None,
            min_gts_temp=None,
            max_gts_temp=None,
            pressure=None,
            sunrise="05:30",
            sunset="17:30",
        )
        response = self.client.get(reverse("core:index"))
        self.assertTrue(all(
            source_result["record"] is None
            for champion in response.context["champions"]
            for source_result in champion["sources"].values()
        ))
