from ..pages.weather_plot_page import WeatherPlotPage
from playwright.sync_api import Page, expect
import pytest
# from ..utils.helpers import assert_text_in_image


@pytest.fixture
def setup(page: Page):
    plot_page = WeatherPlotPage(page)
    plot_page.navigate()
    expect(page).to_have_url(plot_page.url)

    yield plot_page


def test_plot_is_generated(page: Page, setup):
    plot_page = setup
    database, parameter = "inta", "min_temp"
    plot_page.fill_plot_and_submit(database, parameter)
    plot_url = plot_page.get_plot_url(database, parameter)
    expect(page).to_have_url(plot_url)
    plot_img = plot_page.get_plot_img()
    expect(plot_img).to_be_visible()


def test_parameter_options_follow_database_and_sections_can_be_removed(
    page: Page, setup
):
    plot_page = setup
    database_selector = plot_page.page.locator("#id_database_1")
    parameter_selector = plot_page.page.locator("#id_parameter_1")
    database_selector.select_option("rems")
    rems_parameter_width = parameter_selector.evaluate(
        "select => select.getBoundingClientRect().width"
    )
    database_selector.select_option("inta")
    inta_parameter_width = parameter_selector.evaluate(
        "select => select.getBoundingClientRect().width"
    )
    assert inta_parameter_width == rems_parameter_width
    database_selector.select_option("rems")
    plot_page.page.locator("#id_parameter_1").select_option("mean_temp")
    expect(
        plot_page.page.locator("#id_parameter_1 option[value='uv_abc_daylight_peak']")
    ).to_have_count(1)

    plot_page.add_parameter_button.click()
    plot_page.select_parameter(2, "inta", "max_temp")
    plot_page.add_parameter_button.click()
    plot_page.select_parameter(3, "rems", "pressure")
    expect(plot_page.parameter_sections).to_have_count(3)
    expect(plot_page.add_parameter_button).to_be_hidden()
    remove_button = plot_page.parameter_sections.nth(1).locator(
        ".remove-parameter"
    )
    expect(remove_button).to_have_text("-")
    expect(remove_button).to_have_attribute("title", "Remove parameter")
    plot_page.parameter_sections.nth(1).locator(".remove-parameter").click()
    expect(plot_page.parameter_sections.nth(1)).to_be_hidden()
    expect(plot_page.add_parameter_button).to_be_visible()
    plot_page.add_parameter_button.click()
    plot_page.select_parameter(2, "inta", "max_temp")

    ordered_databases = plot_page.parameter_sections.locator(
        ".plot-database"
    ).evaluate_all(
        "selects => selects.filter(select => !select.closest('section').hidden)"
        ".map(select => select.value)"
    )
    assert ordered_databases == ["rems", "rems", "inta"]

    plot_page.plot_button.click()
    expect(page).to_have_url(
        f"{plot_page.url}?period=whole"
        "&database_1=rems&parameter_1=mean_temp"
        "&database_2=rems&parameter_2=pressure"
        "&database_3=inta&parameter_3=max_temp"
    )
    expect(plot_page.get_plot_img()).to_be_visible()


def test_mobile_weather_pages_have_side_gutters_without_horizontal_overflow(
    page: Page, setup
):
    plot_page = setup
    page.set_viewport_size({"width": 375, "height": 812})

    for url in (plot_page.url, f"{plot_page.base_url}list"):
        page.goto(url)
        layout = page.locator("main > .container").evaluate(
            """container => ({
                paddingLeft: parseFloat(getComputedStyle(container).paddingLeft),
                contentLeft: container.querySelector('h1').getBoundingClientRect().left,
                viewportWidth: document.documentElement.clientWidth,
                pageWidth: document.documentElement.scrollWidth
            })"""
        )

        assert layout["paddingLeft"] >= 16
        assert layout["contentLeft"] >= 16
        assert layout["pageWidth"] <= layout["viewportWidth"]


def test_requires_a_parameter_selection(page: Page, setup):
    plot_page = setup
    plot_page.plot_button.click()
    expect(page.get_by_text("Select at least one parameter to plot.")).to_be_visible()
