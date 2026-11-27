"""Модель СМО, вариант 19.

    python main.py              веб-интерфейс
    python main.py step         пошаговый режим в консоли
    python main.py auto         автоматический режим в консоли
    python main.py sweep ...    серия экспериментов
    python main.py decode       расшифровка варианта
"""
import argparse
import sys

import console
from smo import auto_mode
from smo.config import Config, parse_rates
from smo.simulation_controller import SimulationController
from web import server


def add_system_args(parser):
    parser.add_argument("--sources", type=int, default=3, help="число источников (по умолчанию 3)")
    parser.add_argument("--lam", default="0.12",
                        help='интенсивность источников: одно число на всех или несколько через ";" (0.12)')
    parser.add_argument("--devices", type=int, default=2, help="число приборов (2)")
    parser.add_argument("--a", type=float, default=4, help="время обслуживания, от (4)")
    parser.add_argument("--b", type=float, default=9, help="время обслуживания, до (9)")
    parser.add_argument("--buffer", type=int, default=4, help="мест в буфере (4)")
    parser.add_argument("--zoned", action="store_true", help="зонный буфер вместо общего")
    parser.add_argument("--seed", type=int, help="число для генератора случайных чисел, чтобы прогон повторялся")


def add_accuracy_args(parser):
    parser.add_argument("--n0", type=int, default=100, help="заявок в пробном прогоне (100)")
    parser.add_argument("--t", type=float, default=auto_mode.T_ALPHA, help="коэффициент t (1.643)")
    parser.add_argument("--delta", type=float, default=auto_mode.DELTA, help="относительная точность (0.1)")
    parser.add_argument("--max-n", type=int, default=200000, help="предел числа заявок (200000)")


def make_config(args, **extra):
    return Config(sources=args.sources, rates=parse_rates(args.lam), devices=args.devices,
                  service_min=args.a, service_max=args.b, buffer_size=args.buffer,
                  zoned=args.zoned, seed=args.seed, **extra)


def step_mode(args):
    config = make_config(args, requests=args.requests, until_time=args.until)
    sim = SimulationController(config, keep_journal=True)
    print("Пошаговый режим:", config)
    console.print_state(sim.snapshot())

    ask = args.steps is None and not args.all    # спрашивать после каждого шага
    done = 0
    while not sim.is_finished:
        if ask:
            try:
                answer = input("\nEnter - следующий шаг, a - до конца, q - выход: ").strip().lower()
            except EOFError:
                break
            if answer in ("q", "й"):
                break
            if answer in ("a", "ф"):
                ask = False
        elif not args.all and done == args.steps:
            break
        sim.process_next_event()
        done += 1
        console.print_state(sim.snapshot())

    if sim.is_finished:
        console.print_report(sim.statistics.build_automatic_report(), config.requests)


def auto(args):
    config = make_config(args)
    print("Автоматический режим:", config)
    result = auto_mode.auto_run(config, args.n0, args.t, args.delta, args.max_n)
    console.print_runs(result["runs"])
    print(result["message"])
    console.print_report(result["report"], result["n"])


def sweep(args):
    config = make_config(args)
    print("Серия экспериментов:", config)
    result = auto_mode.sweep(config, args.param, args.start, args.stop, args.step,
                             n0=args.n0, t=args.t, delta=args.delta, n_max=args.max_n)
    console.print_sweep(result)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")    # чтобы русский текст не портился при выводе в файл

    parser = argparse.ArgumentParser(description="Модель СМО, вариант 19. Без команды открывается веб-интерфейс.")
    parser.add_argument("--port", type=int, default=8019, help="порт веб-интерфейса (8019)")
    parser.add_argument("--no-browser", action="store_true", help="не открывать браузер")
    commands = parser.add_subparsers(dest="command")

    p = commands.add_parser("step", help="пошаговый режим в консоли")
    add_system_args(p)
    p.add_argument("--requests", type=int, default=30, help="число заявок (30)")
    p.add_argument("--until", type=float, help="время окончания моделирования, если нужно остановить источники по времени")
    p.add_argument("-n", "--steps", type=int, help="сделать столько шагов без остановок и выйти")
    p.add_argument("--all", action="store_true", help="пройти все шаги без остановок")

    p = commands.add_parser("auto", help="автоматический режим в консоли")
    add_system_args(p)
    add_accuracy_args(p)

    p = commands.add_parser("sweep", help="серия экспериментов: один параметр меняется, остальные нет")
    add_system_args(p)
    add_accuracy_args(p)
    p.add_argument("--param", required=True, choices=list(auto_mode.SWEEP_PARAMS),
                   help="какой параметр менять")
    p.add_argument("--from", dest="start", type=float, required=True, help="начальное значение")
    p.add_argument("--to", dest="stop", type=float, required=True, help="конечное значение")
    p.add_argument("--step", type=float, default=1, help="шаг (1)")

    commands.add_parser("decode", help="расшифровка варианта")

    args = parser.parse_args()
    try:
        if args.command == "step":
            step_mode(args)
        elif args.command == "auto":
            auto(args)
        elif args.command == "sweep":
            sweep(args)
        elif args.command == "decode":
            console.print_decode()
        else:
            server.run(args.port, not args.no_browser)
    except ValueError as error:
        print("Ошибка:", error)
        sys.exit(1)
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
