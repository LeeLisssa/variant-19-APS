import math

from .request import Request


class ServiceDevice:
    """Прибор. Время обслуживания распределено равномерно
    на отрезке [service_min, service_max] (ПЗ2)."""

    def __init__(self, device_id: int, service_min: float, service_max: float, rng):
        self._device_id = device_id
        self._busy = False
        self._current_request = None
        self._service_min = service_min
        self._service_max = service_max
        self._accumulated_busy_time = 0.0
        self._service_end_time = math.inf   # когда прибор освободится, нужно для календаря событий
        self._rng = rng

    @property
    def device_id(self):
        return self._device_id

    @property
    def current_request(self):
        return self._current_request

    @property
    def accumulated_busy_time(self):
        return self._accumulated_busy_time

    @property
    def service_end_time(self):
        return self._service_end_time

    def is_free(self) -> bool:
        return not self._busy

    def start_service(self, request: Request, time: float) -> float:
        """Берет заявку на обслуживание и возвращает момент, когда оно закончится."""
        self._busy = True
        self._current_request = request
        request.start_service(time)
        self._service_end_time = time + self._sample_service_time()
        return self._service_end_time

    def finish_service(self, time: float) -> Request:
        request = self._current_request
        request.complete(time)
        self._accumulated_busy_time += request.service_time()
        self._busy = False
        self._current_request = None
        self._service_end_time = math.inf
        return request

    def busy_time(self, time: float) -> float:
        """Сколько прибор проработал к моменту time, считая заявку, которая еще обслуживается."""
        total = self._accumulated_busy_time
        if self._busy:
            total += time - self._current_request.service_start_time
        return total

    def _sample_service_time(self) -> float:
        return self._rng.uniform(self._service_min, self._service_max)
