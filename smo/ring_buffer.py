from typing import Optional

from .request import Request


class RingBuffer:
    """Общий буфер.

    Д1ОЗ1 - запись по кольцу: свободное место ищется начиная с указателя.
    Д1ОО1 - если свободных мест нет, выбивается заявка, на которой стоит указатель.
    Указатель (marker_index) показывает на место, следующее за последним занятым.
    """

    def __init__(self, capacity: int):
        self._slots = [None] * capacity     # None - место свободно
        self._capacity = capacity
        self._size = 0
        self._marker_index = 0

    @property
    def capacity(self):
        return self._capacity

    @property
    def size(self):
        return self._size

    @property
    def marker_index(self):
        return self._marker_index

    def is_empty(self) -> bool:
        return self._size == 0

    def is_full(self) -> bool:
        return self._size == self._capacity

    def put(self, request: Request) -> Optional[Request]:
        """Ставит заявку в буфер. Возвращает выбитую заявку или None, если место нашлось."""
        old = None
        if self.is_full():
            # указатель обошел все кольцо и остался на том же месте:
            # заявка под ним получает отказ, новая встает вместо нее
            index = self._marker_index
            old = self._slots[index]
            self.remove(old)
        else:
            index = self._find_free_slot_from_marker()
        self._slots[index] = request
        self._size += 1
        request.mark_waiting()
        self._marker_index = index
        self._advance_marker()
        return old

    def get_batch_source_id(self) -> Optional[int]:
        """Самый приоритетный источник (с наименьшим номером) среди заявок в буфере."""
        sources = [r.source_id for r in self._slots if r is not None]
        return min(sources) if sources else None

    def get_requests_by_source(self, source_id: int) -> list:
        """Заявки источника в том порядке, в каком они поступили."""
        requests = [r for r in self._slots if r is not None and r.source_id == source_id]
        return sorted(requests, key=lambda r: (r.arrival_time, r.id))

    def extract_next_from_batch(self, source_id: int) -> Optional[Request]:
        """Забирает из буфера самую раннюю заявку источника."""
        requests = self.get_requests_by_source(source_id)
        if not requests:
            return None
        self.remove(requests[0])
        return requests[0]

    def remove(self, request: Request):
        # указатель при этом не двигается, его меняет только постановка
        self._slots[self.index_of(request)] = None
        self._size -= 1

    def index_of(self, request: Request) -> int:
        return self._slots.index(request)

    # дальше то, что нужно только для показа буфера на экране

    def get_slots(self) -> list:
        return list(self._slots)

    def get_markers(self) -> list:
        return [self._marker_index]

    def marker_for(self, source_id: int) -> int:
        # в общем буфере указатель один на все источники
        return self._marker_index

    def zone_of(self, index: int):
        return None

    def _find_free_slot_from_marker(self) -> int:
        for i in range(self._capacity):
            index = (self._marker_index + i) % self._capacity
            if self._slots[index] is None:
                return index
        return -1

    def _advance_marker(self):
        self._marker_index = (self._marker_index + 1) % self._capacity
