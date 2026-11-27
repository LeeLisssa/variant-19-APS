import unittest

from smo.admission_dispatcher import AdmissionDispatcher
from smo.device_registry import DeviceRegistry
from smo.request import Request, RequestStatus
from smo.ring_buffer import RingBuffer
from smo.selection_dispatcher import SelectionDispatcher
from smo.service_device import ServiceDevice
from smo.statistics import Statistics


class FixedService:
    """Вместо генератора случайных чисел: время обслуживания всегда 5."""

    def uniform(self, a, b):
        return 5.0


class DispatchersTest(unittest.TestCase):

    def build(self, buffer_size=5, devices=1):
        self.buffer = RingBuffer(buffer_size)
        self.stats = Statistics([1, 2, 3], range(1, devices + 1))
        self.devices = [ServiceDevice(j, 1, 9, FixedService()) for j in range(1, devices + 1)]
        registry = DeviceRegistry(self.devices)
        self.admission = AdmissionDispatcher(self.buffer, self.stats)
        self.selection = SelectionDispatcher(self.buffer, registry, self.stats)
        self.time = 0.0

    def arrive(self, source, number):
        # заявка приходит и ставится в буфер, диспетчер выбора пока не вызывается
        self.time += 1
        request = Request(number, source, self.time)
        self.admission.on_request_generated(request)
        return request

    def free(self, device):
        self.time += 1
        self.selection.on_device_freed(device, self.time)

    def test_knocked_out_request_is_rejected(self):
        self.build(buffer_size=2)
        first = self.arrive(1, 1)
        self.arrive(2, 1)
        third = self.arrive(3, 1)
        self.assertEqual(first.status, RequestStatus.REJECTED)
        self.assertEqual(first.waiting_time(), third.arrival_time - first.arrival_time)
        self.assertEqual(self.stats.rejected_count(1), 1)
        self.assertEqual(self.buffer.size, 2)

    def test_nothing_happens_while_devices_are_busy(self):
        self.build()
        device = self.devices[0]
        self.arrive(1, 1)
        self.selection.dispatch_batch(self.time)
        waiting = self.arrive(2, 1)
        self.selection.dispatch_batch(self.time)
        self.assertEqual(waiting.status, RequestStatus.WAITING)
        self.assertIsNone(self.selection.active_batch_source_id)
        self.assertEqual(device.current_request.label, "1.1")

    def test_batch_is_taken_from_highest_priority_source(self):
        self.build()
        self.arrive(3, 1)
        early = self.arrive(2, 1)
        late = self.arrive(2, 2)
        self.selection.dispatch_batch(self.time)
        self.assertIs(self.devices[0].current_request, early)
        self.assertEqual(self.selection.active_batch_source_id, 2)
        self.assertEqual(self.selection.get_active_batch(), [late])

    def test_batch_is_held_when_higher_priority_request_arrives(self):
        self.build()
        device = self.devices[0]
        self.arrive(2, 1)
        rest = self.arrive(2, 2)
        self.selection.dispatch_batch(self.time)
        urgent = self.arrive(1, 1)
        self.free(device)
        self.assertIs(device.current_request, rest)     # пакет второго источника еще не закончился
        self.assertIsNone(self.selection.active_batch_source_id)
        self.free(device)
        self.assertIs(device.current_request, urgent)

    def test_batch_is_not_extended(self):
        self.build()
        device = self.devices[0]
        self.arrive(2, 1)
        r22 = self.arrive(2, 2)
        self.selection.dispatch_batch(self.time)        # пакет: 2.1 и 2.2
        r23 = self.arrive(2, 3)                         # пришла позже, в пакет не входит
        r11 = self.arrive(1, 1)
        self.free(device)
        self.assertIs(device.current_request, r22)
        self.free(device)
        self.assertIs(device.current_request, r11)      # новый пакет у первого источника
        self.free(device)
        self.assertIs(device.current_request, r23)

    def test_batch_ends_if_its_request_was_knocked_out(self):
        self.build(buffer_size=2)
        self.arrive(2, 1)
        r22 = self.arrive(2, 2)
        self.selection.dispatch_batch(self.time)        # 2.1 на приборе, в пакете осталась 2.2
        self.arrive(3, 1)
        self.arrive(3, 2)                               # буфер полон, выбивает 2.2
        self.assertEqual(r22.status, RequestStatus.REJECTED)
        self.selection.dispatch_batch(self.time)
        self.assertIsNone(self.selection.active_batch_source_id)

    def test_device_with_lowest_number_is_chosen(self):
        self.build(devices=3)
        first = self.arrive(1, 1)
        second = self.arrive(1, 2)
        self.selection.dispatch_batch(self.time)
        self.assertIs(self.devices[0].current_request, first)
        self.assertIs(self.devices[1].current_request, second)
        self.assertTrue(self.devices[2].is_free())
        # освободился первый прибор: следующая заявка идет снова на него, а не на третий
        third = self.arrive(2, 1)
        self.free(self.devices[0])
        self.assertIs(self.devices[0].current_request, third)

    def test_completed_request_gets_into_statistics(self):
        self.build()
        device = self.devices[0]
        request = self.arrive(1, 1)
        self.selection.dispatch_batch(self.time)
        self.selection.on_device_freed(device, self.time + 5)
        self.assertEqual(request.status, RequestStatus.COMPLETED)
        self.assertEqual(self.stats.completed_count(1), 1)
        self.assertEqual(self.stats.mean_service_time(1), 5.0)
        self.assertTrue(device.is_free())


if __name__ == "__main__":
    unittest.main()
