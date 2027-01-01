from core.logging import logger, LogLevel
from logic.context import RollContext
from logic.scripts.card_scripts import SCRIPTS_REGISTRY


def process_card_scripts(trigger: str, ctx: RollContext):
    """Запускает скрипты, привязанные к конкретному кубику."""
    die = ctx.dice
    if not die or not die.scripts or trigger not in die.scripts: return

    for script_data in die.scripts[trigger]:
        script_id = script_data.get("script_id")
        params = script_data.get("params", {})
        if script_id in SCRIPTS_REGISTRY:
            logger.log(f"📜 Dice Script Trigger ({trigger}): {script_id}", LogLevel.VERBOSE, "Scripts")
            SCRIPTS_REGISTRY[script_id](ctx, params)


def process_card_self_scripts(trigger: str, source, target, custom_log_list=None, card_override=None):
    """
    Запускает скрипты самой карты (например, On Use).

    Аргумент 'logs' удален из сигнатуры, так как мы используем глобальный logger.
    'custom_log_list' оставлен для случаев, когда нужно собрать логи в локальный список
    (например, для отображения в отчете о столкновении).
    """
    card = card_override if card_override else source.current_card
    if not card or not card.scripts or trigger not in card.scripts: return
    target_log = custom_log_list if custom_log_list is not None else []
    ctx = RollContext(source=source, target=target, dice=None, final_value=0, log=target_log)

    for script_data in card.scripts[trigger]:
        script_id = script_data.get("script_id")
        params = script_data.get("params", {})
        if script_id in SCRIPTS_REGISTRY:
            logger.log(f"📜 Card Script Trigger ({trigger}): {script_id}", LogLevel.VERBOSE, "Scripts")
            SCRIPTS_REGISTRY[script_id](ctx, params)


def trigger_unit_event(event_name, unit, *args, **kwargs):
    """
    Универсальный триггер для пассивок, талантов и статусов.
    Делегирует выполнение методу unit.trigger_mechanics, который уже умеет
    правильно работать со стеками статусов и kwargs.
    """
    if hasattr(unit, "trigger_mechanics"):
        # logger.log(f"⚡ Unit Event Trigger: {event_name} for {unit.name}", LogLevel.VERBOSE, "Scripts")
        unit.trigger_mechanics(event_name, unit, *args, **kwargs)


def trigger_dice_use(*contexts):
    """
    Событие "кость использована": один раз на бросок, независимо от попадания.
    Сейчас на него реагирует Кровотечение.
    """
    for ctx in contexts:
        if ctx and hasattr(ctx.source, "trigger_mechanics"):
            ctx.source.trigger_mechanics("on_dice_use", ctx)


def trigger_clash(*contexts):
    """Событие On Clash: кости столкнулись, исход ещё не определён. Срабатывает у обеих сторон."""
    for ctx in contexts:
        handle_clash_outcome("on_clash", ctx)


def handle_clash_outcome(trigger, ctx: RollContext):
    """
    Обрабатывает on_clash / on_clash_win / on_clash_lose.
    Делегирует выполнение unit.trigger_mechanics для всех эффектов персонажа
    и запускает скрипты карты.
    """
    logger.log(f"⚔️ Clash Outcome Trigger ({trigger}) for {ctx.source.name}", LogLevel.VERBOSE, "Scripts")

    if hasattr(ctx.source, "trigger_mechanics"):
        ctx.source.trigger_mechanics(trigger, ctx)
    process_card_scripts(trigger, ctx)