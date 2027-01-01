"""Базовые сопротивления персонажа и надетая броня."""
import unittest

from core.unit.unit import Unit
from logic.armor_definitions import ARMOR_REGISTRY

OWN = {"slash": 0.7, "pierce": 0.7, "blunt": 2.0}
ONES = {"slash": 1.0, "pierce": 1.0, "blunt": 1.0}


def load(**defense):
    return Unit.from_dict({"name": "Тест", "defense": defense})


class TestResists(unittest.TestCase):
    def test_own_resists_work_without_armor_and_survive_saving(self):
        for armor_id in ("none", None, "нет такой"):
            unit = load(armor_id=armor_id, hp_resists=OWN)
            for _ in range(3):
                self.assertEqual(unit.hp_resists.to_dict(), OWN)
                unit = Unit.from_dict(unit.to_dict())

    def test_armor_wins_and_own_return_after_it_is_removed(self):
        unit = load(armor_id="standard_fixer_suit", hp_resists=OWN)
        self.assertEqual(unit.hp_resists.to_dict(), ONES)
        unit = Unit.from_dict(unit.to_dict())
        unit.armor_id = "heavy_armor"
        unit.apply_resists()
        self.assertEqual(unit.hp_resists.to_dict(), ARMOR_REGISTRY["heavy_armor"].hp_resists)
        self.assertEqual(unit.stagger_resists.to_dict(), ARMOR_REGISTRY["heavy_armor"].stagger_resists)
        unit = Unit.from_dict(unit.to_dict())
        unit.armor_id = "none"
        unit.apply_resists()
        self.assertEqual(unit.hp_resists.to_dict(), OWN)
        self.assertEqual(unit.stagger_resists.to_dict(), ONES)

    def test_old_file_with_copy_of_armor_numbers_has_plain_base(self):
        armor = ARMOR_REGISTRY["standard_donel"]
        unit = load(armor_id="standard_donel", hp_resists=dict(armor.hp_resists))
        self.assertEqual(unit.hp_resists.to_dict(), armor.hp_resists)
        self.assertEqual(unit.base_hp_resists.to_dict(), ONES)

    def test_change_in_battle_does_not_touch_base_or_armor(self):
        unit = load(armor_id="heavy_armor", base_hp_resists=OWN)
        unit.hp_resists.slash = 0.1
        self.assertEqual(unit.base_hp_resists.to_dict(), OWN)
        self.assertEqual(ARMOR_REGISTRY["heavy_armor"].hp_resists["slash"], 0.7)
        self.assertEqual(Unit.from_dict(unit.to_dict()).hp_resists.slash, 0.7)


if __name__ == "__main__":
    unittest.main()
