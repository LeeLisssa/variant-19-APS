MAX_REQUESTS = 500000


class Config:
    """Параметры моделируемой системы."""

    def __init__(self, sources=3, rates=0.12, devices=2, service_min=4.0, service_max=9.0,
                 buffer_size=4, zoned=False, requests=30, until_time=None, seed=None):
        # rates - интенсивности источников: одно число на всех или список по числу источников
        if isinstance(rates, (int, float)):
            rates = [rates]
        rates = list(rates)
        if len(rates) == 1:
            rates = rates * sources
        self.sources = sources
        self.rates = rates
        self.devices = devices
        self.service_min = service_min
        self.service_max = service_max
        self.buffer_size = buffer_size
        self.zoned = zoned              # зонный буфер вместо общего
        self.requests = requests        # сколько заявок генерируется до конца моделирования
        self.until_time = until_time    # время окончания моделирования, если задано
        self.seed = seed
        self.check()

    def check(self):
        if not 1 <= self.sources <= 50:
            raise ValueError("Число источников должно быть от 1 до 50")
        if len(self.rates) != self.sources:
            raise ValueError("Задайте одну интенсивность на всех или по одной на каждый источник")
        if not all(rate > 0 for rate in self.rates):
            raise ValueError("Интенсивность источника должна быть больше нуля")
        if not 1 <= self.devices <= 50:
            raise ValueError("Число приборов должно быть от 1 до 50")
        if not 0 <= self.service_min <= self.service_max or self.service_max == 0:
            raise ValueError("Время обслуживания: должно быть 0 <= a <= b и b > 0")
        if not 1 <= self.buffer_size <= 1000:
            raise ValueError("Число мест в буфере должно быть от 1 до 1000")
        if self.zoned and self.buffer_size < self.sources:
            raise ValueError("В зонном буфере мест должно быть не меньше, чем источников")
        if not 1 <= self.requests <= MAX_REQUESTS:
            raise ValueError(f"Число заявок должно быть от 1 до {MAX_REQUESTS}")
        if self.until_time is not None and not self.until_time > 0:
            raise ValueError("Время окончания моделирования должно быть больше нуля")

    @property
    def load(self) -> float:
        """Загрузка системы: сумма интенсивностей источников / сумма интенсивностей приборов."""
        mean_service = (self.service_min + self.service_max) / 2
        return sum(self.rates) * mean_service / self.devices

    def copy(self, **changes):
        """Те же параметры, в которых заменены указанные."""
        params = dict(vars(self))
        params.update(changes)
        return Config(**params)

    def __str__(self):
        if len(set(self.rates)) == 1:
            rates = f"{self.rates[0]:g}"
        else:
            rates = ", ".join(f"{rate:g}" for rate in self.rates)
        buffer = "мест в зонном буфере" if self.zoned else "мест в буфере"
        return (f"источников {self.sources} (интенсивность {rates}), "
                f"приборов {self.devices} (обслуживание от {self.service_min:g} до {self.service_max:g}), "
                f"{buffer} {self.buffer_size}, загрузка {self.load:.3f}")


def parse_rates(text):
    """Интенсивности из строки: "0.12" или "0.08; 0.1; 0.12"."""
    parts = str(text).replace(",", ".").replace(";", " ").split()
    try:
        return [float(part) for part in parts]
    except ValueError:
        raise ValueError("Интенсивности должны быть числами, несколько значений пишутся через ;")
