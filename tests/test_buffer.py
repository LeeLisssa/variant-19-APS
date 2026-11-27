import unittest

from smo.request import Request, RequestStatus
from smo.ring_buffer import RingBuffer
from smo.zoned_buffer import ZonedBuffer


def req(source, number, time=0.0):
    return Request(number, source, time)


class RingBufferTest(unittest.TestCase):

    def test_put_takes_free_place_and_moves_marker(self):
        buffer = RingBuffer(3)
        a = req(1, 1)
        self.assertIsNone(buffer.put(a))
        self.assertEqual(buffer.index_of(a), 0)
        self.assertEqual(buffer.marker_index, 1)
        self.assertEqual(buffer.size, 1)
        self.assertEqual(a.status, RequestStatus.WAITING)

    def test_example_from_manual(self):
        # пример из пособия: 10 мест, свободны места 3 и 7, указатель на месте 5
        buffer = RingBuffer(10)
        first = [req(1, i, i) for i in range(1, 11)]
        for r in first:
            buffer.put(r)
        for r in first[:4]:
            buffer.remove(r)
        second = [req(2, i, 10 + i) for i in range(1, 5)]
        for r in second:
            buffer.put(r)               # встают на места 1-4, указатель уходит на место 5
        buffer.remove(second[2])        # освобождаем место 3
        buffer.remove(first[6])         # и место 7
        self.assertEqual(buffer.marker_index, 4)

        a, b, c = req(3, 1, 20), req(3, 2, 21), req(3, 3, 22)
        buffer.put(a)
        self.assertEqual(buffer.index_of(a), 6)     # место 7
        self.assertEqual(buffer.marker_index, 7)
        buffer.put(b)
        self.assertEqual(buffer.index_of(b), 2)     # дошел до конца и вернулся к месту 3
        self.assertEqual(buffer.marker_index, 3)

        # свободных мест больше нет, выбивается заявка под указателем (место 4)
        knocked = buffer.put(c)
        self.assertIs(knocked, second[3])
        self.assertEqual(buffer.index_of(c), 3)
        self.assertEqual(buffer.marker_index, 4)
        self.assertEqual(buffer.size, 10)

    def test_full_buffer_knocks_out_request_under_marker(self):
        buffer = RingBuffer(3)
        a, b, c, d = req(1, 1), req(1, 2), req(2, 1), req(3, 1)
        for r in (a, b, c):
            buffer.put(r)
        self.assertTrue(buffer.is_full())
        self.assertEqual(buffer.marker_index, 0)    # указатель обошел кольцо
        self.assertIs(buffer.put(d), a)
        self.assertEqual(buffer.get_slots(), [d, b, c])
        self.assertEqual(buffer.marker_index, 1)

    def test_remove_does_not_move_marker(self):
        buffer = RingBuffer(3)
        a, b = req(1, 1), req(1, 2)
        buffer.put(a)
        buffer.put(b)
        buffer.remove(a)
        self.assertEqual(buffer.marker_index, 2)
        self.assertEqual(buffer.size, 1)
        # следующая заявка идет по кольцу дальше, а не на освободившееся место 1
        c = req(1, 3)
        buffer.put(c)
        self.assertEqual(buffer.index_of(c), 2)
        self.assertEqual(buffer.marker_index, 0)

    def test_batch_source_is_the_lowest_number(self):
        buffer = RingBuffer(4)
        self.assertIsNone(buffer.get_batch_source_id())
        for r in (req(3, 1), req(2, 1), req(3, 2)):
            buffer.put(r)
        self.assertEqual(buffer.get_batch_source_id(), 2)

    def test_extract_takes_the_oldest_request_of_source(self):
        buffer = RingBuffer(4)
        late, early, other = req(2, 2, 5.0), req(2, 1, 1.0), req(1, 1, 3.0)
        for r in (late, other, early):
            buffer.put(r)
        self.assertEqual(buffer.get_requests_by_source(2), [early, late])
        self.assertIs(buffer.extract_next_from_batch(2), early)
        self.assertIs(buffer.extract_next_from_batch(2), late)
        self.assertIsNone(buffer.extract_next_from_batch(2))
        self.assertEqual(buffer.size, 1)


class ZonedBufferTest(unittest.TestCase):

    def test_places_are_divided_between_sources(self):
        buffer = ZonedBuffer(7, [1, 2, 3])
        zones = [buffer.zone_of(i) for i in range(7)]
        self.assertEqual(zones, [1, 1, 1, 2, 2, 3, 3])

    def test_request_goes_only_to_its_zone(self):
        buffer = ZonedBuffer(4, [1, 2])
        a, b = req(2, 1), req(1, 1)
        buffer.put(a)
        buffer.put(b)
        self.assertEqual(buffer.index_of(a), 2)
        self.assertEqual(buffer.index_of(b), 0)
        self.assertEqual(buffer.get_markers(), [1, 3])
        self.assertEqual(buffer.get_batch_source_id(), 1)

    def test_request_knocks_out_only_its_own_source(self):
        buffer = ZonedBuffer(4, [1, 2])
        a, b, c = req(1, 1), req(1, 2), req(1, 3)
        buffer.put(a)
        buffer.put(b)
        # зона первого источника заполнена, зона второго пустая, но в нее заявка не идет
        self.assertIs(buffer.put(c), a)
        self.assertEqual(buffer.size, 2)
        self.assertEqual(buffer.get_slots(), [c, b, None, None])


if __name__ == "__main__":
    unittest.main()
