from .ring_buffer import RingBuffer


class ZonedBuffer:
    """Зонный буфер: у каждого источника своя зона, в чужую зону заявка не попадает.

    Зона - это обычный RingBuffer со своим указателем, так что Д1ОЗ1 и Д1ОО1 внутри
    зоны работают так же, как в общем буфере. Методы те же, что у RingBuffer, поэтому
    диспетчерам все равно, с каким буфером работать.
    """

    def __init__(self, capacity: int, source_ids):
        # места делятся между источниками поровну, остаток достается первым источникам
        source_ids = list(source_ids)
        base, extra = divmod(capacity, len(source_ids))
        self._capacity = capacity
        self._zones = {}
        self._starts = {}       # с какого места начинается зона источника
        start = 0
        for n, source_id in enumerate(source_ids):
            size = base + 1 if n < extra else base
            self._zones[source_id] = RingBuffer(size)
            self._starts[source_id] = start
            start += size

    @property
    def capacity(self):
        return self._capacity

    @property
    def size(self):
        return sum(zone.size for zone in self._zones.values())

    def is_empty(self) -> bool:
        return self.size == 0

    def is_full(self) -> bool:
        return self.size == self._capacity

    def put(self, request):
        return self._zones[request.source_id].put(request)

    def get_batch_source_id(self):
        for source_id, zone in self._zones.items():     # зоны идут по возрастанию номера источника
            if not zone.is_empty():
                return source_id
        return None

    def get_requests_by_source(self, source_id: int) -> list:
        return self._zones[source_id].get_requests_by_source(source_id)

    def extract_next_from_batch(self, source_id: int):
        return self._zones[source_id].extract_next_from_batch(source_id)

    def remove(self, request):
        self._zones[request.source_id].remove(request)

    def index_of(self, request) -> int:
        source_id = request.source_id
        return self._starts[source_id] + self._zones[source_id].index_of(request)

    def get_slots(self) -> list:
        slots = []
        for zone in self._zones.values():
            slots += zone.get_slots()
        return slots

    def get_markers(self) -> list:
        return [self.marker_for(source_id) for source_id in self._zones]

    def marker_for(self, source_id: int) -> int:
        return self._starts[source_id] + self._zones[source_id].marker_index

    def zone_of(self, index: int):
        for source_id, zone in self._zones.items():
            start = self._starts[source_id]
            if start <= index < start + zone.capacity:
                return source_id
        return None
