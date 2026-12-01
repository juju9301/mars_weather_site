from django import forms


PLOT_DATABASE_CHOICES = (
    ("inta", "INTA"),
    ("rems", "REMS"),
)

PLOT_PARAMETER_CONFIG = {
    "inta": {
        "ls": {
            "label": "Solar longitude",
            "unit": "solar_longitude",
            "axis_label": "Solar longitude (°)",
        },
        "max_temp": {
            "label": "Maximum air temperature",
            "unit": "temperature",
            "axis_label": "Temperature (°C)",
        },
        "min_temp": {
            "label": "Minimum air temperature",
            "unit": "temperature",
            "axis_label": "Temperature (°C)",
        },
        "max_gts_temp": {
            "label": "Maximum ground temperature",
            "unit": "temperature",
            "axis_label": "Temperature (°C)",
        },
        "min_gts_temp": {
            "label": "Minimum ground temperature",
            "unit": "temperature",
            "axis_label": "Temperature (°C)",
        },
        "pressure": {
            "label": "Pressure",
            "unit": "pressure",
            "axis_label": "Pressure (Pa)",
        },
        "sunrise": {
            "label": "Sunrise",
            "unit": "ltst",
            "axis_label": "Local true solar time (LTST)",
        },
        "sunset": {
            "label": "Sunset",
            "unit": "ltst",
            "axis_label": "Local true solar time (LTST)",
        },
    },
    "rems": {
        "max_temp": {
            "label": "Maximum air temperature",
            "unit": "temperature",
            "axis_label": "Temperature (°C)",
        },
        "min_temp": {
            "label": "Minimum air temperature",
            "unit": "temperature",
            "axis_label": "Temperature (°C)",
        },
        "mean_temp": {
            "label": "Mean air temperature",
            "unit": "temperature",
            "axis_label": "Temperature (°C)",
        },
        "max_gts_temp": {
            "label": "Maximum ground temperature",
            "unit": "temperature",
            "axis_label": "Temperature (°C)",
        },
        "min_gts_temp": {
            "label": "Coldest burst mean",
            "unit": "temperature",
            "axis_label": "Temperature (°C)",
        },
        "mean_gts_temp": {
            "label": "Mean ground temperature",
            "unit": "temperature",
            "axis_label": "Temperature (°C)",
        },
        "raw_min_gts_temp": {
            "label": "Raw minimum ground temperature",
            "unit": "temperature",
            "axis_label": "Temperature (°C)",
        },
        "pressure": {
            "label": "Mean pressure",
            "unit": "pressure",
            "axis_label": "Pressure (Pa)",
        },
        "min_pressure": {
            "label": "Minimum pressure",
            "unit": "pressure",
            "axis_label": "Pressure (Pa)",
        },
        "max_pressure": {
            "label": "Maximum pressure",
            "unit": "pressure",
            "axis_label": "Pressure (Pa)",
        },
        "sunrise": {
            "label": "Sunrise",
            "unit": "ltst",
            "axis_label": "Local true solar time (LTST)",
        },
        "sunset": {
            "label": "Sunset",
            "unit": "ltst",
            "axis_label": "Local true solar time (LTST)",
        },
        "uv_abc_daylight_mean": {
            "label": "Daylight mean UV_ABC irradiance",
            "unit": "uv_irradiance",
            "axis_label": "UV_ABC irradiance (W/m²)",
        },
        "uv_abc_daylight_peak": {
            "label": "Daylight peak UV_ABC irradiance",
            "unit": "uv_irradiance",
            "axis_label": "UV_ABC irradiance (W/m²)",
        },
    },
}

PLOT_DATABASE_LABELS = dict(PLOT_DATABASE_CHOICES)
PLOT_PARAMETER_CHOICES = {
    database: tuple(
        (name, config["label"])
        for name, config in parameters.items()
    )
    for database, parameters in PLOT_PARAMETER_CONFIG.items()
}


class PlotForm(forms.Form):
    period = forms.ChoiceField(
        label="Period",
        choices=(("whole", "Whole available period"),),
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.selection_fields = []
        for index in range(1, 4):
            database_name = f"database_{index}"
            parameter_name = f"parameter_{index}"
            self.fields[database_name] = forms.ChoiceField(
                label="Database",
                required=False,
                choices=(("", "Select database"),) + PLOT_DATABASE_CHOICES,
                widget=forms.Select(attrs={
                    "class": "form-select plot-database w-full min-w-0",
                    "data-selection-index": index,
                }),
            )
            selected_database = self.data.get(database_name, "")
            parameter_choices = PLOT_PARAMETER_CHOICES.get(
                selected_database, ()
            )
            self.fields[parameter_name] = forms.ChoiceField(
                label="Parameter",
                required=False,
                choices=(("", "Select parameter"),) + parameter_choices,
                widget=forms.Select(attrs={
                    "class": "form-select plot-parameter w-full min-w-0",
                    "data-selection-index": index,
                }),
            )
            self.selection_fields.append((database_name, parameter_name))

    def clean(self):
        cleaned_data = super().clean()
        selections = []
        seen = set()

        for database_field, parameter_field in self.selection_fields:
            database = cleaned_data.get(database_field)
            parameter = cleaned_data.get(parameter_field)
            if not database and not parameter:
                continue
            if database and not parameter:
                self.add_error(parameter_field, "Select a parameter.")
                continue
            if not database or not parameter:
                continue

            key = (database, parameter)
            if key in seen:
                self.add_error(parameter_field, "This parameter is already selected.")
                continue
            seen.add(key)
            config = PLOT_PARAMETER_CONFIG[database][parameter]
            selections.append({
                "database": database,
                "database_label": PLOT_DATABASE_LABELS[database],
                "parameter": parameter,
                **config,
            })

        if not selections and not any(self.errors.values()):
            self.add_error("parameter_1", "Select at least one parameter to plot.")

        cleaned_data["selections"] = selections
        return cleaned_data
