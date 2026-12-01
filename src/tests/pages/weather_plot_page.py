from playwright.sync_api import Page
from .base_page import BasePage


class WeatherPlotPage(BasePage):
    def __init__(self, page: Page):
        super().__init__(page)
        self.path = 'plot'
        self.url = self.base_url + self.path

        self.period_selector = page.locator('select#id_period')
        self.add_parameter_button = page.get_by_role(
            'button', name='Add another parameter option'
        )
        self.plot_button = page.get_by_role('button', name='Plot')
        self.parameter_sections = page.locator('.plot-parameter-section')

    def navigate(self):
        self.page.goto(self.url)

    def select_parameter(self, index, database, parameter):
        self.page.locator(f'#id_database_{index}').select_option(database)
        self.page.locator(f'#id_parameter_{index}').select_option(parameter)

    def fill_plot_and_submit(self, database, parameter):
        self.period_selector.select_option('whole')
        self.select_parameter(1, database, parameter)
        self.plot_button.click()

    def get_plot_img(self):
        return self.page.get_by_alt_text('Weather Plot')

    def get_img_src(self):
        plot_img = self.get_plot_img()
        plot_img.get_attribute('src')

    def get_plot_url(self, database, parameter):
        return (
            f'{self.url}?period=whole&database_1={database}'
            f'&parameter_1={parameter}'
        )