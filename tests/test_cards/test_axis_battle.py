"""Аксис Мунди и Экс Машинариум: проверка карт и пассивок на настоящем движке."""
import copy
import json
import unittest
from unittest.mock import patch

import streamlit as st

from core.card import Card
from core.dice import Dice
from core.enums import DiceType
from core.library import Library
from core.unit.unit import Unit
from core.unit.unit_library import UnitLibrary
from logic.battle_flow.clash.clash import process_clash
from logic.battle_flow.onesided.onesided import process_onesided
from logic.character_changing.passives.axis_passives import PassivePseudoProtagonist
from logic.clash import ClashSystem
from logic.statuses.status_manager import StatusManager

BUFFS = ("attack_power_up", "endurance", "haste")
DEBUFFS = ("attack_power_down", "vulnerable", "bind")
EX = "Экс Машинариум"


class AxisBattleCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        Library.load_all()
        cls.roster = UnitLibrary.load_all()

    def setUp(self):
        self.axis = copy.deepcopy(self.roster["Аксис Мунди"])
        self.axis._status_effects, self.axis.memory, self.axis.talents = {}, {}, []
        self.axis.recalculate_stats()
        self.axis.current_hp, self.axis.current_stagger = self.axis.max_hp, self.axis.max_stagger
        self.enemy = self.dummy("Враг")
        self.left, self.right = [self.axis], [self.enemy]
        for key, value in {"team_left": self.left, "team_right": self.right, "roster": self.roster}.items():
            st.session_state[key] = value
        self.addCleanup(lambda: [st.session_state.pop(k, None) for k in ("team_left", "team_right", "roster")])
        self.engine = ClashSystem()

    @staticmethod
    def dummy(name):
        unit = Unit(name=name)
        unit.base_hp = 3000
        unit.recalculate_stats()
        unit.current_hp, unit.current_stagger = unit.max_hp, unit.max_stagger
        return unit

    def play(self, card_id):
        self.axis.current_card = Library.get_card(card_id)
        self.enemy.current_card = None
        return process_onesided(self.engine, self.axis, self.enemy, "t", 5, 5)

    def clash(self, card_id, enemy_roll, dice=3):
        self.axis.current_card = Library.get_card(card_id)
        self.enemy.current_card = Card(name="d", id="d", dice_list=[
            Dice(enemy_roll, enemy_roll, DiceType.SLASH) for _ in range(dice)])
        self.axis.current_hp, self.axis.current_stagger = self.axis.max_hp, self.axis.max_stagger
        return process_clash(self.engine, self.axis, self.enemy, "t", True, 5, 5)

    def values(self, unit, names):
        return tuple(unit.get_status(n) for n in names)


class TestUnityPassive(AxisBattleCase):
    def give(self, unit, names, amount, duration=2):
        for name in names:
            unit.add_status(name, amount, duration=duration)

    def test_plus_one_on_top(self):
        for amount in (1, 3, 6):
            self.axis._status_effects, self.enemy._status_effects = {}, {}
            self.give(self.axis, BUFFS, amount)
            self.give(self.enemy, DEBUFFS, amount)
            self.assertEqual(self.values(self.axis, BUFFS), (amount + 1,) * 3)
            self.assertEqual(self.values(self.enemy, DEBUFFS), (amount + 1,) * 3)

    def test_bonus_survives_refresh_every_round(self):
        for rnd in range(6):
            self.give(self.axis, BUFFS, 1)
            self.assertEqual(self.values(self.axis, BUFFS), ((2,) * 3 if rnd == 0 else (3,) * 3))
            StatusManager.process_turn_end(self.axis)
            self.axis.trigger_mechanics("on_round_start", self.axis, None, enemies=self.right, allies=self.left)

    def test_bonus_leaves_with_broken_triad(self):
        self.give(self.axis, BUFFS[:2], 1, duration=3)
        self.give(self.axis, BUFFS[2:], 1, duration=1)
        self.assertEqual(self.values(self.axis, BUFFS), (2, 2, 2))
        StatusManager.process_turn_end(self.axis)
        self.axis.trigger_mechanics("on_round_start", self.axis, None, enemies=self.right, allies=self.left)
        self.assertEqual(self.values(self.axis, BUFFS), (1, 1, 0))

    def test_dead_axis_gives_nothing(self):
        self.give(self.enemy, DEBUFFS, 2)
        self.axis.current_hp = 0
        self.axis.trigger_mechanics("on_round_start", self.axis, None, enemies=self.right, allies=self.left)
        self.assertEqual(self.values(self.enemy, DEBUFFS), (2, 2, 2))


class TestAxisCards(AxisBattleCase):
    def test_three_weapons_build_debuff_triad(self):
        for card in ("axis_sword_glory", "axis_spear_determination", "axis_fist_justice"):
            self.play(card)
        self.assertEqual(self.values(self.enemy, DEBUFFS), (2, 2, 2))
        self.assertEqual(self.enemy.get_status("weakness"), 0)

    def test_min_effort_works_next_turn(self):
        self.clash("axis_min_effort", 99)
        self.assertEqual(self.values(self.axis, BUFFS), (0, 0, 0))
        StatusManager.process_turn_end(self.axis)
        self.assertEqual(self.values(self.axis, BUFFS), (2, 2, 2))  # 1 + бонус пассивки

    def test_plot_armor_spends_wincon_on_every_clash(self):
        for enemy_roll in (1, 99):
            self.enemy._status_effects = {}
            self.enemy.add_status("win_condition", 5, duration=99)
            self.clash("axis_plot_armor", enemy_roll)
            self.assertEqual(self.enemy.get_status("win_condition"), 2, enemy_roll)
            self.assertGreaterEqual(self.enemy.get_status("bind"), 6)

    def test_ex_machina_spends_wincon_and_buffs_ally(self):
        self.enemy.add_status("win_condition", 1, duration=99)
        self.clash("axis_ex_machina", 1)
        ally = self.left[1]
        self.assertEqual(self.enemy.get_status("win_condition"), 0)
        self.assertEqual(self.values(ally, BUFFS), (4, 4, 4))  # 3 + бонус пассивки
        self.assertEqual(self.values(self.axis, BUFFS), (0, 0, 0))

    def test_ex_machina_third_die_gives_three(self):
        for die in Library.get_card("axis_ex_machina").dice_list:
            statuses = die.scripts["on_clash"][0]["params"]["apply_status"]
            self.assertEqual(sorted(statuses), sorted(BUFFS))

    def test_minor_setbacks_shares_plain_block(self):
        self.play("axis_minor_setbacks")
        self.play("axis_sword_glory")
        block, first = self.axis.current_card.dice_list[:2]
        self.assertEqual((block.dtype, block.min_val, block.max_val, block.scripts), (DiceType.BLOCK, 3, 6, {}))
        self.assertEqual(first.dtype, DiceType.SLASH)
        self.play("axis_minor_setbacks")
        self.assertEqual([d.dtype.name for d in self.axis.current_card.dice_list],
                         ["BLOCK", "SLASH", "SLASH", "PIERCE", "BLUNT"])

    def test_unity_chain_survives_save(self):
        self.play("axis_sword_glory")
        state = json.loads(json.dumps(self.axis.get_dynamic_state(), default=str))
        self.axis.apply_dynamic_state(state)
        self.play("axis_fist_justice")
        self.assertEqual([d.dtype.name for d in self.axis.current_card.dice_list], ["SLASH", "BLUNT", "BLUNT"])

    def test_old_save_with_broken_chain_does_not_crash(self):
        self.axis.memory["unity_chain"] = ["Dice(min_val=1, max_val=2)"]
        self.play("axis_sword_glory")
        self.assertEqual(len(self.axis.current_card.dice_list), 2)


class TestEx(AxisBattleCase):
    def test_only_one_and_replaced_after_death(self):
        self.play("axis_ex_machina")
        first = self.left[1]
        self.play("axis_ex_machina")
        self.assertEqual(self.left, [self.axis, first])
        first.current_hp = 0
        self.assertTrue(first.is_dead())
        self.play("axis_ex_machina")
        self.assertEqual(len(self.left), 2)
        self.assertIsNot(self.left[1], first)
        self.assertFalse(self.left[1].is_dead())

    def test_leaves_on_reset(self):
        from ui.simulator.logic.step_func import reset_game
        self.play("axis_ex_machina")
        reset_game()
        self.assertEqual([u.name for u in self.left], ["Аксис Мунди"])


class TestProtagonistXp(AxisBattleCase):
    def test_xp_equals_roll(self):
        before = self.axis.total_xp
        with patch("streamlit.toast"):
            PassivePseudoProtagonist().on_skill_check(self.axis, 7, "engineering")
            PassivePseudoProtagonist().on_luck_check(self.axis, 50)
        self.assertEqual(self.axis.total_xp - before, 57)


if __name__ == "__main__":
    unittest.main()
