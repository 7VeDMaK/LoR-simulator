import streamlit as st

from core.unit import unit_history as uh
from core.unit.unit_library import UnitLibrary

PAGE = 100
ICONS = {uh.MONEY: "💰", uh.PROGRESS: "📈", uh.STATS: "📊", uh.ABILITIES: "🧬", uh.DECK: "🃏",
         uh.CARDS: "✏️", uh.GEAR: "🛠️", uh.BIO: "📝", uh.NOTE: "📌"}
ARROWS = {1: " :green[▲]", -1: " :red[▼]"}
DIRECTIONS = {"Все": None, "▲ Усиления": 1, "▼ Ослабления": -1}


def _plain(text: str) -> str:
    """Текст из данных показываем как есть, без разметки."""
    for char in "\\`*_[]$~#<>:":
        text = text.replace(char, "\\" + char)
    return text


def render_history_tab(unit, is_edit_mode: bool):
    """Вкладка Журнал: что и когда изменилось у персонажа."""
    path = UnitLibrary.path_of(unit.name)
    uh.sync(path)  # Ловим правки файлов и карт, сделанные мимо профиля
    entries = uh.load_history(path)["entries"]

    st.markdown("### 📜 Журнал изменений")
    st.caption("Записывается сам: деньги, опыт, характеристики, пассивки, таланты, колода, снаряжение, "
               "биография и правки самих карт. Состояние в бою (HP, статусы, откаты) сюда не попадает.")

    if is_edit_mode:
        with st.form(f"history_note_{unit.name}", clear_on_submit=True, border=True):
            note = st.text_input("Заметка", placeholder="Например: понизили МакГаффин, слишком сильный")
            if st.form_submit_button("Добавить заметку") and note.strip():
                uh.add_note(path, note)
                st.rerun()

    c1, c2 = st.columns([3, 1])
    categories = c1.multiselect("Что показать", uh.CATEGORIES, key=f"history_cat_{unit.name}",
                                placeholder="Всё")
    direction = DIRECTIONS[c2.selectbox("Направление", list(DIRECTIONS), key=f"history_dir_{unit.name}")]

    shown = [e for e in reversed(entries)
             if (not categories or e["category"] in categories)
             and (direction is None or e.get("direction") == direction)]
    if not shown:
        st.info("Таких записей нет.")
        return

    day = None
    for entry in shown[:PAGE]:
        date, time = entry["time"].split(" ")
        if date != day:
            day = date
            st.markdown(f"**{'.'.join(reversed(date.split('-')))}**")
        mark = " · :orange[вне профиля]" if entry["source"] == uh.SOURCE_OUTSIDE else ""
        st.markdown(f"{time[:5]} {ICONS.get(entry['category'], '•')} {_plain(entry['text'])}"
                    f"{ARROWS.get(entry.get('direction'), '')}{mark}")
        if entry.get("details"):
            before, after = entry["details"]
            with st.expander("Подробнее"):
                left, right = st.columns(2)
                left.caption("Было")
                left.code(before or "пусто", language=None, wrap_lines=True)
                right.caption("Стало")
                right.code(after or "пусто", language=None, wrap_lines=True)
    if len(shown) > PAGE:
        st.caption(f"Показаны последние {PAGE} записей из {len(shown)}. Выбери раздел, чтобы сузить список.")
