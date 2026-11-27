"""Вывод в консоль: состояние системы по шагам и итоговые таблицы."""

VARIANT = "ИБ ИЗ1 ПЗ2 Д1ОЗ1 Д1ОО1 Д2П1 Д2Б5 ОР1 ОД1"

DECODE = [
    ("ИБ", "бесконечный источник: после каждой заявки сразу назначает время следующей"),
    ("ИЗ1", "пуассоновский поток заявок, интервалы между заявками экспоненциальные"),
    ("ПЗ2", "время обслуживания распределено равномерно на отрезке [a, b]"),
    ("Д1ОЗ1", "запись в буфер по кольцу: свободное место ищется начиная с указателя"),
    ("Д1ОО1", "отказ под указателем: если мест нет, выбивается заявка, на которой стоит указатель"),
    ("Д2П1", "выбор прибора по номеру: перебор всегда начинается с первого прибора"),
    ("Д2Б5", "выбор заявок пакетами, приоритет по номеру источника"),
    ("ОР1", "результаты автоматического режима в виде сводной таблицы"),
    ("ОД1", "пошаговый режим: календарь событий, буфер, текущее состояние"),
]


def num(x, digits=4):
    return "-" if x is None else f"{x:.{digits}f}"


def print_table(headers, rows):
    rows = [["-" if cell is None else str(cell) for cell in row] for row in rows]
    widths = [len(header) for header in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))
    # столбец без заголовка (для пометок) не подчеркивается
    underline = ["-" * width if header else "" for header, width in zip(headers, widths)]
    lines = [headers, underline] + rows
    for line in lines:
        print("  ".join(cell.ljust(width) for cell, width in zip(line, widths)).rstrip())


def print_decode():
    print("Вариант 19:", VARIANT)
    print()
    for code, meaning in DECODE:
        print(f"{code:<6} {meaning}")


def print_state(state):
    """Состояние системы после шага: события, календарь, буфер, приборы, источники."""
    print()
    print("=" * 72)
    print(f"Шаг {state['step']}, время {num(state['time'])}. {state['event']}")
    print("=" * 72)
    for event in state["events"]:
        print("  " + event["text"])

    print()
    print("Календарь событий")
    print_table(
        ["Событие", "Время", "Признак", "Число заявок", "Число отказов", ""],
        [[row["name"], num(row["time"]), row["state"], row["requests"], row["rejected"],
          "<- ближайшее" if row["next"] else ""] for row in state["calendar"]])

    zoned = state["buffer"][0]["zone"] is not None
    headers = ["Место", "Время", "Источник", "Заявка", ""]
    rows = []
    for slot in state["buffer"]:
        marks = []
        if slot["marker"]:
            marks.append("<- указатель")
        if slot["batch"]:
            marks.append("в пакете")
        source = f"И{slot['source']}" if slot["source"] else None
        row = [slot["place"], num(slot["time"]), source, slot["request"], ", ".join(marks)]
        if zoned:
            row.insert(1, f"И{slot['zone']}")
        rows.append(row)
    if zoned:
        headers.insert(1, "Зона")
    total = state["total"]
    print()
    print(f"Буфер (занято {total['in_buffer']} из {len(state['buffer'])})")
    print_table(headers, rows)

    print()
    print("Приборы")
    print_table(
        ["Прибор", "Состояние", "Заявка", "Начало", "Освободится", "Обслужено", "Kисп"],
        [[f"П{d['id']}", "занят" if d["request"] else "свободен", d["request"], num(d["start"]),
          num(d["end"]), d["completed"], num(d["usage"])] for d in state["devices"]])

    print()
    print("Источники")
    print_table(
        ["Источник", "Интенсивность", "Заявок", "Отказов", "% отказа", "Обслужено"],
        [[f"И{s['id']}", f"{s['rate']:g}", s["generated"], s["rejected"],
          f"{s['p_refusal']:.2%}", s["completed"]] for s in state["sources"]])

    places = ", ".join(str(place) for place in state["markers"])
    if state["batch"]:
        batch = f"источник И{state['batch']['source']}, в буфере: " + ", ".join(state["batch"]["requests"])
    else:
        batch = "нет"
    marker = "Указатели зон: места" if zoned else "Указатель буфера: место"
    print()
    print(f"{marker} {places}. Активный пакет: {batch}.")
    print(f"Всего: сгенерировано {total['generated']}, отказов {total['rejected']} "
          f"({total['p_refusal']:.2%}), обслужено {total['completed']}, "
          f"на приборах {total['in_service']}.")
    if state["finished"]:
        print("Моделирование закончено.")


def print_report(report, requests):
    """Сводные таблицы результатов (ОР1)."""
    rows = []
    for row in report["sources"] + [report["total"]]:
        name = f"И{row['source']}" if row["source"] else "Всего"
        rows.append([name, row["generated"], num(row["p_refusal"]), num(row["t_system"]),
                     num(row["t_wait"]), num(row["t_service"]), num(row["d_wait"]),
                     num(row["d_service"])])
    print()
    print(f"Таблица 1. Характеристики источников (заявок: {requests})")
    print_table(["Источник", "Заявок", "Pотк", "Tпреб", "TБП", "Tобсл", "ДБП", "Добсл"], rows)

    print()
    print("Таблица 2. Характеристики приборов")
    print_table(
        ["Прибор", "Kисп", "Обслужено заявок"],
        [[f"П{d['id']}", num(d["usage"]), d["completed"]] for d in report["devices"]])
    print()
    print(f"Общее время реализации: {num(report['time'])}")


def print_runs(runs):
    """Как подбиралось число заявок в автоматическом режиме."""
    rows = []
    for i, run in enumerate(runs):
        diff = "-" if run["diff"] is None else f"{run['diff']:.1%}"
        rows.append([i + 1, run["n"], num(run["p"]), diff, run["n_formula"]])
    print()
    print("Подбор числа заявок")
    print_table(["Прогон", "Заявок", "Pотк", "Отличие", "N по формуле"], rows)


def print_sweep(result):
    rows = []
    for row in result["rows"]:
        rows.append([f"{row['value']:g}", num(row["load"], 3), row["n"], num(row["p_refusal"]),
                     num(row["t_system"]), num(row["t_wait"]), num(row["t_service"]),
                     num(row["usage"])])
    print()
    print_table([result["title"], "Загрузка", "Заявок", "Pотк", "Tпреб", "TБП", "Tобсл", "Kисп"], rows)
