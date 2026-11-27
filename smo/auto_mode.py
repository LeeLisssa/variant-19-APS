"""Автоматический режим: подбор числа заявок и серия экспериментов."""
import math
import random

from .config import MAX_REQUESTS
from .simulation_controller import SimulationController

T_ALPHA = 1.643     # для доверительной вероятности 0.9
DELTA = 0.1         # относительная точность 10%
MAX_RUNS = 30

SWEEP_PARAMS = {
    "devices": "Число приборов",
    "buffer_size": "Мест в буфере",
    "sources": "Число источников",
    "rate": "Интенсивность источников",
    "service_max": "Время обслуживания, до",
}


def requests_needed(p, t=T_ALPHA, delta=DELTA):
    """Сколько заявок нужно для заданной точности: N = t^2 * (1 - p) / (p * delta^2)."""
    return math.ceil(t * t * (1 - p) / (p * delta * delta))


def run_model(config, requests, rng):
    """Один прогон на заданное число заявок. Возвращает собранную статистику."""
    sim = SimulationController(config.copy(requests=requests, until_time=None), rng)
    sim.run()
    return sim.statistics


def auto_run(config, n0=100, t=T_ALPHA, delta=DELTA, n_max=200000):
    """Автоматический режим.

    Сначала пробный прогон на n0 заявок, по нему оценивается вероятность отказа p.
    По формуле считается нужное число заявок и делается новый прогон. Так повторяется,
    пока p в двух соседних прогонах не будет отличаться меньше чем на delta.
    """
    if not 1 <= n0 <= n_max <= MAX_REQUESTS:
        raise ValueError(f"Нужно 1 <= пробный прогон <= предел <= {MAX_REQUESTS}")
    if not 0 < delta < 1 or not t > 0:
        raise ValueError("Точность должна быть между 0 и 1, коэффициент t больше нуля")

    rng = random.Random(config.seed)
    n = n0
    stats = run_model(config, n, rng)
    p = stats.refusal_probability()
    runs = [{"n": n, "p": p, "diff": None}]
    ok = False
    message = f"Точность не достигнута за {MAX_RUNS} прогонов"

    while len(runs) < MAX_RUNS:
        if p == 0 and n == n_max:
            ok = True
            message = f"Отказов нет даже при N = {n}, формула для N не применяется"
            break
        if p > 0:
            n_new = requests_needed(p, t, delta)
        else:
            n_new = n * 10      # отказов не было, формула не работает, берем в 10 раз больше заявок
        n_new = min(max(n_new, n0), n_max)

        stats = run_model(config, n_new, rng)
        p_new = stats.refusal_probability()
        diff = abs(p - p_new) / p if p > 0 else None
        runs.append({"n": n_new, "p": p_new, "diff": diff})

        at_limit = n == n_max and n_new == n_max
        n, p = n_new, p_new
        if diff is not None and diff < delta:
            ok = True
            message = (f"Точность достигнута: вероятность отказа в двух последних прогонах "
                       f"отличается на {diff:.1%}")
            break
        if at_limit:
            message = f"Достигнут предел N = {n_max}, точность не достигнута"
            break

    # для таблицы прогонов: сколько заявок дает формула при полученном p
    for row in runs:
        row["n_formula"] = requests_needed(row["p"], t, delta) if row["p"] > 0 else None
    return {
        "runs": runs,
        "ok": ok,
        "message": message,
        "n": n,
        "load": config.load,
        "report": stats.build_automatic_report(),
    }


def sweep(config, name, start, stop, step, **accuracy):
    """Серия экспериментов: параметр name меняется от start до stop с шагом step,
    для каждого значения выполняется автоматический режим."""
    if name not in SWEEP_PARAMS:
        raise ValueError("Выберите параметр серии")
    if step <= 0 or stop < start:
        raise ValueError("Серия: начало должно быть не больше конца, шаг больше нуля")
    count = int((stop - start) / step + 1e-9) + 1
    if count > 50:
        raise ValueError("В серии больше 50 точек, увеличьте шаг")
    if name == "sources" and len(set(config.rates)) > 1:
        raise ValueError("Для серии по числу источников задайте одну общую интенсивность")

    rows = []
    for i in range(count):
        value = round(start + i * step, 6)
        if name == "rate":
            point = config.copy(rates=value)
        elif name == "service_max":
            point = config.copy(service_max=value)
        else:
            if value != int(value):
                raise ValueError("Для этого параметра значения должны быть целыми")
            if name == "sources":
                point = config.copy(sources=int(value), rates=config.rates[0])
            else:
                point = config.copy(**{name: int(value)})
        result = auto_run(point, **accuracy)
        total = result["report"]["total"]
        rows.append({
            "value": value,
            "load": point.load,
            "n": result["n"],
            "ok": result["ok"],
            "p_refusal": total["p_refusal"],
            "t_system": total["t_system"],
            "t_wait": total["t_wait"],
            "t_service": total["t_service"],
            "usage": result["report"]["usage"],
        })
    return {"title": SWEEP_PARAMS[name], "rows": rows}
