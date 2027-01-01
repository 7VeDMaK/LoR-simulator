"""Правила RP, утверждённые Алексеем 2027-01-01: проверка на настоящем движке."""
import unittest

from core.card import Card
from core.dice import Dice
from core.enums import DiceType
from core.unit.unit import Unit
from logic.battle_flow.clash.clash import process_clash
from logic.battle_flow.mass_attack import process_mass_attack
from logic.battle_flow.onesided.onesided import process_onesided
from logic.clash import ClashSystem
from logic.statuses.common import BurnStatus

SLASH, BLOCK = DiceType.SLASH, DiceType.BLOCK


def make_unit(name, hp=1000, **skills):
    unit = Unit(name=name)
    unit.base_hp = hp
    unit.skills.update(skills)
    unit.recalculate_stats()
    unit.current_hp, unit.current_stagger = unit.max_hp, unit.max_stagger
    return unit


def make_card(*dice, **kwargs):
    return Card(name="Test", id="rp_test", dice_list=[Dice(v, v, t) for v, t in dice], **kwargs)


def lost_hp(unit):
    return unit.max_hp - unit.current_hp


class TestBleed(unittest.TestCase):
    def setUp(self):
        self.engine = ClashSystem()

    def clash(self, stacks, atk, block=5):
        a, d = make_unit("A"), make_unit("D")
        a.add_status("bleed", stacks, duration=5)
        a.current_card, d.current_card = make_card((atk, SLASH)), make_card((block, BLOCK))
        process_clash(self.engine, a, d, "t", True, 5, 5)
        return lost_hp(a), a.get_status("bleed")

    def test_hit_and_blocked_are_the_same(self):
        for stacks, left in ((1, 0), (2, 1), (5, 3), (10, 6)):
            self.assertEqual(self.clash(stacks, atk=9), (stacks, left))
            self.assertEqual(self.clash(stacks, atk=2), (stacks, left))

    def test_block_does_not_bleed(self):
        a, d = make_unit("A"), make_unit("D")
        d.add_status("bleed", 5, duration=5)
        a.current_card, d.current_card = make_card((2, SLASH)), make_card((5, BLOCK))
        process_clash(self.engine, a, d, "t", True, 5, 5)
        self.assertEqual((lost_hp(d), d.get_status("bleed")), (0, 5))

    def test_onesided_bleeds_per_die(self):
        a, d = make_unit("A"), make_unit("D")
        a.add_status("bleed", 5, duration=5)
        a.current_card = make_card((4, SLASH), (4, SLASH))
        process_onesided(self.engine, a, d, "t", 5, 5)
        self.assertEqual((lost_hp(a), a.get_status("bleed")), (5 + 3, 2))

    def test_unchangeable_card_still_bleeds(self):
        a, d = make_unit("A"), make_unit("D")
        a.add_status("bleed", 5, duration=5)
        a.current_card = make_card((4, SLASH), flags=["unchangeable"])
        process_onesided(self.engine, a, d, "t", 5, 5)
        self.assertEqual(lost_hp(a), 5)

    def test_mass_attack_bleeds_once_per_die(self):
        for card_type in ("Mass Summation", "Mass Individual"):
            a, targets = make_unit("A"), [make_unit("D1"), make_unit("D2"), make_unit("D3")]
            a.add_status("bleed", 5, duration=5)
            a.current_card = make_card((4, SLASH), card_type=card_type)
            process_mass_attack(self.engine, {"source": a, "slot_data": {}}, targets, "t", set())
            self.assertEqual((lost_hp(a), a.get_status("bleed")), (5, 3), card_type)


class TestRupture(unittest.TestCase):
    def test_attack_triggers(self):
        a, d = make_unit("A"), make_unit("D")
        d.add_status("rupture", 5, duration=99)
        a.current_card = make_card((4, SLASH))
        process_onesided(ClashSystem(), a, d, "t", 5, 5)
        self.assertEqual((lost_hp(d), d.get_status("rupture")), (4 + 5, 3))

    def test_block_does_not_trigger(self):
        a, d = make_unit("A"), make_unit("D")
        a.add_status("rupture", 5, duration=99)
        a.current_card, d.current_card = make_card((2, SLASH)), make_card((6, BLOCK))
        process_clash(ClashSystem(), a, d, "t", True, 5, 5)
        self.assertLess(a.current_stagger, a.max_stagger)
        self.assertEqual((lost_hp(a), a.get_status("rupture")), (0, 5))

    def test_burn_does_not_trigger(self):
        u = make_unit("U")
        u.add_status("rupture", 6, duration=99)
        u.add_status("burn", 4, duration=99)
        BurnStatus().on_round_end(u, stack=4)
        self.assertEqual((lost_hp(u), u.get_status("rupture")), (4, 6))


class TestSkills(unittest.TestCase):
    def test_shields_round_up(self):
        for level, bonus in ((0, 0), (2, 0), (3, 1), (6, 2), (9, 3), (12, 4), (15, 4)):
            self.assertEqual(make_unit("U", shields=level).modifiers["power_block"]["flat"], bonus, level)

    def test_willpower_minimum(self):
        # Здоровье 20 -> база выдержки 10, уровень силы воли даёт не меньше +1
        for level, stagger in ((0, 10), (1, 11), (5, 15), (30, 40)):
            self.assertEqual(make_unit("U", hp=20, willpower=level).max_stagger, stagger, level)
        # База 500: работает процент
        self.assertEqual(make_unit("U", hp=1000, willpower=10).max_stagger, 550)

    def test_speed_30(self):
        self.assertEqual(make_unit("U", speed=30).computed_speed_dice, [(6, 9)] * 3 + [(1, 4)])


if __name__ == "__main__":
    unittest.main()
