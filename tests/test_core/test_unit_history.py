"""Журнал изменений персонажа."""
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

from core.card import Card
from core.dice import Dice
from core.enums import DiceType
from core.library import Library
from core.unit import unit_history as uh
from core.unit.unit import Unit
from core.unit.unit_library import UnitLibrary


class TestUnitHistory(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for target, values in ((UnitLibrary, {"DATA_PATH": tmp.name, "_roster": {}, "_files": {}}),
                               (Library, {"_cards": {}})):
            p = patch.multiple(target, **values)
            p.start()
            self.addCleanup(p.stop)
        self.dir = tmp.name
        Library.register(self.card(3, 7))
        self.unit = Unit(name="Тест")
        self.unit.deck = ["c1"]
        self.save()

    @staticmethod
    def card(low, high):
        return Card(name="Удар", id="c1", dice_list=[Dice(low, high, DiceType.SLASH)])

    def save(self):
        self.assertTrue(UnitLibrary.save_unit(self.unit))

    def entries(self, name="Тест"):
        return uh.load_history(UnitLibrary.path_of(name))["entries"]

    def texts(self, name="Тест"):
        return [e["text"] for e in self.entries(name)[1:]]  # Первая запись: «Журнал начат»

    def test_first_save_starts_journal(self):
        self.assertEqual([e["source"] for e in self.entries()], ["start"])
        self.save()
        self.assertEqual(len(self.entries()), 1)

    def test_first_change_of_existing_unit_is_not_lost(self):
        os.remove(uh.history_path(UnitLibrary.path_of("Тест")))
        self.unit.level = 5
        self.save()
        self.assertEqual(self.texts(), ["Уровень: 1 → 5 (+4)"])

    def test_money_passives_deck_and_gear(self):
        self.unit.money_log.append({"amount": -1500, "reason": "Платье"})
        self.unit.passives.append("axis_unity")
        self.unit.deck = []
        self.unit.weapon_id = "workshop_pistol"
        self.save()
        self.assertEqual(self.texts(), [
            "-1 500 Ан: Платье. Всего -1 500 Ан",
            "Пассивка «Единство Тела, Души и Разума»: получена",
            "Карта «Удар»: убрана",
            "Оружие: Без оружия → Пистолет Мастерской"])

    def test_same_payment_twice_gives_two_entries(self):
        self.unit.money_log += [{"amount": 5, "reason": "а"}] * 2
        self.save()
        self.assertEqual(len(self.texts()), 2)

    def test_clicks_are_merged_and_undo_disappears(self):
        for value in (1, 2, 3):
            self.unit.attributes["strength"] = value
            self.save()
        self.assertEqual(self.texts(), ["Сила: 0 → 3 (+3)"])
        self.unit.attributes["strength"] = 0
        self.save()
        self.assertEqual(self.texts(), [])

    def test_old_change_is_not_merged(self):
        path = UnitLibrary.path_of("Тест")
        self.unit.level = 2
        self.save()
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        data["level"] = 1
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        uh.sync(path, uh.SOURCE_APP, now=datetime.now() + timedelta(hours=1))
        self.assertEqual([e.get("direction") for e in self.entries()[1:]], [1, -1])

    def test_edit_outside_of_app_is_marked(self):
        path = UnitLibrary.path_of("Тест")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        data["total_xp"] = 100
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        uh.sync(path)
        self.assertEqual((self.entries()[-1]["source"], self.texts()), ("outside", ["Опыт: 0 → 100 (+100)"]))

    def test_card_nerf_is_noticed(self):
        Library.register(self.card(2, 4))
        uh.sync(UnitLibrary.path_of("Тест"))
        self.assertEqual(self.texts(), ["Карта «Удар»: кубик 1, режущий 3-7 → режущий 2-4"])
        self.assertEqual(self.entries()[-1]["direction"], -1)

    def test_missing_card_library_changes_nothing(self):
        Library._cards.clear()
        uh.sync(UnitLibrary.path_of("Тест"))
        Library.register(self.card(3, 7))
        uh.sync(UnitLibrary.path_of("Тест"))
        self.assertEqual(self.texts(), [])

    def test_battle_state_is_ignored(self):
        self.unit.current_hp = 1
        self.unit.add_status("bind", 3)
        self.unit.card_cooldowns = {"c1": 2}
        self.save()
        self.assertEqual(self.texts(), [])

    def test_biography_lines(self):
        self.unit.biography = "верёвка\nочки"
        self.save()
        self.unit.biography = "очки\nлук"
        self.save()
        self.assertEqual(self.entries()[-1]["details"], ["верёвка", "лук"])

    def test_rename_keeps_journal_and_delete_retires_it(self):
        self.unit.level = 3
        self.save()
        self.assertTrue(UnitLibrary.rename_unit(self.unit, "Новый"))
        self.assertEqual(self.texts("Новый"), ["Уровень: 1 → 3 (+2)", "Имя: Тест → Новый"])
        UnitLibrary.delete_unit("Новый")
        self.assertEqual(self.entries("Новый"), [])
        kept = os.listdir(os.path.join(self.dir, uh.HISTORY_DIR))
        self.assertEqual(len(kept), 1)
        self.assertIn(".deleted-", kept[0])

    def test_broken_journal_does_not_stop_saving(self):
        path = uh.history_path(UnitLibrary.path_of("Тест"))
        with open(path, "w", encoding="utf-8") as f:
            f.write("{")
        self.unit.level = 9
        self.save()
        self.assertEqual(len(self.entries()), 2)
        self.assertEqual(len(os.listdir(os.path.dirname(path))), 2)

    def test_note(self):
        uh.add_note(UnitLibrary.path_of("Тест"), " понизили удар ")
        self.assertEqual(self.texts(), ["понизили удар"])


if __name__ == "__main__":
    unittest.main()
