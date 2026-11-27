// Страница сама ничего не считает: параметры уходят на сервер,
// обратно приходит готовое состояние модели, которое остается показать.

function $(id) {
  return document.getElementById(id);
}

function fmt(x, digits = 4) {
  return x === null ? "-" : x.toFixed(digits);
}

function pct(x) {
  return (x * 100).toFixed(2) + "%";
}

async function post(url, data) {
  let response;
  try {
    response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    });
  } catch (e) {
    throw new Error("Нет связи с программой. Проверьте, что она запущена.");
  }
  const result = await response.json();
  if (!response.ok) {
    throw new Error(result.error);
  }
  return result;
}

function params() {
  return {
    sources: $("sources").value,
    rates: $("rates").value,
    devices: $("devices").value,
    service_min: $("service_min").value,
    service_max: $("service_max").value,
    buffer_size: $("buffer_size").value,
    zoned: $("zoned").checked,
    seed: $("seed").value,
  };
}

function accuracy() {
  return {
    n0: $("n0").value,
    t: $("t").value,
    delta: $("delta").value,
    n_max: $("n_max").value,
  };
}

// Загрузка системы считается прямо на странице, чтобы ее было видно сразу при вводе.
function showLoad() {
  const n = Number($("sources").value);
  const rates = $("rates").value.replace(/,/g, ".").split(/[;\s]+/).filter(x => x !== "").map(Number);
  const total = rates.length === 1 ? rates[0] * n : rates.reduce((a, b) => a + b, 0);
  const service = (Number($("service_min").value) + Number($("service_max").value)) / 2;
  const load = total * service / Number($("devices").value);
  $("load").textContent = isFinite(load) && load > 0 ? "Загрузка системы ρ = " + load.toFixed(3) : "";
}

// Таблица результатов: первый столбец текстом, остальные числа прижаты вправо.
function resultTable(headers, rows, rowClass) {
  let html = "<table><tr>";
  headers.forEach((h, i) => {
    html += `<th class="${i ? "num" : ""}">${h}</th>`;
  });
  html += "</tr>";
  rows.forEach((row, n) => {
    html += `<tr class="${rowClass ? rowClass(n) : ""}">`;
    row.forEach((cell, i) => {
      html += `<td class="${i ? "num" : ""}">${cell}</td>`;
    });
    html += "</tr>";
  });
  return html + "</table>";
}

// Для долгих расчетов: кнопка блокируется, пока не придет ответ.
async function withButton(button, action) {
  $("error").textContent = "";
  const text = button.textContent;
  button.disabled = true;
  button.textContent = "Считаю...";
  try {
    await action();
  } catch (e) {
    $("error").textContent = e.message;
  }
  button.disabled = false;
  button.textContent = text;
}


// ---------- пошаговый режим ----------

let run = null;     // параметры текущего прогона, запоминаются при нажатии "Старт"
let state = null;   // последнее полученное состояние модели

async function start() {
  run = params();
  run.requests = $("requests").value;
  if (run.seed === "") {
    run.seed = Math.floor(Math.random() * 100000) + 1;
  }
  state = null;
  await go(0);
}

// Показывает состояние после шага step. Назад тоже можно: сервер прогонит модель заново.
async function go(step) {
  $("error").textContent = "";
  try {
    state = await post("/api/step", { ...run, step: step });
    showState();
  } catch (e) {
    $("error").textContent = e.message;
  }
  $("back").disabled = !state || state.step === 0;
  $("next").disabled = $("next10").disabled = $("end").disabled = !state || state.finished;
}

function showState() {
  const s = state;
  const t = s.total;
  $("step-hint").hidden = true;
  $("step-view").hidden = false;

  $("status").innerHTML = `Шаг <b>${s.step}</b>, время <b>${fmt(s.time)}</b>. ${s.event}.` +
    (s.finished ? " Моделирование закончено." : "");
  $("summary").textContent =
    `Сгенерировано ${t.generated} из ${s.requests}, отказов ${t.rejected} (${pct(t.p_refusal)}), ` +
    `обслужено ${t.completed}, на приборах ${t.in_service}. Seed ${s.seed}.`;

  $("calendar").innerHTML =
    `<tr><th>Событие</th><th class="num">Время</th><th>Признак</th>
     <th class="num">Число заявок</th><th class="num">Число отказов</th></tr>` +
    s.calendar.map(row => `
      <tr class="${row.next ? "next" : ""}">
        <td>${row.name}</td>
        <td class="num">${fmt(row.time)}</td>
        <td>${row.state}</td>
        <td class="num">${row.requests}</td>
        <td class="num">${row.rejected === null ? "-" : row.rejected}</td>
      </tr>`).join("");

  $("sources-table").innerHTML =
    `<tr><th>Источник</th><th class="num">λ</th><th class="num">Заявок</th>
     <th class="num">Отказов</th><th class="num">% отказа</th><th class="num">Обслужено</th></tr>` +
    s.sources.map(row => `
      <tr>
        <td>И${row.id}</td>
        <td class="num">${row.rate}</td>
        <td class="num">${row.generated}</td>
        <td class="num">${row.rejected}</td>
        <td class="num">${pct(row.p_refusal)}</td>
        <td class="num">${row.completed}</td>
      </tr>`).join("") + `
      <tr class="total">
        <td>Всего</td>
        <td></td>
        <td class="num">${t.generated}</td>
        <td class="num">${t.rejected}</td>
        <td class="num">${pct(t.p_refusal)}</td>
        <td class="num">${t.completed}</td>
      </tr>`;

  showBuffer();

  $("devices-table").innerHTML =
    `<tr><th>Прибор</th><th>Заявка</th><th class="num">Начало</th>
     <th class="num">Освободится</th><th class="num">Обслужено</th><th class="num">Kисп</th></tr>` +
    s.devices.map(d => `
      <tr>
        <td>П${d.id}</td>
        <td>${d.request || "свободен"}</td>
        <td class="num">${fmt(d.start)}</td>
        <td class="num">${fmt(d.end)}</td>
        <td class="num">${d.completed}</td>
        <td class="num">${fmt(d.usage)}</td>
      </tr>`).join("");

  // журнал: последние шаги сверху, внутри шага события идут по порядку,
  // события текущего шага подсвечены
  const steps = [...new Set(s.log.map(row => row.step))].reverse();
  const log = steps.flatMap(step => s.log.filter(row => row.step === step));
  $("log").innerHTML =
    `<tr><th class="num">Шаг</th><th class="num">Время</th><th>Событие</th><th>Заявка</th><th>Что произошло</th></tr>` +
    log.map(row => `
      <tr class="${row.step === s.step ? "now" : ""} ${row.event === "выбивание из буфера" ? "reject" : ""}">
        <td class="num">${row.step}</td>
        <td class="num">${fmt(row.time)}</td>
        <td>${row.event}</td>
        <td>${row.request}</td>
        <td>${row.text}</td>
      </tr>`).join("");
}

function showBuffer() {
  const s = state;
  const zoned = s.buffer[0].zone !== null;
  $("buffer-title").textContent =
    `Буфер${zoned ? " (зонный)" : ""}: занято ${s.total.in_buffer} из ${s.buffer.length}`;

  $("cells").innerHTML = s.buffer.map((slot, i) => {
    let cls = "cell";
    if (!slot.request) cls += " free";
    if (slot.batch) cls += " batch";
    if (slot.marker) cls += " marker";
    if (zoned && i > 0 && slot.zone !== s.buffer[i - 1].zone) cls += " zone-start";
    const zone = zoned ? ", И" + slot.zone : "";
    return `<div class="${cls}"><small>место ${slot.place}${zone}</small><b>${slot.request || ""}</b></div>`;
  }).join("");

  $("buffer").innerHTML =
    `<tr><th class="num">Место</th>${zoned ? "<th>Зона</th>" : ""}<th class="num">Время</th>
     <th>Источник</th><th>Заявка</th><th></th></tr>` +
    s.buffer.map(slot => {
      const marks = [];
      if (slot.marker) marks.push("указатель");
      if (slot.batch) marks.push("в пакете");
      return `
        <tr class="${slot.batch ? "batch" : ""}">
          <td class="num">${slot.place}</td>
          ${zoned ? "<td>И" + slot.zone + "</td>" : ""}
          <td class="num">${fmt(slot.time)}</td>
          <td>${slot.source ? "И" + slot.source : "-"}</td>
          <td>${slot.request || "-"}</td>
          <td>${marks.join(", ")}</td>
        </tr>`;
    }).join("");

  const batch = s.batch
    ? `источник И${s.batch.source}, в буфере остались ${s.batch.requests.join(", ")}`
    : "нет";
  const marker = zoned ? "Указатели зон: места " : "Указатель буфера: место ";
  $("pointers").textContent = `${marker}${s.markers.join(", ")}. Активный пакет: ${batch}.`;
}


// ---------- автоматический режим ----------

async function runAuto() {
  const r = await post("/api/auto", { ...params(), ...accuracy() });
  const report = r.report;

  const sources = report.sources.concat([report.total]).map(row => [
    row.source ? "И" + row.source : "Всего",
    row.generated,
    fmt(row.p_refusal),
    fmt(row.t_system),
    fmt(row.t_wait),
    fmt(row.t_service),
    fmt(row.d_wait),
    fmt(row.d_service),
  ]);
  const devices = report.devices.map(d => ["П" + d.id, fmt(d.usage), d.completed]);
  const runs = r.runs.map((row, i) => [
    i + 1,
    row.n,
    fmt(row.p),
    row.diff === null ? "-" : (row.diff * 100).toFixed(1) + "%",
    row.n_formula === null ? "-" : row.n_formula,
  ]);

  $("auto-result").innerHTML = `
    <p class="${r.ok ? "ok" : "warn"}">${r.message}.</p>
    <p>Заявок в последнем прогоне: <b>${r.n}</b>. Загрузка системы: <b>${r.load.toFixed(3)}</b>.
       Общее время реализации: <b>${fmt(report.time, 2)}</b>.</p>
    <div class="box">
      <h3>Таблица 1. Характеристики источников</h3>
      ${resultTable(["№ источника", "Количество заявок", "Pотк", "Tпреб", "TБП", "Tобсл", "ДБП", "Добсл"],
                    sources, n => (n === sources.length - 1 ? "total" : ""))}
    </div>
    <div class="box">
      <h3>Таблица 2. Характеристики приборов</h3>
      ${resultTable(["№ прибора", "Коэффициент использования", "Обслужено заявок"], devices)}
    </div>
    <div class="box">
      <h3>Подбор числа заявок</h3>
      ${resultTable(["Прогон", "Заявок", "Pотк", "Отличие от прошлого прогона", "N по формуле"], runs)}
    </div>`;
}


// ---------- серия экспериментов ----------

// с какими значениями по умолчанию предлагать серию для каждого параметра
const sweepRanges = {
  devices: [1, 6, 1],
  buffer_size: [2, 12, 2],
  sources: [1, 6, 1],
  rate: [0.06, 0.2, 0.02],
  service_max: [6, 12, 1],
};

function showSweepRange() {
  const [from, to, step] = sweepRanges[$("sweep-name").value];
  $("sweep-from").value = from;
  $("sweep-to").value = to;
  $("sweep-step").value = step;
}

async function runSweep() {
  const r = await post("/api/sweep", {
    ...params(),
    ...accuracy(),
    name: $("sweep-name").value,
    start: $("sweep-from").value,
    stop: $("sweep-to").value,
    step: $("sweep-step").value,
  });
  // подходящий вариант: отказов не больше 10%, приборы загружены не меньше чем на 90%
  const good = r.rows.map(row => row.p_refusal <= 0.1 && row.usage >= 0.9);
  const rows = r.rows.map(row => [
    row.value,
    row.load.toFixed(3),
    row.n,
    fmt(row.p_refusal),
    fmt(row.t_system),
    fmt(row.t_wait),
    fmt(row.t_service),
    fmt(row.usage),
  ]);
  const count = good.filter(x => x).length;
  $("sweep-result").innerHTML = `
    <div class="box">
      ${resultTable([r.title, "Загрузка", "Заявок", "Pотк", "Tпреб", "TБП", "Tобсл", "Kисп"],
                    rows, n => (good[n] ? "good" : ""))}
    </div>
    <p>${count ? "Подходящих вариантов: " + count + "." : "В этом диапазоне подходящих вариантов нет."}</p>`;
}


// ---------- кнопки и вкладки ----------

$("start").onclick = start;
$("next").onclick = () => go(state.step + 1);
$("next10").onclick = () => go(state.step + 10);
$("back").onclick = () => go(state.step - 1);
$("end").onclick = () => go("end");
$("run-auto").onclick = () => withButton($("run-auto"), runAuto);
$("run-sweep").onclick = () => withButton($("run-sweep"), runSweep);
$("sweep-name").onchange = showSweepRange;

document.querySelectorAll("nav button").forEach(button => {
  button.onclick = () => {
    document.querySelectorAll("nav button").forEach(b => b.classList.toggle("active", b === button));
    for (const id of ["step", "auto", "sweep"]) {
      $(id).hidden = id !== button.dataset.tab;
    }
    $("error").textContent = "";
  };
});

document.querySelector("aside").oninput = showLoad;
showLoad();
