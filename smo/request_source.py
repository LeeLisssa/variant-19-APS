import math

from .request import Request


class RequestSource:
    """Бесконечный источник (ИБ). Поток заявок пуассоновский (ИЗ1), то есть
    интервалы между заявками распределены по экспоненциальному закону."""

    def __init__(self, source_id: int, arrival_rate: float, rng):
        self._source_id = source_id
        self._next_request_id = 1
        self._arrival_rate = arrival_rate
        self._rng = rng
        # момент следующей заявки, из этих значений складывается календарь событий
        self._next_arrival_time = math.inf

    @property
    def source_id(self):
        return self._source_id

    @property
    def arrival_rate(self):
        return self._arrival_rate

    @property
    def next_arrival_time(self):
        return self._next_arrival_time

    def generate_request(self, current_time: float) -> Request:
        request = Request(self._next_request_id, self._source_id, current_time)
        self._next_request_id += 1
        return request

    def schedule_next_arrival(self, current_time: float) -> float:
        self._next_arrival_time = current_time + self._sample_interarrival_time()
        return self._next_arrival_time

    def _sample_interarrival_time(self) -> float:
        return self._rng.expovariate(self._arrival_rate)
