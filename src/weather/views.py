from django.http import Http404
from django.shortcuts import render
from .models import RemsWeather, Weather
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from .serializers import WeatherSerializer
from .forms import (
    PLOT_DATABASE_CHOICES,
    PLOT_PARAMETER_CHOICES,
    PLOT_PARAMETER_CONFIG,
    PlotForm,
)
from rest_framework import generics, status
from rest_framework.response import Response
from datetime import datetime
import math

from io import BytesIO
import base64
import matplotlib
matplotlib.use('Agg')
from matplotlib import pyplot as plt
from matplotlib.ticker import FuncFormatter


LTST_METRICS = frozenset(('sunrise', 'sunset'))
PLOT_MODELS = {
    'inta': Weather,
    'rems': RemsWeather,
}
PLOT_LINE_COLORS = (
    'darkorange',
    'royalblue',
    'seagreen',
)


def weather_list(request):
    inta_weather = Weather.objects.filter(source="inta-csic")
    sol_query = request.GET.get('sol')
    date_query = request.GET.get('terrestrial_date')
    
    if sol_query:
        soles = inta_weather.filter(sol=sol_query)
    elif date_query:
        soles = inta_weather.filter(terrestrial_date=date_query)
    else:
        soles = inta_weather
    
    paginator = Paginator(soles, 50)  # Show 50 sols per page
    page_number = request.GET.get('page')
    
    try:
        page_obj = paginator.page(page_number)
    except PageNotAnInteger:
        page_obj = paginator.page(1)
    except EmptyPage:
        page_obj = paginator.page(paginator.num_pages)
    
    return render(request, 'weather/weather_list.html', {'soles': soles, 'page_obj': page_obj})

def weather_detail(request, sol):
    inta_weather = Weather.objects.filter(source="inta-csic", sol=sol).first()
    rems_weather = RemsWeather.objects.filter(sol=sol).first()
    if inta_weather is None and rems_weather is None:
        raise Http404

    quality_summary = {}
    if rems_weather is not None:
        quality_summary = rems_weather.rems_quality_summary or {}
    metric_labels = (
        ("air_temperature", "Air temperature"),
        ("ground_temperature", "Ground temperature (GTS)"),
        ("pressure", "Pressure"),
        ("uv_abc_daylight", "Daylight UV_ABC irradiance"),
    )
    metrics = quality_summary.get("metrics", {})
    quality_metrics = []
    for metric_key, label in metric_labels:
        metric = metrics.get(metric_key)
        if not isinstance(metric, dict):
            continue
        flags = metric.get("confidence_flag_counts", {})
        quality_metrics.append({
            "label": label,
            "valid_samples": metric.get("valid_samples"),
            "total_samples": metric.get("total_samples"),
            "daylight_samples": metric.get("daylight_samples"),
            "burst_count": metric.get("burst_count"),
            "coldest_burst_valid_samples": metric.get(
                "coldest_burst_valid_samples"
            ),
            "coldest_burst_mean_celsius": metric.get(
                "coldest_burst_mean_celsius"
            ),
            "confidence_flags": list(flags.items())
            if isinstance(flags, dict)
            else [],
        })
    return render(
        request,
        'weather/weather_detail.html',
        {
            'sol': inta_weather,
            'sol_number': sol,
            'rems_weather': rems_weather,
            'quality_summary': quality_summary,
            'quality_metrics': quality_metrics,
        },
    )

def generate_weather_plot(request):
    form = PlotForm(request.GET if request.GET else None)
    selection_controls = [
        {
            'index': index,
            'database': form[f'database_{index}'],
            'parameter': form[f'parameter_{index}'],
            'visible': (
                index == 1
                or bool(form.data.get(f'database_{index}'))
                or bool(form.data.get(f'parameter_{index}'))
            ),
        }
        for index in range(1, 4)
    ]
    parameter_options = {
        database: [
            {'value': parameter, 'label': label}
            for parameter, label in PLOT_PARAMETER_CHOICES[database]
        ]
        for database, _ in PLOT_DATABASE_CHOICES
    }
    context = {
        'form': form,
        'selection_controls': selection_controls,
        'parameter_options': parameter_options,
    }

    if request.GET and form.is_valid():
        series = []
        empty_series = []
        for selection in form.cleaned_data['selections']:
            database = selection['database']
            parameter = selection['parameter']
            queryset = PLOT_MODELS[database].objects.all()
            if database == 'inta':
                queryset = queryset.filter(source='inta-csic')
            points = [
                (sol, _plot_value(parameter, value))
                for sol, value in queryset.values_list('sol', parameter).order_by('sol')
            ]
            if not any(value is not None for _, value in points):
                empty_series.append(
                    f"{selection['database_label']} — {selection['label']}"
                )
                continue
            series.append({
                **selection,
                'label': f"{selection['database_label']} — {selection['label']}",
                'sols': [sol for sol, _ in points],
                'values': [
                    value if value is not None else float('nan')
                    for _, value in points
                ],
            })

        if not series:
            context['error'] = 'No data is available for the selected parameters.'
        else:
            plotted_sols = [
                sol
                for item in series
                for sol, value in zip(item['sols'], item['values'])
                if not math.isnan(value)
            ]
            sol_from, sol_to = min(plotted_sols), max(plotted_sols)
            context.update({
                'plot_image': _generate_plot(series, sol_from, sol_to),
                'plot_sol_from': sol_from,
                'plot_sol_to': sol_to,
                'plot_panel_count': len({item['unit'] for item in series}),
                'plot_series_count': len(series),
                'empty_series': empty_series,
            })

    return render(request, 'weather/weather_plot.html', context)


def _plot_value(parameter, value):
    if parameter in LTST_METRICS:
        return _ltst_to_hours(value)
    return value


def _generate_plot(series, sol_from, sol_to):
    grouped_series = {}
    for item in series:
        grouped_series.setdefault(item['unit'], []).append(item)

    figure, axes = plt.subplots(
        len(grouped_series),
        1,
        figsize=(10, max(4, 3.6 * len(grouped_series))),
        sharex=True,
        squeeze=False,
    )
    buffer = BytesIO()
    try:
        figure.suptitle(
            f'Weather parameters over the whole available period '
            f'(Sol {sol_from}–{sol_to})'
        )
        for axis, (unit, unit_series) in zip(axes.flat, grouped_series.items()):
            for index, item in enumerate(unit_series):
                axis.plot(
                    item['sols'],
                    item['values'],
                    label=item['label'],
                    color=PLOT_LINE_COLORS[index],
                    marker='o',
                    markersize=3,
                )
            axis.set_ylabel(unit_series[0]['axis_label'])
            axis.legend()
            axis.grid()
            if unit == 'ltst':
                axis.set_ylim(0, 24)
                axis.set_yticks(range(0, 24, 2))
                axis.yaxis.set_major_formatter(
                    FuncFormatter(lambda value, _: _format_ltst_tick(value))
                )
        axes.flat[-1].set_xlabel('Sol')
        figure.tight_layout(rect=(0, 0, 1, 0.96))
        figure.savefig(buffer, format='png')
        buffer.seek(0)
        image_base64 = base64.b64encode(buffer.read()).decode('utf-8')
        return f'data:image/png;base64,{image_base64}'
    finally:
        plt.close(figure)
        buffer.close()


def _ltst_to_hours(value):
    if not isinstance(value, str) or ':' not in value:
        return None
    try:
        hour_text, minute_text = value.split(':', maxsplit=1)
        hour = int(hour_text)
        minute = int(minute_text)
    except ValueError:
        return None
    if not 0 <= hour < 24 or not 0 <= minute < 60:
        return None
    return hour + minute / 60


def _format_ltst_tick(hours):
    total_minutes = round(hours * 60)
    return f'{total_minutes // 60:02d}:{total_minutes % 60:02d}'

# API views

class WeatherGetApiView(generics.ListAPIView):
    serializer_class = WeatherSerializer

    def get_queryset(self):
        queryset = Weather.objects.all()
        ids = self.request.data.get('ids')
        sols = self.request.data.get('sols')
        terrestrial_dates = self.request.data.get('terrestrial_dates')

        if ids:
            if not isinstance(ids, list):
                raise ValueError("'ids' must be a list of integers")
            if not all(isinstance(id, int) for id in ids):
                raise ValueError("All values in 'ids' must be integers")
            queryset = queryset.filter(id__in=ids)

        if sols:
            if not isinstance(sols, list):
                raise ValueError("'sols' must be a list of integers")
            if not all(isinstance(sol, int) for sol in sols):
                raise ValueError("All values in 'sols' must be integers")
            queryset = queryset.filter(sol__in=sols)

        if terrestrial_dates:
            if not isinstance(terrestrial_dates, list):
                raise ValueError("'terrestrial_dates' must be a list of strings")
            if not all(isinstance(date, str) for date in terrestrial_dates):
                raise ValueError("All values in 'terrestrial_dates' must be strings")
            # Validate date format (YYYY-MM-DD)
            for date in terrestrial_dates:
                try:
                    datetime.strptime(date, '%Y-%m-%d')
                except ValueError:
                    raise ValueError(f"Invalid date format: {date}. Expected format: YYYY-MM-DD")
            queryset = queryset.filter(terrestrial_date__in=terrestrial_dates)

        return queryset

    def list(self, request, *args, **kwargs):
        try:
            queryset = self.get_queryset()
            serializer = self.get_serializer(queryset, many=True)
            return Response(serializer.data)
        except ValueError as e:
            return Response(
                {"error": str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )

