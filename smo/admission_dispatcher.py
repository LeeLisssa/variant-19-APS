from .request import Request
from .ring_buffer import RingBuffer
from .statistics import Statistics


class AdmissionDispatcher:
    """Диспетчер постановки. Срабатывает, когда источник сгенерировал заявку.
    Работает только с буфером, о приборах ничего не знает."""

    def __init__(self, buffer: RingBuffer, statistics: Statistics):
        self._buffer = buffer
        self._statistics = statistics

    def on_request_generated(self, request: Request):
        self._put_request(request)

    def _put_request(self, request: Request):
        old = self._buffer.put(request)
        place = self._buffer.index_of(request)
        if old is not None:
            # мест не было: заявка под указателем выбита, ей отказ
            old.reject(request.arrival_time)
            self._statistics.record_rejected(old, place)
        self._statistics.record_buffered(request, place, self._buffer.marker_for(request.source_id))
