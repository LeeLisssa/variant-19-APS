from .request import Request


def mean(values):
    if not values:
        return 0.0
    return sum(values) / len(values)


def variance(values):
    """Несмещенная оценка дисперсии."""
    if len(values) < 2:
        return 0.0
    m = mean(values)
    return sum((x - m) ** 2 for x in values) / (len(values) - 1)


class Statistics:
    """Статистика по источникам и приборам.

    Времена ожидания, обслуживания и пребывания записываются для каждой обслуженной
    заявки, по ним потом считаются средние и дисперсии.
    В пошаговом режиме (keep_journal=True) дополнительно ведется журнал событий.
    """

    def __init__(self, source_ids, device_ids, keep_journal=False):
        self._generated_by_source = {i: 0 for i in source_ids}
        self._completed_by_source = {i: 0 for i in source_ids}
        self._rejected_by_source = {i: 0 for i in source_ids}
        self._waiting_times_by_source = {i: [] for i in source_ids}
        self._service_times_by_source = {i: [] for i in source_ids}
        self._system_times_by_source = {i: [] for i in source_ids}
        self._device_busy_times = {j: 0.0 for j in device_ids}
        self._device_completed = {j: 0 for j in device_ids}
        self._journal = [] if keep_journal else None
        self._step = 0
        self._time = 0.0    # текущее модельное время, в конце прогона это общее время реализации

    def begin_step(self, step: int, time: float):
        """Начало шага. Все события одного шага происходят в один момент времени."""
        self._step = step
        self._time = time

    def record_generated(self, request: Request):
        self._generated_by_source[request.source_id] += 1
        if self._journal is not None:
            self._log("заявка сгенерирована", request,
                      f"Источник И{request.source_id} сгенерировал заявку {request.label}")

    def record_buffered(self, request: Request, place: int, marker: int):
        if self._journal is not None:
            self._log("постановка в буфер", request,
                      f"Заявка {request.label} поставлена на место {place + 1}, "
                      f"указатель перешел на место {marker + 1}")

    def record_rejected(self, request: Request, place=None):
        self._rejected_by_source[request.source_id] += 1
        if self._journal is not None:
            where = "" if place is None else f" (место {place + 1})"
            self._log("выбивание из буфера", request,
                      f"Буфер заполнен: заявка {request.label} под указателем{where} "
                      f"выбита и получает отказ")

    def record_batch(self, source_id: int, requests):
        if self._journal is not None:
            labels = ", ".join(r.label for r in requests)
            self._log("формирование пакета", None,
                      f"Сформирован пакет источника И{source_id}: {labels}")

    def record_selected(self, request: Request, place: int, left: int):
        if self._journal is not None:
            self._log("выбор заявки из пакета", request,
                      f"Заявка {request.label} выбрана из пакета, место {place + 1} освободилось, "
                      f"в пакете осталось заявок: {left}")

    def record_started(self, request: Request, device_id: int, end_time: float):
        if self._journal is not None:
            self._log("отправка на прибор", request,
                      f"Заявка {request.label} отправлена на прибор П{device_id}, "
                      f"обслуживание закончится в {end_time:.4f}")

    def record_completed(self, request: Request, device_id: int):
        source_id = request.source_id
        self._completed_by_source[source_id] += 1
        self._waiting_times_by_source[source_id].append(request.waiting_time())
        self._service_times_by_source[source_id].append(request.service_time())
        self._system_times_by_source[source_id].append(request.system_time())
        self._device_busy_times[device_id] += request.service_time()
        self._device_completed[device_id] += 1
        if self._journal is not None:
            self._log("обслуживание завершено", request,
                      f"Прибор П{device_id} закончил обслуживание заявки {request.label} и освободился")

    def record_end(self, text: str):
        if self._journal is not None:
            self._log("конец моделирования", None, text)

    def generated_count(self, source_id=None) -> int:
        return self._count(self._generated_by_source, source_id)

    def rejected_count(self, source_id=None) -> int:
        return self._count(self._rejected_by_source, source_id)

    def completed_count(self, source_id=None) -> int:
        return self._count(self._completed_by_source, source_id)

    def device_completed(self, device_id: int) -> int:
        return self._device_completed[device_id]

    # Показатели считаются по одному источнику, а если номер не указан, по всем сразу.
    # Времена берутся только по обслуженным заявкам.

    def refusal_probability(self, source_id=None) -> float:
        generated = self.generated_count(source_id)
        if generated == 0:
            return 0.0
        return self.rejected_count(source_id) / generated

    def mean_waiting_time(self, source_id=None) -> float:
        return mean(self._values(self._waiting_times_by_source, source_id))

    def waiting_time_variance(self, source_id=None) -> float:
        return variance(self._values(self._waiting_times_by_source, source_id))

    def mean_service_time(self, source_id=None) -> float:
        return mean(self._values(self._service_times_by_source, source_id))

    def service_time_variance(self, source_id=None) -> float:
        return variance(self._values(self._service_times_by_source, source_id))

    def mean_system_time(self, source_id=None) -> float:
        return mean(self._values(self._system_times_by_source, source_id))

    def system_time_variance(self, source_id=None) -> float:
        return variance(self._values(self._system_times_by_source, source_id))

    def device_utilization(self, device_id: int) -> float:
        """Коэффициент использования: время работы прибора / общее время реализации."""
        if self._time == 0:
            return 0.0
        return self._device_busy_times[device_id] / self._time

    def build_automatic_report(self) -> dict:
        """Данные для сводных таблиц автоматического режима (ОР1)."""
        devices = [
            {"id": j, "usage": self.device_utilization(j), "completed": self._device_completed[j]}
            for j in self._device_busy_times
        ]
        return {
            "sources": [self._source_row(i) for i in self._generated_by_source],
            "total": self._source_row(None),
            "devices": devices,
            "usage": mean([d["usage"] for d in devices]),
            "time": self._time,
        }

    def show_stepwise_state(self) -> dict:
        """Данные для пошагового режима (ОД1): счетчики по источникам и события последнего шага."""
        sources = []
        for i in self._generated_by_source:
            sources.append({
                "id": i,
                "generated": self._generated_by_source[i],
                "rejected": self._rejected_by_source[i],
                "completed": self._completed_by_source[i],
                "p_refusal": self.refusal_probability(i),
            })
        total = {
            "generated": self.generated_count(),
            "rejected": self.rejected_count(),
            "completed": self.completed_count(),
            "p_refusal": self.refusal_probability(),
        }
        # события текущего шага лежат в конце журнала
        events = []
        for record in reversed(self._journal or []):
            if record["step"] != self._step:
                break
            events.insert(0, record)
        return {"sources": sources, "total": total, "events": events}

    def journal_tail(self, count: int) -> list:
        return (self._journal or [])[-count:]

    def _source_row(self, source_id):
        return {
            "source": source_id,
            "generated": self.generated_count(source_id),
            "rejected": self.rejected_count(source_id),
            "p_refusal": self.refusal_probability(source_id),
            "t_system": self.mean_system_time(source_id),
            "t_wait": self.mean_waiting_time(source_id),
            "t_service": self.mean_service_time(source_id),
            "d_wait": self.waiting_time_variance(source_id),
            "d_service": self.service_time_variance(source_id),
        }

    def _count(self, counters, source_id):
        if source_id is None:
            return sum(counters.values())
        return counters[source_id]

    def _values(self, times, source_id):
        if source_id is not None:
            return times[source_id]
        result = []
        for values in times.values():
            result += values
        return result

    def _log(self, event, request, text):
        self._journal.append({
            "step": self._step,
            "time": self._time,
            "event": event,
            "request": request.label if request else "",
            "text": text,
        })
