"""
weather_module.py
@K.Tschuertz
"""


from .base_api_module import BaseAPIModule
from .models import MetricPayload


class WeatherModule(BaseAPIModule):
    def __init__(
        self,
        module_name: str = "weather",
        display_title: str = "Wetter in Nürnberg",
        interval_sec: int = 1800,

        #interval anpassen?
    ):

        
        super().__init__(module_name, display_title, interval_sec)

    def fetch_data(self) -> MetricPayload:
       #todo: api (open meteo) einfügen und rohdaten parsen
        return MetricPayload(
            value="—",
            label="Wird geladen", #platzhalter   
            sub_metrics={},
        )