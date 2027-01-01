from dataclasses import dataclass

@dataclass
class Resistances:
    slash: float = 1.0
    pierce: float = 1.0
    blunt: float = 1.0

    def to_dict(self):
        return {"slash": self.slash, "pierce": self.pierce, "blunt": self.blunt}

    @classmethod
    def from_dict(cls, data: dict):
        if not data: return cls()
        return cls(
            slash=data.get("slash", 1.0),
            pierce=data.get("pierce", 1.0),
            blunt=data.get("blunt", 1.0)
        )


def worn_armor(armor_id):
    """Надетая броня из реестра. «Без брони» и неизвестный id дают None."""
    from logic.armor_definitions import ARMOR_REGISTRY
    return ARMOR_REGISTRY.get(armor_id) if armor_id and armor_id != "none" else None


def own_resists(defense: dict, kind: str) -> dict:
    """
    Базовые (свои) сопротивления персонажа из блока defense его файла, kind: hp_resists или stagger_resists.
    В старых файлах отдельного поля нет: там лежат либо свои числа, либо копия чисел брони.
    """
    saved = defense.get(f"base_{kind}")
    if saved is None:
        saved = defense.get(kind) or {}
        armor = worn_armor(defense.get("armor_id"))
        if armor and Resistances.from_dict(saved) == Resistances.from_dict(getattr(armor, kind)):
            saved = {}
    return Resistances.from_dict(saved).to_dict()
