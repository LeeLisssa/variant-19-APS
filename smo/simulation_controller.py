import random

from .admission_dispatcher import AdmissionDispatcher
from .config import Config
from .device_registry import DeviceRegistry
from .request_source import RequestSource
from .ring_buffer import RingBuffer
from .selection_dispatcher import SelectionDispatcher
from .service_device import ServiceDevice
from .statistics import Statistics
from .zoned_buffer import ZonedBuffer


class SimulationController:
    """Управляет моделированием по принципу особых событий.

    Особые события: источник сгенерировал заявку, прибор освободился, конец
    моделирования. На каждом шаге из календаря берется ближайшее событие,
    модельное время переводится на него и вызывается обработчик.

    Источники останавливаются, когда сгенерировано заданное число заявок (или
    наступило время until_time). После этого приборы дообслуживают то, что
    осталось в системе.
    """

    def __init__(self, config: Config, rng=None, keep_journal=False):
        self._config = config
        self._rng = rng or random.Random(config.seed)
        self._keep_journal = keep_journal
        self.initialize()

    def initialize(self):
        """Создает все элементы системы и назначает время первой заявки каждого источника."""
        config = self._config
        source_ids = range(1, config.sources + 1)
        device_ids = range(1, config.devices + 1)

        self._current_time = 0.0
        self._step = 0
        self._generated = 0
        self._until_time = config.until_time
        self._generation_stopped = False
        self._finished = False
        self._last_event = "Начальное состояние: система пустая, источники ждут первых заявок"

        self._statistics = Statistics(source_ids, device_ids, self._keep_journal)
        if config.zoned:
            self._buffer = ZonedBuffer(config.buffer_size, source_ids)
        else:
            self._buffer = RingBuffer(config.buffer_size)
        devices = [ServiceDevice(j, config.service_min, config.service_max, self._rng)
                   for j in device_ids]
        self._device_registry = DeviceRegistry(devices)
        self._admission_dispatcher = AdmissionDispatcher(self._buffer, self._statistics)
        self._selection_dispatcher = SelectionDispatcher(
            self._buffer, self._device_registry, self._statistics)
        self._sources = [RequestSource(i, config.rates[i - 1], self._rng) for i in source_ids]
        for source in self._sources:
            source.schedule_next_arrival(0.0)

    @property
    def current_time(self):
        return self._current_time

    @property
    def step(self):
        return self._step

    @property
    def is_finished(self):
        return self._finished

    @property
    def statistics(self):
        return self._statistics

    def run(self, until_time=None):
        """Прогон до конца. Если задано until_time, в этот момент источники останавливаются."""
        if until_time is not None:
            self._until_time = until_time
        while self.process_next_event():
            pass

    def process_next_event(self) -> bool:
        """Один шаг: обработка ближайшего события. Возвращает False, если моделирование закончено."""
        if self._finished:
            return False
        time, kind, element = self._nearest_event()
        self._step += 1
        self._current_time = time
        self._statistics.begin_step(self._step, time)

        if kind == "source":
            self.handle_arrival(element)
        elif kind == "device":
            self.handle_completion(element)
        else:
            self._last_event = "Наступило время окончания моделирования"
            self._stop_generation("Наступило время окончания моделирования, источники остановлены")

        if self._generation_stopped and self._system_is_empty():
            self._finished = True
            self._statistics.record_end(
                f"Все заявки покинули систему, общее время реализации {time:.4f}")
        return True

    def handle_arrival(self, source: RequestSource):
        """Событие: источник сгенерировал заявку."""
        now = self._current_time
        request = source.generate_request(now)
        self._generated += 1
        self._last_event = f"Источник И{source.source_id} сгенерировал заявку {request.label}"
        self._statistics.record_generated(request)

        # источник передает заявку диспетчеру постановки, тот ставит ее в буфер
        self._admission_dispatcher.on_request_generated(request)
        # в буфере появилась заявка: если есть свободный прибор, диспетчер выбора отправит ее на него
        self._selection_dispatcher.dispatch_batch(now)

        if self._generated == self._config.requests:
            self._stop_generation("Сгенерирована последняя заявка, источники остановлены")
        else:
            source.schedule_next_arrival(now)

    def handle_completion(self, device: ServiceDevice):
        """Событие: прибор освободился."""
        label = device.current_request.label
        self._last_event = f"Прибор П{device.device_id} закончил обслуживание заявки {label}"
        self._selection_dispatcher.on_device_freed(device, self._current_time)

    def get_calendar(self) -> list:
        """Календарь событий: когда наступит ближайшее событие у каждого источника и прибора."""
        nearest = None if self._finished else self._nearest_event()
        stats = self._statistics
        rows = []
        for source in self._sources:
            rows.append({
                "name": f"И{source.source_id}",
                "time": None if self._generation_stopped else source.next_arrival_time,
                "state": "остановлен" if self._generation_stopped else "ожидает",
                "requests": stats.generated_count(source.source_id),
                "rejected": stats.rejected_count(source.source_id),
                "next": nearest is not None and nearest[2] is source,
            })
        for device in self._device_registry.get_devices():
            rows.append({
                "name": f"П{device.device_id}",
                "time": None if device.is_free() else device.service_end_time,
                "state": "свободен" if device.is_free() else "занят",
                "requests": stats.device_completed(device.device_id),
                "rejected": None,
                "next": nearest is not None and nearest[2] is device,
            })
        rows.append({
            "name": "Конец мод.",
            "time": None if self._generation_stopped else self._until_time,
            "state": "наступил" if self._generation_stopped else "ожидает",
            "requests": f"{self._generated} из {self._config.requests}",
            "rejected": None,
            "next": nearest is not None and nearest[1] == "end",
        })
        return rows

    def snapshot(self) -> dict:
        """Состояние системы после шага. По нему строится экран пошагового режима (ОД1)."""
        state = self._statistics.show_stepwise_state()
        devices = self._device_registry.get_devices()
        batch = self._selection_dispatcher.get_active_batch()
        now = self._current_time

        for row, source in zip(state["sources"], self._sources):
            row["rate"] = source.arrival_rate
        state["total"]["in_buffer"] = self._buffer.size
        state["total"]["in_service"] = len(devices) - len(self._device_registry.get_free_devices())

        markers = self._buffer.get_markers()
        buffer = []
        for index, request in enumerate(self._buffer.get_slots()):
            buffer.append({
                "place": index + 1,
                "zone": self._buffer.zone_of(index),
                "request": request.label if request else None,
                "source": request.source_id if request else None,
                "time": request.arrival_time if request else None,
                "marker": index in markers,
                "batch": request in batch,
            })

        device_rows = []
        for device in devices:
            request = device.current_request
            device_rows.append({
                "id": device.device_id,
                "request": request.label if request else None,
                "start": request.service_start_time if request else None,
                "end": device.service_end_time if request else None,
                "completed": self._statistics.device_completed(device.device_id),
                "usage": device.busy_time(now) / now if now > 0 else 0.0,
            })

        state.update({
            "step": self._step,
            "time": now,
            "event": self._last_event,
            "finished": self._finished,
            "stopped": self._generation_stopped,
            "calendar": self.get_calendar(),
            "buffer": buffer,
            "markers": [index + 1 for index in markers],
            "batch": None,
            "devices": device_rows,
            "requests": self._config.requests,
            "seed": self._config.seed,
        })
        if self._selection_dispatcher.active_batch_source_id is not None:
            state["batch"] = {
                "source": self._selection_dispatcher.active_batch_source_id,
                "requests": [request.label for request in batch],
            }
        return state

    def _nearest_event(self):
        """Ближайшее событие календаря: (время, вид, элемент).
        При одинаковом времени сначала идут приборы, потом источники."""
        best = None
        for device in self._device_registry.get_devices():
            if not device.is_free() and (best is None or device.service_end_time < best[0]):
                best = (device.service_end_time, "device", device)
        if not self._generation_stopped:
            for source in self._sources:
                if best is None or source.next_arrival_time < best[0]:
                    best = (source.next_arrival_time, "source", source)
            if self._until_time is not None and (best is None or self._until_time < best[0]):
                best = (self._until_time, "end", None)
        return best

    def _stop_generation(self, text):
        self._generation_stopped = True
        self._statistics.record_end(text)

    def _system_is_empty(self) -> bool:
        devices = self._device_registry.get_devices()
        return self._buffer.is_empty() and len(self._device_registry.get_free_devices()) == len(devices)
