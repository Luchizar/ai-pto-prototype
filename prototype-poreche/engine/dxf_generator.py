"""
Генератор DXF-чертежа плана 1 этажа с трассировкой ОВиК.
Открывается в любом CAD (AutoCAD, nanoCAD, LibreCAD, FreeCAD, BricsCAD, DraftSight).

Координаты в миллиметрах. Реальная геометрия из ЭП Поречья.
Это НЕ полноценный РД-чертёж по СПДС — это первая итерация AI-CAD-движка,
доказывающая что AI может выдать DXF, который открывается в инженерном ПО.

Использование:
    pip install ezdxf
    python engine/dxf_generator.py
    → output/04-scheme-1floor.dxf
"""

import ezdxf
from pathlib import Path


# ===== ГЕОМЕТРИЯ ПОРЕЧЬЯ (по ЭП, координаты в мм, начало в углу 1-А) =====
# Оси по горизонтали (X): 1=0, 2=2500, 3=7550, 4=10050, 5=13050, 6=17800, 7=19650, 8=21750
# Y инвертирован (план "сверху-вниз" в DXF — снизу-вверх, поэтому Y от низа)
# Габарит дома по вертикали: ~14775 мм

# Контур внешних стен (по часовой стрелке, начиная с 1-Л в верхнем левом углу)
# В DXF Y растёт вверх, поэтому "верх плана" = большой Y
HOUSE_OUTLINE = [
    (0, 14775),       # 1-Л верхний левый
    (2500, 14775),    # выступ 101 Крыльцо-1
    (2500, 12275),    # переход
    (17800, 12275),   # верх основного объёма
    (17800, 14775),   # выступ 117 Котельной справа
    (19650, 14775),
    (19650, 12275),
    (21750, 12275),
    (21750, 7700),    # правая сторона
    (17800, 7700),    # выступ внутрь (тамбур у крыльца-2)
    (17800, 5800),
    (17800, 0),       # будем считать это нижней-правой границей основного объёма
    (5050, 0),        # нижняя сторона до выступа террасы
    (5050, -3000),    # терраса 123 (открытая, ниже основного контура)
    (13050, -3000),
    (13050, 0),
    (0, 0),
    (0, 14775),       # замыкаем
]

# Помещения 1 этажа: id, имя, площадь, центр (x,y), bbox для подписи
ROOMS = [
    # верхний ряд
    (101, "Крыльцо-1",        4.60,  (1250, 13525)),
    (102, "Тамбур",           6.75,  (3775, 13525)),
    (103, "Прихожая",         5.70,  (6275, 13525)),
    (110, "Постирочная",      5.65,  (8800, 13525)),
    (111, "Кладовая",        4.10,  (11550, 13525)),
    (117, "Котельная",        9.00,  (18725, 13525)),
    # средний ряд
    (104, "Холл 1-го этажа", 14.80,  (6275, 9700)),
    (105, "Санузел",          3.30,  (8800, 11000)),
    (109, "Лестница",        11.25,  (11550, 9700)),
    (112, "Раздевалка",       4.80,  (13800, 11000)),
    (113, "Помывочная",       4.80,  (13800, 9000)),
    (114, "Топочная",         3.15,  (15650, 11000)),
    (115, "Парная",          10.50,  (15650, 9000)),
    (116, "Холл",             2.25,  (18725, 10500)),
    (118, "Крыльцо-2",        2.90,  (18725, 8800)),
    # нижний ряд
    (106, "Спальня Хозяев",  18.25,  (2525, 4200)),
    (107, "Гардеробная",      4.10,  (6275, 5800)),
    (108, "Санузел при сп.",  6.90,  (8800, 5800)),
    (119, "Гостиная",        35.50,  (8800, 2500)),
    (120, "Кухня",           20.60,  (14350, 2500)),
    (121, "Кладовая при к.",  4.00,  (19650, 5800)),
    # внешние
    (122, "Веранда",         23.10,  (15650, -1500)),
    (123, "Терраса",         32.90,  (9050, -1500)),
]

# Точки диффузоров и оборудования (координаты в плане + параметры)
DIFFUSERS = [
    # (room_id, x, y, length, system, flow, label)
    (119, 8800, 2500, 2000, "P1", 220, "OPTI-J 2000×30"),
    (120, 14350, 2500, 1500, "P1", 160, "OPTI-J 1500×30"),
    (106, 2525, 4200, 1000, "P1", 120, "OPTI-J 1000×30"),
    (107, 6275, 5800, 500, "V1", 40, "OPTI-J 500×30"),
    (108, 8800, 5800, 500, "V2", 60, "OPTI-J 500×30"),
]

# ПВУ (прямоугольник 60×80 cm)
PVU_POSITION = (18725, 13800)
PVU_SIZE = (1200, 800)


# ===== ЦВЕТА AutoCAD =====
COLOR_WALLS = 7        # белый/чёрный
COLOR_P1 = 5           # синий
COLOR_V1 = 30          # оранжевый
COLOR_V2 = 1           # красный
COLOR_SPECIAL = 8      # тёмно-серый
COLOR_DIFFUSER = 4     # голубой
COLOR_TEXT = 7         # дефолт


def setup_layers(doc):
    """Создать слои с правильными цветами + текстовый стиль на TTF (Arial)."""
    # КРИТИЧНО: добавляем TTF-стиль чтобы LibreCAD/AutoCAD корректно отображали кириллицу
    # без зависимости от SHX-шрифтов AutoCAD (которых нет в открытых CAD).
    if "ARIAL" not in doc.styles:
        doc.styles.add("ARIAL", font="arial.ttf")
    if "ARIAL_BOLD" not in doc.styles:
        doc.styles.add("ARIAL_BOLD", font="arialbd.ttf")
    # Заменяем Standard на TTF тоже (для совместимости с любыми текстами без явного style)
    standard = doc.styles.get("Standard")
    standard.dxf.font = "arial.ttf"

    layers_config = [
        ("WALLS",      COLOR_WALLS,    "стены"),
        ("ROOMS",      8,              "контуры помещений (вспомогательные)"),
        ("P1_SUPPLY",  COLOR_P1,       "приток ПВ1"),
        ("V1_EXTRACT", COLOR_V1,       "вытяжка В1"),
        ("V2_EXTRACT", COLOR_V2,       "вытяжка В2"),
        ("SPECIAL",    COLOR_SPECIAL,  "спец-каналы"),
        ("DIFFUSERS",  COLOR_DIFFUSER, "диффузоры"),
        ("EQUIPMENT",  3,              "ПВУ, шумоглушители, ККБ"),
        ("TEXT",       COLOR_TEXT,     "подписи"),
        ("DIMS",       8,              "размеры"),
        ("STAMP",      COLOR_TEXT,     "штамп"),
    ]
    for name, color, desc in layers_config:
        if name not in doc.layers:
            doc.layers.add(name=name, color=color)


def draw_house_outline(msp):
    """Внешний контур дома."""
    msp.add_lwpolyline(HOUSE_OUTLINE, close=True, dxfattribs={"layer": "WALLS", "lineweight": 50})


def draw_room_labels(msp):
    """Подписи помещений: номер + название + площадь.
    Кружок номера крупный (R=400), название и площадь рядом ниже."""
    for room_id, name, area, (cx, cy) in ROOMS:
        # Номер помещения в крупном кружке (radius 400mm для лучшей читаемости при рендере)
        msp.add_circle((cx, cy + 900), 400, dxfattribs={"layer": "TEXT", "lineweight": 35})
        msp.add_text(
            str(room_id),
            dxfattribs={"layer": "TEXT", "height": 400, "style": "Standard"}
        ).set_placement((cx, cy + 900), align=ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER)

        # Название и площадь — НИЖЕ кружка, не накладываются на воздуховоды
        msp.add_text(
            name,
            dxfattribs={"layer": "TEXT", "height": 280}
        ).set_placement((cx, cy + 200), align=ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER)
        msp.add_text(
            f"{area} м²",
            dxfattribs={"layer": "TEXT", "height": 220}
        ).set_placement((cx, cy - 200), align=ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER)


def draw_pvu(msp):
    """ПВУ Breezart 3700 как прямоугольник с выноской."""
    x, y = PVU_POSITION
    w, h = PVU_SIZE
    msp.add_lwpolyline(
        [(x - w/2, y - h/2), (x + w/2, y - h/2), (x + w/2, y + h/2), (x - w/2, y + h/2)],
        close=True,
        dxfattribs={"layer": "EQUIPMENT", "lineweight": 70}
    )
    msp.add_text(
        "ПВУ",
        dxfattribs={"layer": "EQUIPMENT", "height": 280}
    ).set_placement((x, y), align=ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER)
    # Выноска ВВЕРХ-ВПРАВО с подписью оборудования (за пределы стены, в свободное поле)
    msp.add_line((x + w/2, y), (22500, y + 1200),
                 dxfattribs={"layer": "EQUIPMENT", "lineweight": 25})
    msp.add_text(
        "ПВУ Breezart 3700 Aqua RR",
        dxfattribs={"layer": "EQUIPMENT", "height": 280}
    ).set_placement((22600, y + 1500), align=ezdxf.enums.TextEntityAlignment.LEFT)
    msp.add_text(
        "+ электродогрев + ККБ",
        dxfattribs={"layer": "EQUIPMENT", "height": 240}
    ).set_placement((22600, y + 1100), align=ezdxf.enums.TextEntityAlignment.LEFT)


def draw_main_ducts(msp):
    """Магистрали ПВ1 (приток) и В2 (вытяжка)."""
    pvu_x, pvu_y = PVU_POSITION
    # ПВ1 стояк вниз от ПВУ
    msp.add_line((pvu_x, pvu_y - 500), (pvu_x, 8500),
                 dxfattribs={"layer": "P1_SUPPLY", "lineweight": 70})
    # ПВ1 горизонталь через холл (Y=8500 — между этажами помещений)
    msp.add_line((pvu_x, 8500), (2525, 8500),
                 dxfattribs={"layer": "P1_SUPPLY", "lineweight": 70})

    # Подпись магистрали ПВ1 — выноска вверх над линией
    msp.add_text(
        "МАГ. ПВ1  600×300  v=2.33 м/с  Q=1510 м³/ч",
        dxfattribs={"layer": "P1_SUPPLY", "height": 320}
    ).set_placement((10500, 8800), align=ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER)

    # Магистраль В2: от санузлов к ПВУ на уровне Y=7300
    msp.add_line((8800, 7300), (pvu_x, 7300),
                 dxfattribs={"layer": "V2_EXTRACT", "lineweight": 60})
    msp.add_line((pvu_x, 7300), (pvu_x, pvu_y - 500),
                 dxfattribs={"layer": "V2_EXTRACT", "lineweight": 60})

    msp.add_text(
        "МАГ. В2  ∅200  v=3.45 м/с  Q=390 м³/ч",
        dxfattribs={"layer": "V2_EXTRACT", "height": 280}
    ).set_placement((13700, 7600), align=ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER)


def draw_distributors(msp):
    """Распределители от магистралей к диффузорам в каждое помещение."""
    main_y_p1 = 8500
    main_y_v2 = 7300

    for room_id, x, y, length, system, flow, label in DIFFUSERS:
        if system == "P1":
            layer = "P1_SUPPLY"
            msp.add_line((x, main_y_p1), (x, y + 250),
                         dxfattribs={"layer": layer, "lineweight": 30})
            # Подпись справа от линии, ближе к магистрали
            msp.add_text(
                f"60×204",
                dxfattribs={"layer": layer, "height": 220}
            ).set_placement((x + 350, main_y_p1 - 600), align=ezdxf.enums.TextEntityAlignment.LEFT)
            msp.add_text(
                f"{flow} м³/ч",
                dxfattribs={"layer": layer, "height": 220}
            ).set_placement((x + 350, main_y_p1 - 950), align=ezdxf.enums.TextEntityAlignment.LEFT)
        elif system == "V1":
            layer = "V1_EXTRACT"
            msp.add_line((x, y + 250), (x, main_y_p1),
                         dxfattribs={"layer": layer, "lineweight": 25})
            msp.add_text(
                f"В1  60×204  {flow} м³/ч",
                dxfattribs={"layer": layer, "height": 220}
            ).set_placement((x + 350, (y + main_y_p1) / 2), align=ezdxf.enums.TextEntityAlignment.LEFT)
        elif system == "V2":
            layer = "V2_EXTRACT"
            msp.add_line((x, y + 250), (x, main_y_v2),
                         dxfattribs={"layer": layer, "lineweight": 25})
            msp.add_text(
                f"В2  ∅125  {flow} м³/ч",
                dxfattribs={"layer": layer, "height": 220}
            ).set_placement((x + 350, (y + main_y_v2) / 2), align=ezdxf.enums.TextEntityAlignment.LEFT)


def draw_diffusers(msp):
    """Диффузоры OPTI-J как прямоугольники.
    Подпись СНИЗУ от диффузора, чтобы не накладываться на номер помещения сверху."""
    for room_id, x, y, length_mm, system, flow, label in DIFFUSERS:
        half_l = length_mm / 2
        # Цвет соответствует системе
        color = {"P1": 5, "V1": 30, "V2": 1}[system]
        msp.add_lwpolyline(
            [(x - half_l, y - 100), (x + half_l, y - 100),
             (x + half_l, y + 100), (x - half_l, y + 100)],
            close=True,
            dxfattribs={"layer": "DIFFUSERS", "color": color, "lineweight": 50}
        )
        # Подпись СНИЗУ от диффузора (отступ 600мм)
        msp.add_text(
            label,
            dxfattribs={"layer": "DIFFUSERS", "height": 240, "color": color}
        ).set_placement((x, y - 600), align=ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER)


def draw_special_elements(msp):
    """Котельная (∅200 вытяжка) и Парная (отдельный отвод)."""
    # Котельная 117 — вытяжка В1 ∅200
    kx, ky = 18725, 13525
    msp.add_circle((kx - 500, ky), 100, dxfattribs={"layer": "V1_EXTRACT"})
    msp.add_text(
        "∅200, −200 м³/ч",
        dxfattribs={"layer": "V1_EXTRACT", "height": 150}
    ).set_placement((kx - 1500, ky - 400))

    # Парная 115 — отдельный отвод на улицу
    px, py = 15650, 9000
    # Линия от парной к стене (вправо к выходу)
    msp.add_line((px, py), (17800, py), dxfattribs={"layer": "SPECIAL", "linetype": "DASHED"})
    msp.add_text(
        "∅125 на улицу (режим - инженер)",
        dxfattribs={"layer": "SPECIAL", "height": 130}
    ).set_placement((px + 300, py + 250))


def draw_dimensions(msp):
    """Размерные линии по периметру (упрощённо)."""
    # Ось X — нижний край дома
    y_dim = -1000
    x_axes = [0, 2500, 7550, 10050, 13050, 17800, 19650, 21750]
    for i, x in enumerate(x_axes):
        msp.add_text(
            str(i + 1),
            dxfattribs={"layer": "DIMS", "height": 250}
        ).set_placement((x, y_dim - 600), align=ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER)
    # Размер общий
    msp.add_text(
        "21 750",
        dxfattribs={"layer": "DIMS", "height": 200}
    ).set_placement((10875, y_dim - 1200), align=ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER)


def draw_legend_and_stamp(msp):
    """Условные обозначения + штамп РД (упрощённо)."""
    # Условные обозначения слева снизу
    legend_x, legend_y = 0, -5000
    msp.add_text(
        "УСЛОВНЫЕ ОБОЗНАЧЕНИЯ",
        dxfattribs={"layer": "STAMP", "height": 250}
    ).set_placement((legend_x, legend_y))

    legend_items = [
        ("Приточный воздуховод (ПВ1)", "P1_SUPPLY"),
        ("Вытяжной воздуховод В1", "V1_EXTRACT"),
        ("Вытяжной воздуховод В2", "V2_EXTRACT"),
        ("Спец-канал (отдельный отвод)", "SPECIAL"),
        ("ПВУ Breezart 3700 + ККБ", "EQUIPMENT"),
    ]
    for i, (text, layer) in enumerate(legend_items):
        y = legend_y - 500 - i * 350
        # линия-образец
        msp.add_line((legend_x + 200, y), (legend_x + 1200, y),
                     dxfattribs={"layer": layer, "lineweight": 50})
        msp.add_text(
            text, dxfattribs={"layer": "STAMP", "height": 180}
        ).set_placement((legend_x + 1500, y - 50))

    # Штамп РД (правый нижний угол)
    stamp_x, stamp_y = 14000, -5000
    msp.add_lwpolyline(
        [(stamp_x, stamp_y), (stamp_x + 7700, stamp_y),
         (stamp_x + 7700, stamp_y - 2500), (stamp_x, stamp_y - 2500)],
        close=True,
        dxfattribs={"layer": "STAMP", "lineweight": 50}
    )
    # Внутренние линии штампа
    msp.add_line((stamp_x, stamp_y - 800), (stamp_x + 7700, stamp_y - 800),
                 dxfattribs={"layer": "STAMP"})
    msp.add_line((stamp_x, stamp_y - 1600), (stamp_x + 7700, stamp_y - 1600),
                 dxfattribs={"layer": "STAMP"})

    msp.add_text(
        "AI-PROTOTYPE / Не для строительства",
        dxfattribs={"layer": "STAMP", "height": 280}
    ).set_placement((stamp_x + 3850, stamp_y - 400), align=ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER)
    msp.add_text(
        "Индивидуальный жилой дом, с. Поречье",
        dxfattribs={"layer": "STAMP", "height": 200}
    ).set_placement((stamp_x + 3850, stamp_y - 1100), align=ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER)
    msp.add_text(
        "План 1-го этажа · ОВиК · 7 ключевых помещений",
        dxfattribs={"layer": "STAMP", "height": 200}
    ).set_placement((stamp_x + 3850, stamp_y - 1900), align=ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER)
    msp.add_text(
        "AI-engine v0.1 · Стадия Р (черновик)",
        dxfattribs={"layer": "STAMP", "height": 180}
    ).set_placement((stamp_x + 3850, stamp_y - 2300), align=ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER)


def main():
    doc = ezdxf.new("R2010", setup=True)
    setup_layers(doc)
    msp = doc.modelspace()

    draw_house_outline(msp)
    draw_room_labels(msp)
    draw_pvu(msp)
    draw_main_ducts(msp)
    draw_distributors(msp)
    draw_diffusers(msp)
    draw_special_elements(msp)
    draw_dimensions(msp)
    draw_legend_and_stamp(msp)

    output_path = Path(__file__).parent.parent / "output" / "04-scheme-1floor.dxf"
    output_path.parent.mkdir(exist_ok=True)
    doc.saveas(str(output_path))
    print(f"DXF сгенерирован: {output_path}")
    print(f"Размер файла: {output_path.stat().st_size} байт")


if __name__ == "__main__":
    main()
