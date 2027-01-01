"""
Журнал изменений персонажа.

Журнал лежит отдельно от персонажа: data/units/history/<файл персонажа>.json
{"snapshot": последнее известное состояние, "entries": [записи, новые в конце]}.
Запись появляется сама: состояние файла персонажа сравнивается со снимком при каждом
сохранении и при открытии профиля. Поэтому видны и правки, сделанные мимо приложения.
HP, откаты, статусы и прочее состояние боя в журнал не пишутся.
"""
import json
import os
from collections import Counter
from datetime import datetime, timedelta

from core.logging import logger, LogLevel
from core.resistances import own_resists

HISTORY_DIR = "history"
MERGE_WINDOW = timedelta(minutes=10)  # Серия кликов «+1» по одному числу становится одной записью
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"

SOURCE_APP, SOURCE_OUTSIDE, SOURCE_NOTE, SOURCE_START = "app", "outside", "note", "start"

MONEY, PROGRESS, STATS, ABILITIES, DECK, CARDS, GEAR, BIO, NOTE = (
    "Деньги", "Уровень и опыт", "Характеристики", "Пассивки и таланты", "Колода",
    "Изменения карт", "Снаряжение", "Биография и связи", "Заметки")
CATEGORIES = [MONEY, PROGRESS, STATS, ABILITIES, DECK, CARDS, GEAR, BIO, NOTE]

STAT_NAMES = {
    "strength": "Сила", "endurance": "Стойкость", "agility": "Ловкость", "wisdom": "Мудрость", "psych": "Психика",
    "strike_power": "Сила удара", "medicine": "Медицина", "willpower": "Сила воли", "luck": "Удача",
    "acrobatics": "Акробатика", "shields": "Щиты", "tough_skin": "Крепкая кожа", "speed": "Скорость",
    "light_weapon": "Лёгкое оружие", "medium_weapon": "Среднее оружие", "heavy_weapon": "Тяжёлое оружие",
    "firearms": "Огнестрел", "eloquence": "Красноречие", "forging": "Ковка", "engineering": "Инженерия",
    "programming": "Программирование",
}
MOD_NAMES = {"imp_hp": "Импланты: HP", "imp_sp": "Импланты: SP", "imp_stg": "Импланты: выдержка",
             "tal_hp": "Таланты: HP", "tal_sp": "Таланты: SP", "tal_stg": "Таланты: выдержка"}
DAMAGE_NAMES = {"slash": "режущий", "pierce": "колющий", "blunt": "дробящий",
                "block": "блок", "evade": "уклонение"}
ABILITY_LISTS = {"passives": "Пассивка", "talents": "Талант", "augmentations": "Аугментация"}


# ---------- Снимок ----------

def _registries():
    from logic.character_changing.augmentations.augmentations import AUGMENTATION_REGISTRY
    from logic.character_changing.passives import PASSIVE_REGISTRY
    from logic.character_changing.talents import TALENT_REGISTRY
    return {"passives": PASSIVE_REGISTRY, "talents": TALENT_REGISTRY, "augmentations": AUGMENTATION_REGISTRY}


def _numbers(data: dict) -> dict:
    """Все числа и короткие значения: {ключ: [категория, название, значение]}."""
    defense = data.get("defense", {})
    out = {
        "name": [BIO, "Имя", data.get("name")],
        "unit_type": [BIO, "Тип персонажа", data.get("unit_type", "fixer")],
        "avatar": [BIO, "Аватар", data.get("avatar")],
        "level": [PROGRESS, "Уровень", data.get("level")],
        "total_xp": [PROGRESS, "Опыт", data.get("total_xp")],
        "rank": [PROGRESS, "Ранг", data.get("rank")],
        "status_rank": [PROGRESS, "Статус", data.get("memory", {}).get("status_rank")],
        "base_intellect": [STATS, "Интеллект", data.get("base_intellect")],
    }
    for group in ("attributes", "skills"):
        for key, value in data.get(group, {}).items():
            out[f"{group}.{key}"] = [STATS, STAT_NAMES.get(key, key), value]
    for group, unit in (("pct_mods", "%"), ("flat_mods", "ед.")):
        for key, value in data.get(group, {}).items():
            out[f"{group}.{key}"] = [STATS, f"{MOD_NAMES.get(key, key)}, {unit}", value]
    for group, label in (("hp_resists", "Базовое сопротивление HP"),
                         ("stagger_resists", "Базовое сопротивление выдержки")):
        for key, value in own_resists(defense, group).items():
            out[f"base_{group}.{key}"] = [GEAR, f"{label}, {DAMAGE_NAMES.get(key, key)}", value]
    for level, roll in data.get("level_rolls", {}).items():
        text = f"HP {roll.get('hp', 0)}, SP {roll.get('sp', 0)}" if isinstance(roll, dict) else str(roll)
        out[f"level_rolls.{level}"] = [PROGRESS, f"Бросок за уровень {level}", text]
    for who, relation in data.get("relationships", {}).items():
        items = relation.items() if isinstance(relation, dict) else [("", relation)]
        for key, value in items:
            if isinstance(value, (dict, list)):
                value = json.dumps(value, ensure_ascii=False, sort_keys=True)
            out[f"relationships.{who}.{key}"] = [BIO, f"Отношения с {who}: {key}".rstrip(": "), value]
    return out


def make_snapshot(data: dict, previous: dict = None) -> dict:
    """Снимок файла персонажа вместе с текстом его карт и способностей, чтобы заметить и их правки."""
    from core.library import Library
    from logic.armor_definitions import ARMOR_REGISTRY
    from logic.weapon_definitions import WEAPON_REGISTRY

    previous = previous or {}
    snapshot = {
        "numbers": _numbers(data),
        "money": [[m.get("amount", 0), m.get("reason", "")] for m in data.get("money_log", [])],
        "deck": list(data.get("deck", [])),
        "biography": data.get("biography", ""),
        "gear": {"weapon": data.get("defense", {}).get("weapon_id", "none"),
                 "armor": data.get("defense", {}).get("armor_id", "none")},
        "cards": {}, "abilities": {},
    }
    for kind in ABILITY_LISTS:
        snapshot[kind] = list(data.get(kind, []))

    for card_id in set(snapshot["deck"]):
        card = Library.get_card(card_id)
        if card.id != "unknown":
            snapshot["cards"][card_id] = json.loads(json.dumps(card.to_dict(), default=str))
        elif card_id in previous.get("cards", {}):  # Карты не загружены или файл сломан
            snapshot["cards"][card_id] = previous["cards"][card_id]

    def remember(key, obj):
        if obj is not None:
            snapshot["abilities"][key] = [str(getattr(obj, "name", key)), str(getattr(obj, "description", ""))]
        elif key in previous.get("abilities", {}):
            snapshot["abilities"][key] = previous["abilities"][key]

    for kind, registry in _registries().items():
        for ability_id in snapshot[kind]:
            remember(f"{kind}.{ability_id}", registry.get(ability_id))
    remember(f"weapon.{snapshot['gear']['weapon']}", WEAPON_REGISTRY.get(snapshot["gear"]["weapon"]))
    remember(f"armor.{snapshot['gear']['armor']}", ARMOR_REGISTRY.get(snapshot["gear"]["armor"]))
    return snapshot


# ---------- Сравнение ----------

def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _show(value):
    if value is None or value == "":
        return "пусто"
    if _is_number(value):
        return f"{round(value, 4):,}".replace(",", " ")
    return str(value)


def _direction(key, old, new):
    """1 усиление, -1 ослабление, 0 не определить. У сопротивлений меньше значит лучше."""
    old, new = old or 0, new or 0
    if key in ("rank",) or not (_is_number(old) and _is_number(new)) or old == new:
        return 0
    sign = 1 if new > old else -1
    return -sign if "resists" in key else sign


def _number_text(label, old, new):
    text = f"{label}: {_show(old)} → {_show(new)}"
    if _is_number(old) and _is_number(new):
        text += f" ({'+' if new > old else '−'}{_show(abs(new - old))})"
    return text


def _list_changes(old: list, new: list):
    """Что добавили и что убрали, с учётом повторов."""
    before, after = Counter(old), Counter(new)
    return list((after - before).items()), list((before - after).items())


def _die_text(die):
    text = f"{DAMAGE_NAMES.get(die.get('type'), die.get('type'))} {die.get('base_min')}-{die.get('base_max')}"
    return text + (" (контр)" if die.get("is_counter") else "")


def _card_changes(old: dict, new: dict):
    title = f"Карта «{new.get('name')}»"
    compact = lambda v: json.dumps(v, ensure_ascii=False, sort_keys=True)
    for key, label in (("name", "название"), ("tier", "ранг"), ("type", "тип")):
        if old.get(key) != new.get(key):
            yield f"{title}: {label} {_show(old.get(key))} → {_show(new.get(key))}", 0, None
    old_dice, new_dice = old.get("dice", []), new.get("dice", [])
    for i in range(max(len(old_dice), len(new_dice))):
        a = old_dice[i] if i < len(old_dice) else None
        b = new_dice[i] if i < len(new_dice) else None
        if a is None:
            yield f"{title}: добавлен кубик {i + 1}, {_die_text(b)}", 1, None
        elif b is None:
            yield f"{title}: убран кубик {i + 1}, {_die_text(a)}", -1, None
        else:
            if _die_text(a) != _die_text(b):
                power = lambda d: (d.get("base_min") or 0) + (d.get("base_max") or 0)
                yield (f"{title}: кубик {i + 1}, {_die_text(a)} → {_die_text(b)}",
                       _direction("die", power(a), power(b)), None)
            if a.get("scripts") != b.get("scripts"):
                yield (f"{title}: изменены эффекты кубика {i + 1}", 0,
                       [compact(a.get("scripts")), compact(b.get("scripts"))])
    if old.get("scripts") != new.get("scripts") or old.get("flags") != new.get("flags"):
        yield (f"{title}: изменены эффекты карты", 0,
               [compact([old.get("flags"), old.get("scripts")]), compact([new.get("flags"), new.get("scripts")])])
    if old.get("description") != new.get("description"):
        yield f"{title}: изменено описание", 0, [old.get("description", ""), new.get("description", "")]


def compare(old: dict, new: dict) -> list:
    """Список изменений между двумя снимками."""
    entries = []

    def add(category, text, direction=0, details=None, **extra):
        entry = {"category": category, "text": text, "direction": direction, **extra}
        if details:
            entry["details"] = details
        entries.append(entry)

    # Числа
    for key in list(new["numbers"]) + [k for k in old["numbers"] if k not in new["numbers"]]:
        category, label, _ = new["numbers"].get(key) or old["numbers"][key]
        a = old["numbers"].get(key, [None] * 3)[2]
        b = new["numbers"].get(key, [None] * 3)[2]
        # Новый навык в игре появляется у всех нулём, это не изменение персонажа
        if a == b or (not a and not b):
            continue
        # Первые журналы хранили действующие сопротивления под другим ключом
        if "resists." in key and (a is None or b is None):
            continue
        add(category, _number_text(label, a, b), _direction(key, a, b), key=key, label=label, old=a, new=b)

    # Деньги
    added, removed = _list_changes([tuple(m) for m in old["money"]], [tuple(m) for m in new["money"]])
    total = _show(sum(m[0] for m in new["money"]))
    for (amount, reason), count in added:
        for _ in range(count):
            sign = "+" if amount > 0 else ""
            add(MONEY, f"{sign}{_show(amount)} Ан: {reason or 'без описания'}. Всего {total} Ан")
    for (amount, reason), count in removed:
        for _ in range(count):
            add(MONEY, f"Удалена операция {_show(amount)} Ан: {reason or 'без описания'}. Всего {total} Ан")

    # Пассивки, таланты, аугментации
    def ability_name(key):
        ability = new["abilities"].get(key) or old["abilities"].get(key)
        return ability[0] if ability else key.split(".", 1)[1]

    for kind, label in ABILITY_LISTS.items():
        added, removed = _list_changes(old[kind], new[kind])
        for ability_id, _ in added:
            add(ABILITIES, f"{label} «{ability_name(f'{kind}.{ability_id}')}»: {'получен' if kind == 'talents' else 'получена'}", 1)
        for ability_id, _ in removed:
            add(ABILITIES, f"{label} «{ability_name(f'{kind}.{ability_id}')}»: {'убран' if kind == 'talents' else 'убрана'}", -1)

    # Колода
    def card_name(card_id):
        card = new["cards"].get(card_id) or old["cards"].get(card_id)
        return card.get("name") if card else card_id

    added, removed = _list_changes(old["deck"], new["deck"])
    for verb, items in (("добавлена", added), ("убрана", removed)):
        for card_id, count in items:
            add(DECK, f"Карта «{card_name(card_id)}»: {verb}" + (f" ×{count}" if count > 1 else ""))

    # Снаряжение
    for slot, label in (("weapon", "Оружие"), ("armor", "Броня")):
        a, b = old["gear"][slot], new["gear"][slot]
        if a != b:
            add(GEAR, f"{label}: {ability_name(f'{slot}.{a}')} → {ability_name(f'{slot}.{b}')}")

    # Правки самих карт и способностей, которые уже были у персонажа
    for card_id, card in new["cards"].items():
        if card_id in old["cards"] and old["cards"][card_id] != card:
            for text, direction, details in _card_changes(old["cards"][card_id], card):
                add(CARDS, text, direction, details)
    for key, (name, description) in new["abilities"].items():
        before = old["abilities"].get(key)
        if not before or before == [name, description]:
            continue
        category = GEAR if key.startswith(("weapon.", "armor.")) else ABILITIES
        if before[0] != name:
            add(category, f"«{before[0]}» теперь называется «{name}»")
        if before[1] != description:
            add(category, f"«{name}»: изменено описание", 0, [before[1], description])

    # Биография построчно: в ней часто ведут инвентарь
    if old["biography"] != new["biography"]:
        lines = lambda text: [line.strip() for line in text.splitlines() if line.strip()]
        added, removed = _list_changes(lines(old["biography"]), lines(new["biography"]))
        if added or removed:
            add(BIO, "Изменена биография", 0,
                ["\n".join(line for line, _ in removed), "\n".join(line for line, _ in added)])
    return entries


# ---------- Файл журнала ----------

def history_path(unit_path: str) -> str:
    folder, filename = os.path.split(unit_path)
    return os.path.join(folder, HISTORY_DIR, filename)


def _write(path, history):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(history, f, indent=1, ensure_ascii=False)
    os.replace(tmp, path)


def _set_aside(path, mark):
    """Убирает журнал с дороги, не удаляя его."""
    if os.path.exists(path):
        os.replace(path, f"{path}.{mark}-{datetime.now():%Y%m%d%H%M%S%f}")


def load_history(unit_path: str) -> dict:
    path = history_path(unit_path)
    if not os.path.exists(path):
        return {"snapshot": None, "entries": []}
    try:
        with open(path, "r", encoding="utf-8") as f:
            history = json.load(f)
        if isinstance(history.get("entries"), list) and "snapshot" in history:
            return history
        raise ValueError("не похоже на журнал")
    except (ValueError, AttributeError) as e:
        logger.log(f"❌ Broken history {path}: {e}", LogLevel.NORMAL, "System")
        _set_aside(path, "broken")
        return {"snapshot": None, "entries": []}


def _append(entries, change, source, now):
    """Добавляет запись. Правки одного числа подряд склеивает, возврат к исходному убирает."""
    if "key" in change:
        for i in range(len(entries) - 1, -1, -1):
            last = entries[i]
            if now - datetime.strptime(last["time"], TIME_FORMAT) > MERGE_WINDOW:
                break
            if last.get("key") != change["key"]:
                continue
            if last["source"] != source or last["new"] != change["old"]:
                break
            entries.pop(i)
            if last["old"] == change["new"]:
                return
            change = {**change, "old": last["old"],
                      "text": _number_text(change["label"], last["old"], change["new"]),
                      "direction": _direction(change["key"], last["old"], change["new"])}
            break
    entries.append({"time": now.strftime(TIME_FORMAT), "source": source, **change})


def sync(unit_path: str, source: str = SOURCE_OUTSIDE, now: datetime = None):
    """Сравнивает файл персонажа с последним снимком и дописывает изменения. Ошибка журнала не мешает игре."""
    try:
        if not os.path.exists(unit_path):
            return
        with open(unit_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        history = load_history(unit_path)
        old = history["snapshot"]
        new = json.loads(json.dumps(make_snapshot(data, old)))
        if old == new:
            return
        now = now or datetime.now()
        if old is None:
            history["entries"].append({
                "time": now.strftime(TIME_FORMAT), "source": SOURCE_START, "category": NOTE, "direction": 0,
                "text": f"Журнал начат: уровень {_show(data.get('level'))}, опыт {_show(data.get('total_xp'))}, "
                        f"денег {_show(sum(m[0] for m in new['money']))} Ан"})
        else:
            for change in compare(old, new):
                _append(history["entries"], change, source, now)
        history["snapshot"] = new
        _write(history_path(unit_path), history)
    except Exception as e:
        logger.log(f"❌ History not updated for {unit_path}: {e}", LogLevel.NORMAL, "System")


def add_note(unit_path: str, text: str):
    """Заметка от руки, например причина нерфа."""
    sync(unit_path)
    history = load_history(unit_path)
    history["entries"].append({"time": datetime.now().strftime(TIME_FORMAT), "source": SOURCE_NOTE,
                               "category": NOTE, "direction": 0, "text": text.strip()})
    _write(history_path(unit_path), history)


def move(old_unit_path: str, new_unit_path: str):
    """Журнал переезжает вслед за переименованным персонажем."""
    old, new = history_path(old_unit_path), history_path(new_unit_path)
    if not os.path.exists(old) or os.path.normcase(os.path.abspath(old)) == os.path.normcase(os.path.abspath(new)):
        return
    _set_aside(new, "old")
    os.replace(old, new)


def retire(unit_path: str):
    """Персонаж удалён: журнал остаётся на диске, но новому тёзке не достанется."""
    try:
        _set_aside(history_path(unit_path), "deleted")
    except OSError as e:
        logger.log(f"❌ History not retired for {unit_path}: {e}", LogLevel.NORMAL, "System")
