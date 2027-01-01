import json
import os
import tempfile
import unittest
from unittest.mock import patch

from core.card import Card
from core.library import Library
from core.unit.naming import ensure_unique_names, unique_unit_name
from core.unit.unit import Unit
from core.unit.unit_library import UNNAMED, UnitLibrary


class TestUniqueNames(unittest.TestCase):
    def test_free_number_is_used_after_removal(self):
        """Были Rat, Rat 2, Rat 3; первого удалили: новый не должен стать вторым «Rat 3»."""
        self.assertEqual(unique_unit_name("Rat", ["Rat 2", "Rat 3"]), "Rat")
        self.assertEqual(unique_unit_name("Rat", ["Rat", "Rat 3"]), "Rat 2")

    def test_similar_prefix_is_not_a_namesake(self):
        self.assertEqual(unique_unit_name("Rat", ["Ratcatcher"]), "Rat")

    def test_namesakes_from_old_save_are_renamed(self):
        units = [Unit(name=n) for n in ("Rat", "Rat", "Rat 2", "Rat")]
        ensure_unique_names(units)
        self.assertEqual([u.name for u in units], ["Rat", "Rat 3", "Rat 2", "Rat 4"])


class TempDirCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name

    def write(self, name, data):
        with open(os.path.join(self.dir, name), "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)

    def read(self, name):
        with open(os.path.join(self.dir, name), encoding="utf-8") as f:
            return json.load(f)


class TestUnitLibrary(TempDirCase):
    def setUp(self):
        super().setUp()
        for attr, value in (("DATA_PATH", self.dir), ("_roster", {}), ("_files", {}), ("load_errors", [])):
            p = patch.object(UnitLibrary, attr, value)
            p.start()
            self.addCleanup(p.stop)

    def test_old_numeric_stored_dice(self):
        self.write("Denis.json", {"name": "Denis", "stored_dice": 0})
        self.assertEqual(UnitLibrary.load_all()["Denis"].stored_dice, [])

    def test_broken_file_is_reported(self):
        self.write("bad.json", {"name": "Bad", "attributes": 5})
        self.assertEqual(UnitLibrary.load_all(), {})
        self.assertEqual(UnitLibrary.load_errors[0][0], "bad.json")

    def test_nameless_unit_can_be_renamed(self):
        self.write(".json", {"name": ""})
        unit = UnitLibrary.load_all()[UNNAMED]
        self.assertTrue(UnitLibrary.rename_unit(unit, "Юэ"))
        self.assertEqual([f for f in os.listdir(self.dir) if f.endswith(".json")], ["Юэ.json"])

    def test_empty_name_is_not_saved(self):
        self.assertFalse(UnitLibrary.save_unit(Unit(name=" ")))
        self.assertEqual(os.listdir(self.dir), [])

    def test_rename_does_not_overwrite_another_unit(self):
        self.write("A_B.json", {"name": "A_B"})
        self.write("C.json", {"name": "C"})
        unit = UnitLibrary.load_all()["C"]
        self.assertFalse(UnitLibrary.rename_unit(unit, "A B"))
        self.assertEqual(unit.name, "C")
        self.assertEqual(sorted(os.listdir(self.dir)), ["A_B.json", "C.json"])


class TestCardLibrary(TempDirCase):
    def setUp(self):
        super().setUp()
        for target, attr, value in ((Library, "_cards", {}), (Library, "_sources", {}),
                                    (Library, "duplicate_ids", {})):
            p = patch.object(target, attr, value)
            p.start()
            self.addCleanup(p.stop)

    def test_duplicates_are_reported_and_last_file_wins(self):
        self.write("Zaf.json", {"cards": [{"id": "x", "name": "new"}]})
        self.write("adam.json", {"cards": [{"id": "x", "name": "old"}]})
        Library.load_all(self.dir)
        self.assertEqual(Library.get_card("x").name, "new")
        self.assertEqual(Library.duplicate_ids, {"x": ["adam.json", "Zaf.json"]})


class TestMechanicsSignatures(unittest.TestCase):
    def test_incoming_damage_handlers_accept_log_list(self):
        """Урон по рассудку передаёт log_list: обработчик без него ронял бой."""
        import inspect
        from logic.character_changing.augmentations.augmentations import AUGMENTATION_REGISTRY
        from logic.character_changing.passives import PASSIVE_REGISTRY
        from logic.character_changing.talents import TALENT_REGISTRY
        from logic.statuses.status_definitions import STATUS_REGISTRY

        for registry in (PASSIVE_REGISTRY, TALENT_REGISTRY, AUGMENTATION_REGISTRY, STATUS_REGISTRY):
            for key, mech in registry.items():
                handler = getattr(mech, "modify_incoming_damage", None)
                if handler is None:
                    continue
                with self.subTest(key):
                    inspect.signature(handler).bind(None, 1, damage_type="sp", log_list=[])


if __name__ == "__main__":
    unittest.main()
