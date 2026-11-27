"""Веб-интерфейс: сервер отдает страницу и считает модель по ее запросам."""
import json
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from smo import auto_mode
from smo.config import Config, parse_rates
from smo.simulation_controller import SimulationController

FOLDER = Path(__file__).parent
FILES = {
    "/": ("index.html", "text/html"),
    "/style.css": ("style.css", "text/css"),
    "/app.js": ("app.js", "application/javascript"),
}
NAMES = {
    "sources": "Источников", "devices": "Приборов", "service_min": "Обслуживание от",
    "service_max": "Обслуживание до", "buffer_size": "Мест в буфере", "seed": "Seed",
    "requests": "Число заявок", "n0": "Пробный прогон", "t": "Коэффициент t",
    "delta": "Точность", "n_max": "Предел числа заявок",
    "start": "от", "stop": "до", "step": "шаг",
}

# Последний пошаговый прогон. Чтобы показать шаг назад, модель прогоняется заново
# с тем же seed до нужного шага, результат получается тот же самый.
last_params = None
last_sim = None


def number(data, key, kind=float):
    try:
        return kind(data[key])
    except (KeyError, TypeError, ValueError):
        raise ValueError(f'Проверьте поле "{NAMES[key]}"')


def read_config(data, **extra):
    seed = None
    if data.get("seed") not in (None, ""):
        seed = number(data, "seed", int)
    return Config(
        sources=number(data, "sources", int),
        rates=parse_rates(data.get("rates", "")),
        devices=number(data, "devices", int),
        service_min=number(data, "service_min"),
        service_max=number(data, "service_max"),
        buffer_size=number(data, "buffer_size", int),
        zoned=bool(data.get("zoned")),
        seed=seed,
        **extra)


def read_accuracy(data):
    return {"n0": number(data, "n0", int), "t": number(data, "t"),
            "delta": number(data, "delta"), "n_max": number(data, "n_max", int)}


def api_step(data):
    """Состояние системы после шага с номером data["step"] ("end" - после последнего шага)."""
    global last_params, last_sim
    step = data.pop("step", 0)
    if last_sim is None or data != last_params or (step != "end" and step < last_sim.step):
        config = read_config(data, requests=number(data, "requests", int))
        if config.seed is None:
            raise ValueError("Для пошагового режима нужен seed")
        last_sim = SimulationController(config, keep_journal=True)
        last_params = data
    while not last_sim.is_finished and (step == "end" or last_sim.step < step):
        last_sim.process_next_event()
    state = last_sim.snapshot()
    state["log"] = last_sim.statistics.journal_tail(300)
    return state


def api_auto(data):
    return auto_mode.auto_run(read_config(data), **read_accuracy(data))


def api_sweep(data):
    return auto_mode.sweep(read_config(data), data.get("name"), number(data, "start"),
                           number(data, "stop"), number(data, "step"), **read_accuracy(data))


API = {"/api/step": api_step, "/api/auto": api_auto, "/api/sweep": api_sweep}


class Handler(BaseHTTPRequestHandler):

    def do_GET(self):
        if self.path not in FILES:
            self.send_error(404)
            return
        name, content_type = FILES[self.path]
        self.reply(200, content_type + "; charset=utf-8", (FOLDER / name).read_bytes())

    def do_POST(self):
        if self.path not in API:
            self.send_error(404)
            return
        length = int(self.headers.get("Content-Length", 0))
        try:
            result = API[self.path](json.loads(self.rfile.read(length)))
            self.reply(200, "application/json", json.dumps(result).encode())
        except ValueError as error:
            # неверные параметры: страница покажет текст ошибки
            self.reply(400, "application/json", json.dumps({"error": str(error)}).encode())

    def reply(self, code, content_type, body):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass    # не печатать каждый запрос в консоль


def run(port=8019, open_browser=True):
    try:
        httpd = HTTPServer(("127.0.0.1", port), Handler)
    except OSError:
        print(f"Порт {port} занят. Запустите с другим портом: python main.py --port {port + 1}")
        return
    url = f"http://127.0.0.1:{port}/"
    print("Страница модели:", url)
    print("Чтобы остановить программу, нажмите Ctrl+C")
    if open_browser:
        webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("Программа остановлена")
