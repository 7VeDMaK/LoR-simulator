"""Уникальные имена бойцов: бой различает юнитов по имени, поэтому тёзок быть не должно."""


def unique_unit_name(base_name: str, existing_names) -> str:
    """Возвращает base_name или первый свободный вариант вида «Имя 2», «Имя 3»."""
    taken = set(existing_names)
    if base_name not in taken:
        return base_name

    number = 2
    while f"{base_name} {number}" in taken:
        number += 1
    return f"{base_name} {number}"


def ensure_unique_names(units) -> list:
    """Переименовывает повторных тёзок на месте. Возвращает пары (старое имя, новое имя)."""
    units = list(units)
    all_names = {u.name for u in units}
    seen = set()
    renamed = []

    for unit in units:
        if unit.name in seen:
            old_name = unit.name
            unit.name = unique_unit_name(old_name, all_names)
            all_names.add(unit.name)
            renamed.append((old_name, unit.name))
        seen.add(unit.name)
    return renamed
