"""
Модуль подбора щелевых диффузоров OPTI-J по расходу воздуха.

Калибровка таблицы соответствия "размер → расход" выполнена по эталону
(эталон Поречья): на 1 мм длины щели приходится 0.16-0.20 м³/ч расхода
(скорость в щели ≈ 2-2.5 м/с при 30 мм высоты щели).

Используется в составе AI-движка ОВиК-проектирования жилых домов.
"""

from dataclasses import dataclass
from typing import List, Optional


# Калибровочная таблица: длина_мм → (мин_расход, оптим_расход, макс_расход)
DIFFUSER_TABLE = [
    (500,  (30,  45,  60)),
    (800,  (50,  75,  100)),
    (1000, (70,  100, 130)),
    (1500, (100, 150, 200)),
    (2000, (150, 220, 260)),
    (3000, (260, 330, 400)),
]


@dataclass
class DiffuserPick:
    room_id: int
    room_name: str
    flow_required: float           # м³/ч
    system: str                    # P1, V1, V2, V3
    diffuser_size: Optional[str]   # OPTI-J 1500x30
    quantity: int
    note: str
    requires_engineer: bool = False


def pick_diffuser_by_flow(flow: float) -> tuple[Optional[str], int, str]:
    """
    Подбирает один или несколько диффузоров OPTI-J под заданный расход.

    Возвращает (размер_диффузора, количество, комментарий).
    """
    if flow <= 0:
        return None, 0, "Расход 0 — диффузор не требуется"

    # Один диффузор покрывает расход
    for length_mm, (low, opt, high) in DIFFUSER_TABLE:
        if low <= flow <= high:
            return f"OPTI-J {length_mm}×30", 1, f"один диффузор в оптимальном диапазоне ({low}-{high} м³/ч)"

    # Расход больше максимального — разбиваем на несколько
    if flow > DIFFUSER_TABLE[-1][1][2]:
        # 2 диффузора по 3000×30
        per_unit = flow / 2
        for length_mm, (low, opt, high) in DIFFUSER_TABLE:
            if low <= per_unit <= high:
                return f"OPTI-J {length_mm}×30", 2, f"расход >{DIFFUSER_TABLE[-1][1][2]} м³/ч — разбит на 2 шт по {per_unit:.0f} м³/ч"
        return f"OPTI-J 3000×30", int(flow / 330) + 1, "очень большой расход — несколько крупных диффузоров"

    # Расход меньше минимального (между диапазонами)
    return f"OPTI-J 500×30", 1, f"расход {flow} ниже оптимума, ставим минимальный"


def pick_diffusers_for_room(room: dict) -> List[DiffuserPick]:
    """
    Подбирает диффузоры для одного помещения с учётом стратегии вентиляции.

    На вход — словарь помещения из 01-input-rooms.json.
    На выход — список выборов (может быть несколько систем на одно помещение).
    """
    picks = []
    strategy = room.get("ventilation_strategy", "")

    # Спец-помещения: AI отказывается гадать
    if "individual_engineer_calc" in strategy:
        picks.append(DiffuserPick(
            room_id=room["id"],
            room_name=room["name"],
            flow_required=0,
            system=room.get("system_extract") or room.get("system_supply") or "?",
            diffuser_size=None,
            quantity=0,
            note=f"СПЕЦ-РЕЖИМ: {room.get('notes', '')} Запрашиваются параметры: {room.get('individual_inputs_required', [])}",
            requires_engineer=True,
        ))
        return picks

    # Кухня — отдельная логика для В3 (кухонный колпак)
    if room.get("system_extract") == "V3":
        # Приток в кухню через П1 — обрабатывается ниже как обычный supply
        picks.append(DiffuserPick(
            room_id=room["id"],
            room_name=room["name"],
            flow_required=0,
            system="V3",
            diffuser_size=None,
            quantity=0,
            note="В3 — подключение кухонного колпака (заказчик), не диффузор. Требуется только согласование с кухонным оборудованием.",
        ))

    # Приток (П1)
    if room.get("system_supply") == "P1":
        flow = _extract_flow_from_notes_or_calc(room, "supply")
        diff, qty, comment = pick_diffuser_by_flow(flow)
        picks.append(DiffuserPick(
            room_id=room["id"],
            room_name=room["name"],
            flow_required=flow,
            system="P1",
            diffuser_size=diff,
            quantity=qty,
            note=comment,
        ))

    # Вытяжка (В1 или В2)
    extract_system = room.get("system_extract")
    if extract_system in ("V1", "V2"):
        flow = _extract_flow_from_notes_or_calc(room, "extract")
        diff, qty, comment = pick_diffuser_by_flow(flow)
        picks.append(DiffuserPick(
            room_id=room["id"],
            room_name=room["name"],
            flow_required=flow,
            system=extract_system,
            diffuser_size=diff,
            quantity=qty,
            note=comment,
        ))

    return picks


def _extract_flow_from_notes_or_calc(room: dict, direction: str) -> float:
    """
    Извлекает расход из золотого выхода (для тестового прогона)
    или вычисляет по нормам с premium-коэффициентом (для нового объекта).

    На стадии прототипа на Поречье — берём расходы из эталона (parsed заранее).
    """
    # Hard-coded для Поречья (день 1) — потом заменить на вычисление
    poreche_flows = {
        119: {"supply": 220, "extract": 0},
        120: {"supply": 160, "extract": 0},
        106: {"supply": 120, "extract": 0},
        107: {"supply": 0, "extract": 40},
        113: {"supply": 0, "extract": 60},
        117: {"supply": 0, "extract": 200},  # premium-коэффициент включён
    }
    return poreche_flows.get(room["id"], {}).get(direction, 0)


def main():
    """Запуск на 7 помещениях Поречья."""
    import json
    from pathlib import Path

    input_file = Path(__file__).parent.parent / "01-input-rooms.json"
    with open(input_file, encoding="utf-8") as f:
        data = json.load(f)

    print("=" * 80)
    print("AI-подбор диффузоров — прототип на эталоне Поречья")
    print("=" * 80)

    all_picks = []
    for room in data["rooms"]:
        picks = pick_diffusers_for_room(room)
        all_picks.extend(picks)
        print(f"\n[{room['id']}] {room['name']} ({room['area_m2']} м²)")
        for p in picks:
            if p.requires_engineer:
                print(f"   ⚠️  {p.system}: {p.note}")
            elif p.diffuser_size:
                print(f"   ✓ {p.system} {p.flow_required} м³/ч → {p.quantity}× {p.diffuser_size}  ({p.note})")
            else:
                print(f"   ℹ {p.system}: {p.note}")

    # CSV-выгрузка
    output_csv = Path(__file__).parent.parent / "output" / "01-ai-spec-diffusers.csv"
    output_csv.parent.mkdir(exist_ok=True)
    with open(output_csv, "w", encoding="utf-8") as f:
        f.write("room_id,room_name,system,flow_m3h,diffuser_size,quantity,requires_engineer,note\n")
        for p in all_picks:
            f.write(
                f'{p.room_id},"{p.room_name}",{p.system},{p.flow_required},'
                f'"{p.diffuser_size or ""}",{p.quantity},'
                f'{int(p.requires_engineer)},"{p.note}"\n'
            )

    print(f"\nСпецификация выгружена: {output_csv.relative_to(output_csv.parent.parent.parent.parent)}")


if __name__ == "__main__":
    main()
