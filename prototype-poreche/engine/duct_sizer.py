"""
Модуль подбора сечений воздуховодов по расходу.

Принципы (СП 60.13330.2020):
  - Жилые помещения (распределители): плоский пластик 60×204, скорость до 5 м/с
  - Санузлы (распределители): круглые ∅100-125, скорость 2-3 м/с
  - Магистрали ПВ1: прямоугольный оцинкованный, скорость 2-3 м/с (премиум-тишина)
  - Магистрали В2: круглый оцинкованный, скорость 3-4 м/с

Калибровано на эталон Поречья: магистраль ПВ1 600×300 при 1510 м³/ч → 2.33 м/с (тишина).
"""

from dataclasses import dataclass
from typing import Optional


# Стандартные сечения, м² (внутренняя площадь)
PLASTIC_FLAT = {"60×204": 0.0122}
ROUND_DUCTS = {
    "∅100": 0.00785,
    "∅125": 0.01227,
    "∅150": 0.01767,
    "∅200": 0.03142,
    "∅250": 0.04909,
}
RECTANGULAR_GALV = {
    "250×250": 0.0625,
    "450×150": 0.0675,
    "500×150": 0.075,
    "600×300": 0.18,
    "800×400": 0.32,
}

# Допустимые скорости, м/с (премиум-режим — нижние значения)
VELOCITY = {
    "distributor_residential": (3.0, 5.0),    # плоский пластик в жилом
    "distributor_bathroom":    (2.0, 3.0),    # круглый в санузел
    "distributor_special":     (3.0, 4.0),    # котельная, спец-помещения
    "main_supply":             (2.0, 3.5),    # премиум-магистраль притока
    "main_extract":            (2.5, 4.0),    # магистраль вытяжки
}


@dataclass
class DuctPick:
    room_id: int
    room_name: str
    system: str
    flow_m3h: float
    duct_size: str
    duct_type: str
    velocity_ms: float
    note: str


def calc_velocity(flow_m3h: float, area_m2: float) -> float:
    """Скорость воздуха в воздуховоде, м/с."""
    return flow_m3h / 3600 / area_m2


def pick_distributor(room: dict, flow: float, system: str) -> Optional[DuctPick]:
    """
    Подбирает распределитель (от диффузора к магистрали).
    Логика выбора типа зависит от типа помещения.
    """
    if flow == 0:
        return None

    room_type = room.get("type", "")

    # Санузлы — круглый канал ∅125
    if room_type in ("bathroom_with_shower", "bathroom"):
        v = calc_velocity(flow, ROUND_DUCTS["∅125"])
        return DuctPick(
            room_id=room["id"], room_name=room["name"], system=system,
            flow_m3h=flow, duct_size="∅125", duct_type="оцинк. круглый",
            velocity_ms=round(v, 2),
            note=f"круглый канал {flow} м³/ч, скорость {v:.1f} м/с (норма 2-3 для санузла)",
        )

    # Котельная — круглый ∅200
    if room_type == "boiler_room":
        v = calc_velocity(flow, ROUND_DUCTS["∅200"])
        return DuctPick(
            room_id=room["id"], room_name=room["name"], system=system,
            flow_m3h=flow, duct_size="∅200", duct_type="оцинк. круглый",
            velocity_ms=round(v, 2),
            note=f"круглый канал {flow} м³/ч, скорость {v:.1f} м/с (норма для котельной)",
        )

    # Парная — отдельный канал на улицу ∅100-125
    if room_type == "sauna":
        v = calc_velocity(60, ROUND_DUCTS["∅125"])  # допущение 60 м³/ч в режиме парения
        return DuctPick(
            room_id=room["id"], room_name=room["name"], system=system,
            flow_m3h=60, duct_size="∅125", duct_type="оцинк. круглый, изолир.",
            velocity_ms=round(v, 2),
            note="отдельный отвод на улицу через клапан с электроприводом, режим задаёт инженер",
        )

    # Жилое (спальня, гостиная, кабинет, гардеробная) и кухня — плоский 60×204
    v = calc_velocity(flow, PLASTIC_FLAT["60×204"])
    if v > VELOCITY["distributor_residential"][1]:
        # Скорость превышает допустимую — ставим параллельно
        n_ducts = int(v / VELOCITY["distributor_residential"][1]) + 1
        v_actual = v / n_ducts
        return DuctPick(
            room_id=room["id"], room_name=room["name"], system=system,
            flow_m3h=flow, duct_size=f"{n_ducts}× 60×204", duct_type="плоский пластик",
            velocity_ms=round(v_actual, 2),
            note=f"расход {flow} м³/ч превышает 1× 60×204, ставим {n_ducts} параллельно, скорость {v_actual:.1f} м/с",
        )
    return DuctPick(
        room_id=room["id"], room_name=room["name"], system=system,
        flow_m3h=flow, duct_size="60×204", duct_type="плоский пластик",
        velocity_ms=round(v, 2),
        note=f"плоский пластик 60×204, скорость {v:.1f} м/с (норма 3-5 в жилом)",
    )


def pick_main_duct(total_flow: float, system: str) -> DuctPick:
    """Подбирает сечение магистрали под суммарный расход системы."""
    target_low, target_high = VELOCITY["main_supply" if system == "P1" else "main_extract"]
    target_v = (target_low + target_high) / 2  # целимся в середину диапазона

    # Для прямоугольных
    if system == "P1":
        # Перебираем стандартные прямоугольные, ищем подходящее
        for size, area in RECTANGULAR_GALV.items():
            v = calc_velocity(total_flow, area)
            if target_low <= v <= target_high:
                return DuctPick(
                    room_id=0, room_name=f"МАГИСТРАЛЬ {system}",
                    system=system, flow_m3h=total_flow,
                    duct_size=size, duct_type="оцинк. прямоугольный",
                    velocity_ms=round(v, 2),
                    note=f"магистраль {system}, скорость {v:.1f} м/с (норма {target_low}-{target_high})",
                )
    else:
        # Круглый для В2
        for size, area in ROUND_DUCTS.items():
            v = calc_velocity(total_flow, area)
            if target_low <= v <= target_high:
                return DuctPick(
                    room_id=0, room_name=f"МАГИСТРАЛЬ {system}",
                    system=system, flow_m3h=total_flow,
                    duct_size=size, duct_type="оцинк. круглый",
                    velocity_ms=round(v, 2),
                    note=f"магистраль {system}, скорость {v:.1f} м/с",
                )

    # Если не подошло — берём максимальный
    return DuctPick(
        room_id=0, room_name=f"МАГИСТРАЛЬ {system}", system=system,
        flow_m3h=total_flow, duct_size="800×400", duct_type="оцинк. прямоугольный",
        velocity_ms=round(calc_velocity(total_flow, 0.32), 2),
        note=f"расход {total_flow} требует крупной магистрали",
    )


def main():
    import json
    from pathlib import Path

    input_file = Path(__file__).parent.parent / "01-input-rooms.json"
    with open(input_file, encoding="utf-8") as f:
        data = json.load(f)

    print("=" * 80)
    print("AI-подбор сечений воздуховодов — Поречье, 7 помещений")
    print("=" * 80)

    # Расходы из эталона (тот же словарь что в diffuser_picker)
    poreche_flows = {
        119: {"P1": 220},
        120: {"P1": 160},  # В3 кухонный колпак — отдельно, не считаем
        106: {"P1": 120},
        107: {"V1": 40},
        113: {"V2": 60},
        117: {"V1": 200},
        115: {"sauna": 60},  # допущение
    }

    all_picks = []
    total_p1 = 0
    total_v1 = 0
    total_v2 = 0

    for room in data["rooms"]:
        flows = poreche_flows.get(room["id"], {})
        for system, flow in flows.items():
            if system in ("P1", "V1", "V2"):
                pick = pick_distributor(room, flow, system)
                if pick:
                    all_picks.append(pick)
                    if system == "P1":
                        total_p1 += flow
                    elif system == "V1":
                        total_v1 += flow
                    elif system == "V2":
                        total_v2 += flow
            elif system == "sauna":
                pick = pick_distributor(room, flow, "special")
                if pick:
                    all_picks.append(pick)

    # Магистрали
    if total_p1 > 0:
        all_picks.append(pick_main_duct(total_p1, "P1"))
    if total_v2 > 0:
        all_picks.append(pick_main_duct(total_v2, "V2"))

    for p in all_picks:
        print(f"  [{p.room_id or 'MAIN'}] {p.room_name} {p.system} {p.flow_m3h:.0f} м³/ч → {p.duct_size} ({p.duct_type}, {p.velocity_ms} м/с)")

    # CSV-выгрузка
    output_csv = Path(__file__).parent.parent / "output" / "02-ai-spec-ducts.csv"
    with open(output_csv, "w", encoding="utf-8") as f:
        f.write("room_id,room_name,system,flow_m3h,duct_size,duct_type,velocity_ms,note\n")
        for p in all_picks:
            f.write(
                f'{p.room_id},"{p.room_name}",{p.system},{p.flow_m3h},'
                f'"{p.duct_size}","{p.duct_type}",{p.velocity_ms},"{p.note}"\n'
            )
    print(f"\nСпецификация: {output_csv.name}")


if __name__ == "__main__":
    main()
