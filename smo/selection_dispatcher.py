from .device_registry import DeviceRegistry
from .request import RequestStatus
from .ring_buffer import RingBuffer
from .service_device import ServiceDevice
from .statistics import Statistics


class SelectionDispatcher:
    """Диспетчер выбора.

    Срабатывает в двух случаях: освободился прибор (on_device_freed) или в буфер
    поставили заявку (dispatch_batch вызывается сразу после диспетчера постановки).

    Заявки выбираются пакетами (Д2Б5). Пакет - это все заявки самого приоритетного
    источника, которые стоят в буфере в момент выбора первой из них. Пока в буфере
    есть заявки пакета, на приборы идут только они. Заявки того же источника,
    пришедшие позже, в пакет уже не попадают.
    Прибор выбирается по номеру (Д2П1).
    """

    def __init__(self, buffer: RingBuffer, device_registry: DeviceRegistry, statistics: Statistics):
        self._buffer = buffer
        self._device_registry = device_registry
        self._statistics = statistics
        self._active_batch_source_id = None
        self._active_batch = []     # заявки текущего пакета

    @property
    def active_batch_source_id(self):
        return self._active_batch_source_id

    def get_active_batch(self) -> list:
        """Заявки пакета, которые еще стоят в буфере."""
        return [r for r in self._active_batch if r.status == RequestStatus.WAITING]

    def on_device_freed(self, device: ServiceDevice, time: float):
        request = device.finish_service(time)
        self._statistics.record_completed(request, device.device_id)
        self.dispatch_batch(time)

    def dispatch_batch(self, time: float):
        """Отправляет заявки пакета на свободные приборы.
        Если свободных приборов нет, заявки остаются ждать в буфере."""
        while not self._buffer.is_empty() and self._device_registry.get_free_devices():
            if not self.continue_active_batch_if_not_exhausted():
                # старый пакет закончился, формируем новый
                self._active_batch_source_id = self._select_batch_source()
                self._active_batch = self._buffer.get_requests_by_source(self._active_batch_source_id)
                self._statistics.record_batch(self._active_batch_source_id, self._active_batch)
            device = self._device_registry.find_first_free_device()
            self._assign_one_request(device, time)
        self.continue_active_batch_if_not_exhausted()

    def continue_active_batch_if_not_exhausted(self) -> bool:
        """True, если в буфере еще есть заявки активного пакета. Исчерпанный пакет сбрасывается."""
        if self._active_batch_source_id is None:
            return False
        # заявку пакета могли выбить из буфера, такие тоже убираем
        self._active_batch = self.get_active_batch()
        if self._active_batch:
            return True
        self.reset_active_batch()
        return False

    def reset_active_batch(self):
        self._active_batch_source_id = None
        self._active_batch = []

    def _select_batch_source(self) -> int:
        return self._buffer.get_batch_source_id()

    def _assign_one_request(self, device: ServiceDevice, time: float):
        # буфер отдает самую раннюю заявку источника, а заявки пакета всегда
        # старше тех, что пришли после его формирования
        place = self._buffer.index_of(self._active_batch[0])
        request = self._buffer.extract_next_from_batch(self._active_batch_source_id)
        self._active_batch.remove(request)
        self._statistics.record_selected(request, place, len(self._active_batch))
        end_time = device.start_service(request, time)
        self._statistics.record_started(request, device.device_id, end_time)
