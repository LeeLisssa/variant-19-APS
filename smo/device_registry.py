from typing import Optional

from .service_device import ServiceDevice


class DeviceRegistry:
    """Все приборы системы."""

    def __init__(self, devices):
        self._devices = list(devices)

    def find_first_free_device(self) -> Optional[ServiceDevice]:
        # Д2П1: приоритет по номеру прибора, перебор каждый раз начинается с первого
        for device in self._devices:
            if device.is_free():
                return device
        return None

    def get_free_devices(self) -> list:
        return [device for device in self._devices if device.is_free()]

    def get_devices(self) -> list:
        return list(self._devices)
