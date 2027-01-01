"""Таланты «Встроенная броня»: работают без брони, не копятся и переживают загрузку."""
import unittest

from core.unit.unit import Unit

OWN = {"slash": 1.8, "pierce": 0.8, "blunt": 0.3}


class TestNakedDefense(unittest.TestCase):
    def unit(self, *talents, armor="none"):
        return Unit.from_dict({"name": "Тест", "talents": list(talents),
                               "defense": {"armor_id": armor, "base_hp_resists": OWN}})

    def check(self, unit, slash, pierce, blunt):
        for _ in range(3):  # Пересчёт и загрузка ничего не накапливают
            self.assertEqual(unit.hp_resists.to_dict(), {"slash": slash, "pierce": pierce, "blunt": blunt})
            self.assertEqual(unit.base_hp_resists.to_dict(), OWN)
            unit.recalculate_stats()
            unit = Unit.from_dict(unit.to_dict())

    def test_first_level_caps_at_one(self):
        self.check(self.unit("naked_defense"), 1.0, 0.8, 0.3)

    def test_armor_turns_talent_off(self):
        self.check(self.unit("naked_defense", "naked_defense_2", armor="standard_fixer_kriser"), 1.5, 1.5, 1.5)

    def test_next_levels_lower_but_not_below_half(self):
        self.check(self.unit("naked_defense", "naked_defense_2"), 0.75, 0.8, 0.3)
        self.check(self.unit("naked_defense", "naked_defense_2", "naked_defense_3"), 0.5, 0.55, 0.3)

    def test_without_talent_nothing_changes(self):
        self.check(self.unit(), 1.8, 0.8, 0.3)

    def test_message_at_combat_start(self):
        for armor, count in (("none", 1), ("heavy_armor", 0)):
            log = []
            unit = self.unit("naked_defense", armor=armor)
            unit.trigger_mechanics("on_combat_start", unit, log.append, enemies=[], allies=[])
            self.assertEqual(len([m for m in log if "Встроенная" in m]), count)


if __name__ == "__main__":
    unittest.main()
