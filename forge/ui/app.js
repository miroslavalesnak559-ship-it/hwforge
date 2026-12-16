const $ = (id) => document.getElementById(id),
  form = $("form"),
  fields = form.elements;
const roles = [
  "Системотехник",
  "Схемотехник",
  "Программист",
  "Конструктор",
  "Техдокументатор",
  "Ревьюер",
  "Интегратор",
];
const modes = {
  demo: "Демо без ИИ",
  ai: "Локальная модель",
  cloud: "Ollama Cloud",
  router: "OpenRouter",
};
const states = {
  wait: "Ожидание",
  run: "В работе",
  ok: "Готово",
  return: "Доработка",
  error: "Остановлено",
  done: "Выпуск готов",
  blocked: "Выпуск заблокирован",
  running: "В работе",
};
const profiles = {
  soil: ["Сигнализатор сухой почвы", fields.brief.value, "high", 630, 50],
  light: [
    "Ночник для мастерской",
    "Включать светодиод при слабом освещении. Исключить мигание в сумерках.",
    "low",
    300,
    40,
  ],
  temp: [
    "Индикатор перегрева",
    "Предупреждать о нагреве по сигналу LM35. Порог около 35 °C при опорном напряжении 5 В.",
    "high",
    72,
    5,
  ],
  custom: [
    "Пороговый индикатор",
    "Показывать выход аналогового сигнала за заданный порог.",
    "high",
    500,
    30,
  ],
};
function el(parent, tag, text, cls = "") {
  let e = document.createElement(tag);
  e.className = cls;
  e.textContent = text;
  parent.append(e);
  return e;
}
for (const [key, title, min, max, value] of [
  ["adc", "Вход A · 0–5", 0, 5, 0],
  ["pin", "Выход D · 2–12", 2, 12, 9],
  ["width", "Ширина, мм · 70–180", 70, 180, 100],
  ["height", "Высота, мм · 45–120", 45, 120, 60],
]) {
  let input = el(el($("sizes"), "label", title), "input", "");
  Object.assign(input, {
    type: "number",
    min,
    max,
    defaultValue: value,
    name: key,
    required: true,
  });
}
const nums = ["adc", "pin", "level", "delta", "width", "height"];
let active = false,
  seq = 0,
  current,
  tab = "review",
  selected = "";
function update() {
  let mode = fields.mode.value,
    demo = mode === "demo",
    router = mode === "router",
    cloud = mode === "cloud" || router;
  $("demo").hidden = $("board").hidden = !demo;
  $("ai").hidden = demo;
  $("consent").hidden = !cloud;
  fields.consent.required = cloud;
  fields.model.required = !demo;
  for (let k of nums) fields[k].disabled = !demo;
  $("modelLabel").textContent = router
    ? "Бесплатный маршрут или модель с суффиксом :free"
    : "Модель Ollama";
  $("permission").textContent = router
    ? "Разрешаю отправить ТЗ и документы в OpenRouter и поставщикам бесплатных моделей."
    : "Разрешаю передать ТЗ и материалы проекта в Ollama Cloud. Запросы могут расходовать платный баланс.";
  $("hint").textContent = router
    ? "Запустите HWForge с параметром --openrouter и введите ключ в терминале. От 7 запросов на проект. Результат — черновики в Markdown."
    : demo
      ? "Без сети, ключей и ИИ. Файлы создаются по параметрам формы. Текст задания сохраняется в проекте."
      : (cloud
          ? "Нужны приложение Ollama и вход через ollama signin. Один проект требует от 7 запросов."
          : "Укажите модель с диска из ollama list. Для строгой изоляции отключите облачные функции Ollama.") +
        " Семь ролей подготовят черновики в Markdown по вашему ТЗ.";
  $("tip").textContent = router
    ? "Маршрут openrouter/free автоматически выбирает бесплатные модели. При исчерпании лимита выпуск остановится. Не отправляйте конфиденциальные сведения."
    : demo
      ? "Подвигайте ползунок и проверьте, когда включается и гаснет индикатор. Это расчёт по порогам формы."
      : "HWForge обращается к приложению Ollama на этом компьютере. Ответы модели не выполняются как код. Проверьте их перед сборкой.";
  let high = fields.direction.value === "high",
    on = +fields.level.value,
    off = on + (high ? -1 : 1) * fields.delta.value,
    x = +$("signal").value;
  if (high ? x >= on : x <= on) active = true;
  else if (high ? x <= off : x >= off) active = false;
  $("lamp").setAttribute("fill", active ? "#d6ff64" : "#153da1");
  $("led").textContent = active ? "Индикатор включён" : "Индикатор погашен";
  $("reading").textContent = x + " / 1023";
  $("thresholds").textContent = "Вкл. " + on + " · выкл. " + off;
  $("inPin").textContent = "A" + fields.adc.value;
  $("outPin").textContent = "D" + fields.pin.value;
}
form.oninput = update;
fields.profile.onchange = () => {
  let p = profiles[fields.profile.value];
  ["name", "brief", "direction", "level", "delta"].forEach((k, i) => {
    if (i > 1 || Object.values(profiles).some((v) => v[i] === fields[k].value))
      fields[k].value = p[i];
  });
  update();
};
form.onchange = (e) => {
  if (e.target.name === "mode") {
    fields.model.value =
      fields.mode.value === "router"
        ? "openrouter/free"
        : fields.mode.value === "cloud"
          ? "gemma4:cloud"
          : "";
    fields.consent.checked = false;
  }
  update();
};
form.addEventListener(
  "invalid",
  (e) => {
    if (e.target.closest("details")) e.target.closest("details").open = true;
  },
  true,
);
function page(id) {
  seq++;
  for (let k of ["home", "result", "runs"]) $(k).hidden = k !== id;
  $("error").hidden = true;
  window.scrollTo(0, 0);
  return seq;
}
function fail(e) {
  $("error").hidden = false;
  $("error").textContent = e.message;
  window.scrollTo(0, 0);
}
async function api(path = "", data) {
  let r = await fetch(
    "/api/projects" + path,
    data
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-HWForge": "local" },
          body: JSON.stringify(data),
        }
      : {},
  );
  let a = await r.json();
  if (!r.ok) throw Error(a.error || "Не удалось открыть проект");
  return a;
}
$("new").onclick = () => {
  page("home");
  form.reset();
  update();
};
$("edit").onclick = () => {
  page("home");
  form.reset();
  for (let [k, v] of Object.entries(current.params)) {
    if (k === "fault") fields[k].checked = v;
    else fields[k].value = v;
  }
  fields.consent.checked = false;
  update();
};
$("history").onclick = async () => {
  let s = page("runs");
  $("list").replaceChildren();
  try {
    let a = await api();
    if (s !== seq) return;
    if (!a.length) $("list").textContent = "Здесь появится ваш первый проект.";
    for (let j of a) {
      let b = el($("list"), "button", j.params.name);
      el(
        b,
        "small",
        new Date(j.created).toLocaleString("ru") +
          " · " +
          modes[j.params.mode] +
          " · " +
          states[j.status],
      );
      b.onclick = () => openJob(j.id);
    }
  } catch (e) {
    fail(e);
  }
};
form.onsubmit = async (e) => {
  e.preventDefault();
  let data = Object.fromEntries(new FormData(form));
  for (let k of nums) if (k in data) data[k] = +data[k];
  data.fault = fields.fault.checked;
  data.consent = fields.consent.checked;
  $("submit").disabled = true;
  try {
    let a = await api("", data);
    fields.consent.checked = false;
    openJob(a.id);
  } catch (e) {
    fail(e);
  } finally {
    $("submit").disabled = false;
  }
};
function openJob(id) {
  let s = page("result");
  current = null;
  tab = "review";
  selected = "";
  $("title").textContent = "Загрузка…";
  $("download").hidden = $("edit").hidden = true;
  $("roles").replaceChildren();
  $("content").replaceChildren();
  $("status").textContent = $("tag").textContent = "";
  async function poll() {
    if (seq !== s) return;
    try {
      let j = await api("/" + id);
      if (seq !== s) return;
      const changed =
        !current ||
        current.events.length !== j.events.length ||
        current.files.length !== j.files.length ||
        current.status !== j.status;
      current = j;
      $("title").textContent = j.params.name;
      $("tag").textContent = modes[j.params.mode] + " / " + id.slice(0, 8);
      $("status").textContent =
        states[j.status] + (j.error ? " · " + j.error : "");
      if (j.status === "running") {
        const seconds = Math.max(
          0,
          Math.floor((Date.now() - Date.parse(j.created)) / 1000),
        );
        $("status").textContent +=
          " · " +
          seconds +
          " с · " +
          j.roles.filter((x) => x === "ok").length +
          " из 7 ролей готовы";
      }
      $("edit").hidden = false;
      $("download").hidden = j.status !== "done";
      $("download").href = "/api/projects/" + id + "/download";
      $("roles").replaceChildren();
      roles.forEach((role, i) => {
        let l = el($("roles"), "div", "", "row line");
        el(l, "b", i + 1 + "  " + role);
        el(l, "span", states[j.roles[i]], j.roles[i]);
      });
      $("files").textContent = "Файлы · " + j.files.length;
      if (changed) render();
      if (j.status === "running") setTimeout(poll, 800);
    } catch (e) {
      fail(e);
    }
  }
  poll();
}
for (let k of ["review", "files", "log"])
  $(k).onclick = () => {
    tab = k;
    if (current) render();
  };
function render() {
  let j = current,
    c = $("content");
  c.replaceChildren();
  for (let k of ["review", "files", "log"])
    $(k).classList.toggle("chosen", tab === k);
  if (tab === "review") {
    el(c, "p", j.params.brief);
    if (!j.reviews.length)
      el(c, "p", j.error || "Проверка начнётся после подготовки документов.");
    for (let r of j.reviews) {
      let l = el(c, "div", "", "line");
      el(
        l,
        "b",
        "Проверка " +
          r.round +
          (r.issues.length ? " · возврат на доработку" : " · замечаний нет"),
      );
      el(l, "p", r.text);
      for (let a of r.issues)
        el(
          l,
          "div",
          roles[a.owner] + " → " + a.message,
          "return",
        ).style.whiteSpace = "normal";
    }
    if (j.params.fault)
      el(
        c,
        "p",
        "Учебная ошибка включена. Первая версия кода сохраняется в history после возврата.",
      );
    if (j.status === "done") {
      let b = el(
        c,
        "button",
        j.params.mode === "demo" ? "Посмотреть схему →" : "Открыть документы →",
      );
      b.onclick = () => {
        selected = "hardware/connections.svg";
        $("files").click();
      };
    }
  }
  if (tab === "log" && j.usage?.length)
    for (let u of j.usage)
      el(
        c,
        "small",
        roles[u.role] +
          " · " +
          u.model +
          " · " +
          (u.cost == null ? "нет данных по цене" : "$" + u.cost),
      );
  if (tab === "log")
    for (let a of j.events) {
      let l = el(c, "div", "", "line");
      el(l, "small", a.time.slice(11, 23) + "  /  " + roles[a.role]);
      el(l, "div", a.text);
    }
  if (tab === "files") {
    if (!j.files.length) {
      el(c, "p", "Файлов пока нет.");
      return;
    }
    let select = el(c, "select", "");
    select.setAttribute("aria-label", "Файл проекта");
    for (let n of j.files) el(select, "option", n).value = n;
    select.value = j.files.includes(selected) ? selected : j.files[0];
    let box = el(c, "div", "");
    select.onchange = async () => {
      selected = select.value;
      let src = "/api/projects/" + j.id + "/file/" + j.files.indexOf(selected);
      box.replaceChildren();
      if (selected.endsWith(".svg")) {
        let img = el(box, "img", "");
        img.alt = selected;
        img.src = src;
      } else if (selected.endsWith(".stl"))
        el(box, "a", "Скачать модель STL").href = src;
      else {
        let pre = el(box, "pre", "Загрузка…");
        try {
          let r = await fetch(src);
          pre.textContent = r.ok ? await r.text() : "Файл недоступен";
        } catch (e) {
          pre.textContent = e.message;
        }
      }
    };
    select.onchange();
  }
}
update();
