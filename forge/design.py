"""Параметрические задания для автономного стенда на Arduino Nano."""

import csv
import io
import json
import math
import re
import struct
from collections import Counter
from html import escape

PROFILES = {
    "soil": (
        "Влажность почвы",
        "Ёмкостный датчик влажности с выходом AO",
        "Сухая почва",
    ),
    "light": ("Освещённость", "Модуль фоторезистора с выходом AO", "Темно"),
    "temp": ("Температура", "Аналоговый датчик LM35", "Высокая температура"),
    "custom": (
        "Аналоговый сигнал",
        "Датчик с аналоговым выходом 0–5 В",
        "Порог достигнут",
    ),
}
ROLES = [
    "Системотехник",
    "Схемотехник",
    "Программист",
    "Конструктор",
    "Техдокументатор",
    "Ревьюер",
    "Интегратор",
]


def validate(data):
    if not isinstance(data, dict):
        raise ValueError("Нужен объект параметров")
    c = {}
    for k, lo, hi in [("name", 1, 72), ("brief", 3, 2000), ("model", 0, 88)]:
        v = data.get(k, "")
        if (
            not isinstance(v, str)
            or not lo <= len(v.strip()) <= hi
            or any(ord(x) < 32 and x not in "\n\t" for x in v)
        ):
            raise ValueError("Проверьте название и описание задачи")
        if re.search(r"sk-or-v1-[a-zA-Z0-9_-]{10,}", v):
            raise ValueError(
                "Не вводите секреты в проект. Используйте --openrouter в терминале."
            )
        c[k] = v.strip()
    c["name"] = " ".join(c["name"].split())
    mode = data.get("mode")
    if mode not in ("demo", "ai", "cloud", "router"):
        raise ValueError("Неизвестный режим")
    c["mode"] = mode
    if mode != "demo":
        model = c["model"]
        if mode in ("cloud", "router") and data.get("consent") is not True:
            raise ValueError("Подтвердите отправку задания в облако")
        if mode == "router":
            from .router import free_model

            if not free_model(model):
                raise ValueError("Нужна бесплатная модель OpenRouter")
        else:
            if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9:._/-]*", model):
                raise ValueError("Укажите имя модели Ollama")
            if mode == "cloud" and not model.lower().endswith((":cloud", "-cloud")):
                raise ValueError("Нужен суффикс :cloud или -cloud")
            if mode == "ai" and "cloud" in model.lower():
                raise ValueError("Для облачной модели выберите Ollama Cloud")
        return c
    c["model"] = ""
    for k, choices in {"profile": list(PROFILES), "direction": ["high", "low"]}.items():
        if data.get(k) not in choices:
            raise ValueError("Неизвестное значение " + k)
        c[k] = data[k]
    for k, lo, hi in [
        ("pin", 2, 12),
        ("adc", 0, 5),
        ("level", 1, 1022),
        ("delta", 1, 250),
        ("width", 70, 180),
        ("height", 45, 120),
    ]:
        v = data.get(k)
        if type(v) is not int or not lo <= v <= hi:
            raise ValueError(f"{k}: от {lo} до {hi}")
        c[k] = v
    if not 0 <= off(c) <= 1023:
        raise ValueError(
            "Порог выключения выходит за диапазон АЦП 0–1023. Уменьшите гистерезис."
        )
    c["fault"] = data.get("fault") is True and c["mode"] == "demo"
    return c


def off(c):
    return c["level"] + (-1 if c["direction"] == "high" else 1) * c["delta"]


def limits(c):
    return ("≥", "≤") if c["direction"] == "high" else ("≤", "≥")


def contract(c):
    a, b = limits(c)
    return f"""# {c["name"]}

{c["brief"]}

## Контракт учебного макета

Arduino Nano ATmega328P, питание 5 В от USB. {PROFILES[c["profile"]][1]} подключён к A{c["adc"]}. Светодиод через резистор 1 кОм на D{c["pin"]}. Общая земля.
Сигнал включается при АЦП {a} {c["level"]}, выключается при АЦП {b} {off(c)}. В промежутке состояние сохраняется. Начальное состояние выключено.
Лицевая панель {c["width"]} × {c["height"]} × 3 мм. Четыре отверстия Ø3,2 мм и центральное отверстие под индикатор Ø5,2 мм.

Параметры формы определяют конструкцию. В деморежиме свободный текст сохраняется как контекст и не интерпретируется моделью. Пороги указаны в отсчётах АЦП. Для реального датчика нужны калибровка, проверка напряжений и направления сигнала. Модель панели не является корпусом или готовым производственным изделием.
"""


def svg(w, h, body, scale=1):
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}mm" height="{h}mm" viewBox="0 0 {w * scale} {h * scale}"><rect width="100%" height="100%" fill="#f7faff"/><g font-family="sans-serif" text-anchor="middle" fill="#162c54">{body}</g></svg>'


def circuit(c):
    pin = c["pin"]
    adc = c["adc"]
    label = escape(PROFILES[c["profile"]][0])
    return svg(
        240,
        104,
        f"""<g font-size="26">
    <text x="480" y="42" font-weight="bold">Схема подключения • 5 В</text>
    <g stroke="#2950bc" stroke-width="3" fill="#e8efff"><rect x="30" y="85" width="265" height="235" rx="10"/>
    <rect x="433" y="85" width="212" height="235" rx="10"/>
    <path d="M295 165H433 M295 218H433 M295 275H433 M645 185H694 M771 185H840V216 M840 256V275H645" fill="none"/>
    <rect x="694" y="174" width="77" height="22"/><path d="M822 216H858L840 256Z M818 256H862" fill="#71cb8d"/></g>
    <text x="163" y="126" font-size="23">{label}</text><text x="539" y="126">Arduino Nano</text>
    <g font-size="21"><text x="246" y="172">VCC</text><text x="246" y="225">AO</text><text x="246" y="282">GND</text>
    <text x="475" y="172">5V</text><text x="475" y="225">A{adc}</text><text x="475" y="282">GND</text>
    <text x="600" y="191">D{pin}</text><text x="600" y="282">GND</text>
    <text x="732" y="151">R1  1 кОм</text><text x="900" y="246">HL1</text>
    <text x="480" y="375">A{adc} · аналоговый вход     /     D{pin} · выход индикатора</text></g></g>""",
        4,
    )


def firmware(c, fault=False):
    pin = c["pin"] if not fault else (c["pin"] % 11) + 2
    hi = c["direction"] == "high"
    return f"""// Учебный контроллер HWForge. Пороги в отсчётах АЦП.
const int SENSOR = A{c["adc"]};
const int LED = {pin};
const int ON_LEVEL = {c["level"]};
const int OFF_LEVEL = {off(c)};
bool active = false;

bool nextState(int value, bool previous) {{
  if (value {">=" if hi else "<="} ON_LEVEL) return true;
  if (value {"<=" if hi else ">="} OFF_LEVEL) return false;
  return previous;
}}

void setup() {{
  pinMode(LED, OUTPUT);
  digitalWrite(LED, LOW);
}}

void loop() {{
  active = nextState(analogRead(SENSOR), active);
  digitalWrite(LED, active ? HIGH : LOW);
  delay(100);
}}
"""


def geometry(c):
    w, h = c["width"], c["height"]
    holes = [(x, y, 1.6) for x in (6, w - 6) for y in (6, h - 6)] + [
        (w / 2, h / 2, 2.6)
    ]
    body = f'<rect x="10" y="10" width="{w}" height="{h}" fill="#dbe6ff" stroke="#1e47af" stroke-width=".55"/>'
    for x, y, r in holes:
        body += f'<circle cx="{10 + x}" cy="{10 + y}" r="{r}" fill="white" stroke="#173a94" stroke-width=".35"/>'
    body += f'<text x="{10 + w / 2}" y="6" font-size="4">{w} × {h} × 3 мм</text><text x="{10 + w / 2}" y="{h + 17}" font-size="3.4">4 × Ø3,2  /  HL1 Ø5,2</text>'
    return svg(w + 20, h + 22, body)


def mesh(c):
    # Девять прямоугольных ячеек. Каждый край делим в одних и тех же относительных точках.
    w, h = c["width"], c["height"]
    xs = [0, 12, w - 12, w]
    ys = [0, 12, h - 12, h]
    tris = []

    def face(a, b, d):
        u = [y - x for x, y in zip(a, b)]
        v = [y - x for x, y in zip(a, d)]
        n = [
            u[(i + 1) % 3] * v[(i + 2) % 3] - u[(i + 2) % 3] * v[(i + 1) % 3]
            for i in range(3)
        ]
        size = math.sqrt(sum(q * q for q in n))
        tris.append(struct.pack("<12fH", *[q / size for q in n], *a, *b, *d, 0))

    def wall(a, b):
        face((*a, 0), (*b, 0), (*b, 3))
        face((*a, 0), (*b, 3), (*a, 3))

    for ix in range(3):
        for iy in range(3):
            x, X = xs[ix : ix + 2]
            y, Y = ys[iy : iy + 2]
            cx = (x + X) / 2
            cy = (y + Y) / 2
            rad = 2.6 if ix == iy == 1 else 1.6 if ix != 1 and iy != 1 else 0
            corners = [(x, y), (X, y), (X, Y), (x, Y), (x, y)]
            for j in range(4):
                a, b = corners[j : j + 2]

                def pair(k):
                    p = tuple((s * (16 - k) + t * k) / 16 for s, t in zip(a, b))
                    ang = (j * 16 + k) % 64 * math.pi / 32 - 3 * math.pi / 4
                    return p, (cx + rad * math.cos(ang), cy + rad * math.sin(ang))

                for k in range(16):
                    u, v = pair(k)
                    q, r = pair(k + 1)
                    for z in (0, 3):
                        f = lambda a, b, d: (
                            face((*a, z), (*b, z), (*d, z))
                            if z
                            else face((*d, z), (*b, z), (*a, z))
                        )
                        f(u, q, v)
                        if rad:
                            f(q, r, v)
                    if rad:
                        wall(r, v)
                    if (iy == 0, ix == 2, iy == 2, ix == 0)[j]:
                        wall(u, q)
    return struct.pack("<80sI", b"HWForge panel mm", len(tris)) + b"".join(tris)


def check_mesh(blob, c):
    if len(blob) < 84:
        return False
    n = struct.unpack_from("<I", blob, 80)[0]
    if not n or len(blob) != 84 + n * 50:
        return False
    edges = Counter()
    points = set()
    for i in range(n):
        vals = struct.unpack_from("<12fH", blob, 84 + 50 * i)
        p = [vals[k : k + 3] for k in [3, 6, 9]]
        points.update(p)
        for a, b in zip(p, p[1:] + p[:1]):
            edges[a, b] += 1
    return (
        all(count == 1 and edges[b, a] == 1 for (a, b), count in edges.items())
        and [max(x) for x in zip(*points)] == [c["width"], c["height"], 3]
        and [min(x) for x in zip(*points)] == [0, 0, 0]
    )


def parts(c):
    s = io.StringIO()
    writer = csv.writer(s, delimiter=";")
    writer.writerows(
        [
            ["Обозначение", "Наименование", "Количество"],
            ["A1", "Arduino Nano 5 В", 1],
            ["B1", PROFILES[c["profile"]][1], 1],
            ["HL1", "Светодиод Ø5 мм", 1],
            ["R1", "Резистор 1 кОм", 1],
            ["М1", f"Панель {c['width']} × {c['height']} мм", 1],
        ]
    )
    return s.getvalue()


def design(c, i, fault=False):
    if i == 0:
        return {
            "docs/01-tz/tz.md": "# " + c["name"] + "\n\n" + c["brief"] + "\n",
            "docs/02-arch/architecture.md": contract(c),
            "docs/02-arch/contract.json": json.dumps(c, ensure_ascii=False, indent=2),
        }
    if i == 1:
        return {
            "hardware/connections.svg": circuit(c),
            "hardware/netlist.csv": f"Источник;Назначение\nB1.AO;A1.A{c['adc']}\nA1.D{c['pin']};R1.1\nR1.2;HL1.A\nHL1.K;A1.GND\nB1.GND;A1.GND\nB1.VCC;A1.5V\n",
        }
    if i == 2:
        return {"firmware/controller/controller.ino": firmware(c, fault)}
    if i == 3:
        return {"mechanical/panel.svg": geometry(c), "mechanical/panel.stl": mesh(c)}
    if i == 4:
        return {
            "docs/03-release/bom.csv": parts(c),
            "docs/03-release/assembly.md": f"""# {c["name"]} · учебный макет

1. Проверьте питание и распиновку выбранного датчика. Работайте с отключённым питанием.
2. Сверьте подключения с hardware/connections.svg. Аналоговый сигнал поступает на A{c["adc"]}, светодиод подключён через R1 к D{c["pin"]}.
3. Проверьте controller.ino для своей платы Nano. До подключения измерьте напряжение выхода датчика и проверьте допустимый диапазон.
4. Калибруйте датчик по двум контрольным значениям. Проверьте переключение у {c["level"]} и {off(c)}. Ни тестов на устройстве, ни проверки посадки деталей не проводилось.
5. Габариты лицевой панели приведены в миллиметрах. Перед печатью проверьте допуски и положение креплений.
""",
        }
    raise ValueError("Неизвестная роль")


def audit(c, files):
    issues = []

    def fail(role, msg):
        issues.append({"owner": role, "message": msg, "severity": "critical"})

    for i in range(5):
        if not all(files.get(k) for k in design(c, i)):
            fail(i, "Не хватает обязательных файлов")
    ino = files.get("firmware/controller/controller.ino", "")
    net = files.get("hardware/netlist.csv", "")
    if f"A1.D{c['pin']};R1.1" not in net or f"B1.AO;A1.A{c['adc']}" not in net:
        fail(1, "Список цепей расходится с контрактом")
    match = re.search(r"const int LED = (\d+);", ino)
    if not match or int(match[1]) != c["pin"]:
        fail(
            2,
            f"Прошивка назначает D{match[1] if match else '?'}, схема и контракт требуют D{c['pin']}",
        )
    elif ino != firmware(c):
        fail(2, "Код отличается от параметрического эталона")
    if not check_mesh(files.get("mechanical/panel.stl", b"") or bytes(84), c):
        fail(3, "Панель не прошла проверку рёбер или габаритов")
    if files.get("docs/03-release/bom.csv") != parts(c):
        fail(4, "Ведомость не соответствует деталям")
    return issues
