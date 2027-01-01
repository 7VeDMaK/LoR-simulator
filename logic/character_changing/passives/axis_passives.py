from core.logging import logger, LogLevel
from logic.character_changing.passives.base_passive import BasePassive


class PassiveAxisUnity(BasePassive):
    id = "axis_unity"
    name = "Единство Тела, Души и Разума"
    description = (
        "Пока Аксис на поле боя:\n"
        "- Если на персонаже есть Сила, Стойкость и Спешка (мин 1): +1 ко всем этим эффектам.\n"
        "- Если на персонаже есть Слабость, Рассредоточенность и Связывание (мин 1): +1 ко всем этим эффектам.\n"
        "Бонус накладывается поверх (3/3/3 -> 4/4/4) и держится, пока тройка собрана."
    )
    is_active_ability = False

    TRIADS = (
        ("attack_power_up", "endurance", "haste"),
        ("attack_power_down", "vulnerable", "bind"),
    )
    # Пометка на порции статуса: её выдала пассивка, в расчёте тройки она не участвует
    BONUS_MARK = "axis_bonus"

    def _evaluate_triad(self, target, active=True):
        """
        Пересчитывает бонус заново: снимает старый и, если тройка собрана своими статусами,
        кладёт +1 поверх каждого. Сколько раз ни вызывай, бонус всегда ровно один.
        """
        effects = getattr(target, "_status_effects", None) if target else None
        if effects is None: return

        for triad in self.TRIADS:
            own = {s: [i for i in effects.get(s, []) if not i.get(self.BONUS_MARK)] for s in triad}
            complete = active and all(sum(i["amount"] for i in items) >= 1 for items in own.values())
            had_bonus = any(i.get(self.BONUS_MARK) for s in triad for i in effects.get(s, []))

            for status_id, items in own.items():
                if complete:
                    duration = max(i["duration"] for i in items)
                    effects[status_id] = items + [{"amount": 1, "duration": duration, self.BONUS_MARK: True}]
                elif items:
                    effects[status_id] = items
                else:
                    effects.pop(status_id, None)

            if complete and not had_bonus:
                logger.log(f"✨ Axis Unity: +1 {'/'.join(triad)} on {target.name}", LogLevel.NORMAL, "Passive")
            elif had_bonus and not complete:
                logger.log(f"📉 Axis Unity: {'/'.join(triad)} broken on {target.name}", LogLevel.VERBOSE, "Passive")

    # --- ХУКИ ---

    def on_status_applied(self, unit, status_id, amount, **kwargs):
        """Когда статус накладывается на САМОГО Аксиса (владельца пассивки)."""
        self._evaluate_triad(unit)

    def on_status_applied_global(self, unit, target, status_id, amount, **kwargs):
        """
        Срабатывает, когда статус накладывается на ЛЮБОГО ДРУГОГО юнита (target).
        """
        self._evaluate_triad(target)

    def on_round_start(self, unit, log_func, allies=None, enemies=None, **kwargs):
        """Контрольная проверка в начале раунда для всех. Погибшая Аксис бонус не держит."""
        active = not unit.is_dead()
        self._evaluate_triad(unit, active)
        for u in (allies or []) + (enemies or []):
            if u is not unit:
                self._evaluate_triad(u, active)

# === НОВЫЕ ПАССИВКИ (СИЛЬНЫЕ СТОРОНЫ) ===

from core.logging import logger, LogLevel
from logic.character_changing.passives.base_passive import BasePassive
import streamlit as st

class PassivePseudoProtagonist(BasePassive):
    id = "pseudo_protagonist"
    name = "Псевдо-главный герой"
    description = (
        "Вне боя Аксис получает опыт за каждый брошенный кубик (Навыки и Удача). "
        "Опыт равен результату броска."
    )
    is_active_ability = False

    def on_skill_check(self, unit, check_result: int, stat_key: str, **kwargs):
        """
        Основная логика начисления опыта за проверки.
        """
        xp_gain = check_result

        if xp_gain > 0:
            unit.total_xp += xp_gain

            # Логирование
            check_type = "Luck" if stat_key == "luck" else "Skill"
            logger.log(f"📚 Pseudo Protagonist: {unit.name} gained {xp_gain} XP from {check_type} roll {check_result}",
                       LogLevel.NORMAL, "System")

            # Тост для игрока
            st.toast(f"Псевдо-ГГ: +{xp_gain} XP ({check_type})!", icon="📚")

    def on_luck_check(self, unit, result: int, **kwargs):
        """
        Перехватывает броски удачи (trigger_hooks('on_luck_check')) и направляет их в общую логику.
        """
        # Передаем результат броска удачи как check_result, а ключ как 'luck'
        self.on_skill_check(unit, result, "luck")


class PassiveSourceAccess(BasePassive):
    id = "source_access"
    name = "Доступ к истокам"
    description = (
        "В бою все кубики (кроме скорости) зависят не от характеристик, "
        "а от Удачи (Luck). (Соотношение 1 к 5 от прокачиваемого стата)."
    )
    is_active_ability = False

    def override_roll_base_stat(self, unit, current_pair, dice=None, **kwargs):
        # 1. Получаем значение прокачиваемого навыка Удачи
        # unit.skills["luck"] хранит вложенные очки + бонусы от пассивок
        luck_val = unit.skills.get("luck", 0)

        # 2. Считаем бонус (1 к 5)
        new_val = luck_val // 5

        # 3. Возвращаем новое значение и название для лога
        return (new_val, f"Luck ({luck_val}//5)")


class PassiveMetaAwareness(BasePassive):
    id = "meta_awareness"
    name = "Мета осознание"
    description = (
        "Персонаж может ломать четвёртую стену, читать посты и даже НРП чаты. "
        "Знание - сила, даже если оно не должно существовать."
    )
    is_active_ability = False
    # Чисто РП пассивка, механики не требует


# === НОВЫЕ ПАССИВКИ (СЛАБЫЕ СТОРОНЫ) ===

class PassiveChthonic(BasePassive):
    id = "chthonic_nature"
    name = "Хтонь"
    description = "Любой бросок Красноречия проходит с Помехой (Disadvantage)."
    is_active_ability = False

    def on_check_roll(self, unit, attribute, context, **kwargs):
        # Проверяем, что атрибут - Красноречие
        if attribute.lower() in ["eloquence", "красноречие"]:
            context.is_disadvantage = True
            if hasattr(context, "log"):
                context.log.append(f"🌑 **{self.name}**: Помеха на Красноречие!")
            # Лог в консоль
            from core.logging import logger, LogLevel
            logger.log(f"🌑 Chthonic Nature: Disadvantage on Eloquence for {unit.name}", LogLevel.VERBOSE, "Passive")