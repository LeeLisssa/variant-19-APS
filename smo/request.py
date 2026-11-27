from enum import Enum


class RequestStatus(Enum):
    CREATED = "создана"
    WAITING = "в буфере"
    PROCESSING = "на приборе"
    COMPLETED = "обслужена"
    REJECTED = "отказ"


class Request:
    """Заявка. Номер состоит из номера источника и порядкового номера заявки
    этого источника: 2.3 - третья заявка второго источника."""

    def __init__(self, request_id: int, source_id: int, arrival_time: float):
        self._id = request_id
        self._source_id = source_id
        self._arrival_time = arrival_time
        self._service_start_time = None
        self._service_end_time = None
        self._reject_time = None
        self._status = RequestStatus.CREATED

    @property
    def id(self):
        return self._id

    @property
    def source_id(self):
        return self._source_id

    @property
    def arrival_time(self):
        return self._arrival_time

    @property
    def service_start_time(self):
        return self._service_start_time

    @property
    def service_end_time(self):
        return self._service_end_time

    @property
    def status(self):
        return self._status

    @property
    def label(self):
        return f"{self._source_id}.{self._id}"

    def mark_waiting(self):
        self._status = RequestStatus.WAITING

    def start_service(self, time: float):
        self._service_start_time = time
        self._status = RequestStatus.PROCESSING

    def complete(self, time: float):
        self._service_end_time = time
        self._status = RequestStatus.COMPLETED

    def reject(self, time: float):
        self._reject_time = time
        self._status = RequestStatus.REJECTED

    def waiting_time(self) -> float:
        # для выбитой заявки ожидание считается до момента отказа
        if self._status == RequestStatus.REJECTED:
            return self._reject_time - self._arrival_time
        return self._service_start_time - self._arrival_time

    def service_time(self) -> float:
        if self._status == RequestStatus.REJECTED:
            return 0.0
        return self._service_end_time - self._service_start_time

    def system_time(self) -> float:
        return self.waiting_time() + self.service_time()
