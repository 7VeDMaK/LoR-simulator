# core/unit/unit_library.py
import json
import os

from core.logging import logger, LogLevel  # [LOG] Импорт логгера
from core.unit import unit_history
from core.unit.naming import unique_unit_name
from core.unit.unit import Unit

UNNAMED = "Без имени"


class UnitLibrary:
    _roster = {}
    _files = {}  # {имя персонажа: путь к файлу, из которого он загружен}
    load_errors = []  # [(имя файла, текст ошибки)] последней загрузки
    DATA_PATH = "data/units"

    @staticmethod
    def _safe_name(unit_name: str) -> str:
        return "".join(c for c in unit_name if c.isalnum() or c in (' ', '_', '-')).strip().replace(" ", "_")

    @classmethod
    def is_valid_name(cls, unit_name: str) -> bool:
        """Имя должно давать непустое имя файла, иначе персонаж сохранится в «.json»."""
        return bool(cls._safe_name(unit_name or ""))

    @classmethod
    def _path_for(cls, unit_name: str) -> str:
        return os.path.join(cls.DATA_PATH, f"{cls._safe_name(unit_name)}.json")

    @classmethod
    def path_of(cls, unit_name: str) -> str:
        """Файл персонажа: тот, из которого он загружен, либо новый по имени."""
        return cls._files.get(unit_name) or cls._path_for(unit_name)

    @staticmethod
    def _same_path(a: str, b: str) -> bool:
        return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))

    @classmethod
    def load_all(cls):
        """Загружает всех персонажей из JSON файлов в папке."""
        cls._roster = {}
        cls._files = {}
        cls.load_errors = []
        if not os.path.exists(cls.DATA_PATH):
            os.makedirs(cls.DATA_PATH, exist_ok=True)
            logger.log(f"Created directory: {cls.DATA_PATH}", LogLevel.VERBOSE, "System")
            return {}

        files = [f for f in os.listdir(cls.DATA_PATH) if f.endswith('.json')]
        logger.log(f"Loading units from {cls.DATA_PATH}...", LogLevel.VERBOSE, "System")

        nameless = []
        for filename in files:
            path = os.path.join(cls.DATA_PATH, filename)
            try:
                with open(path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                unit = Unit.from_dict(data)
            except Exception as e:
                cls.load_errors.append((filename, str(e)))
                logger.log(f"❌ Error loading {filename}: {e}", LogLevel.NORMAL, "System")
                continue

            if not cls.is_valid_name(unit.name):
                nameless.append((unit, path))
                continue
            cls._roster[unit.name] = unit
            cls._files[unit.name] = path

        # Безымянных называем последними, чтобы не занять имя настоящего персонажа
        for unit, path in nameless:
            unit.name = unique_unit_name(UNNAMED, cls._roster)
            cls._roster[unit.name] = unit
            cls._files[unit.name] = path

        if cls._roster:
            logger.log(f"✔ Loaded {len(cls._roster)} units into roster.", LogLevel.NORMAL, "System")

        return cls._roster

    @classmethod
    def save_unit(cls, unit: Unit):
        """Сохраняет одного персонажа в файл."""
        if not cls.is_valid_name(unit.name):
            logger.log(f"❌ Unit not saved: invalid name {unit.name!r}", LogLevel.NORMAL, "System")
            return False

        if not os.path.exists(cls.DATA_PATH):
            os.makedirs(cls.DATA_PATH, exist_ok=True)

        # Персонаж сохраняется туда же, откуда загружен
        path = cls.path_of(unit.name)
        unit_history.sync(path)  # Сначала фиксируем правки, сделанные в файле мимо приложения

        try:
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(unit.to_dict(), f, indent=4, ensure_ascii=False)
            logger.log(f"💾 Saved unit: {unit.name} -> {path}", LogLevel.NORMAL, "System")
            # Обновляем кэш
            cls._roster[unit.name] = unit
            cls._files[unit.name] = path
            unit_history.sync(path, unit_history.SOURCE_APP)
            return True
        except Exception as e:
            logger.log(f"Error saving unit {unit.name}: {e}", LogLevel.NORMAL, "System")
            return False

    @classmethod
    def rename_unit(cls, unit: Unit, new_name: str) -> bool:
        """Переименовывает персонажа: сначала пишет новый файл и только потом удаляет старый."""
        new_name = (new_name or "").strip()
        old_name = unit.name
        if new_name == old_name:
            return True
        if not cls.is_valid_name(new_name) or new_name in cls._roster:
            return False

        old_path = cls._files.get(old_name) or cls._path_for(old_name)
        new_path = cls._path_for(new_name)
        # «А Б» и «А_Б» дают один файл: не затираем чужого персонажа
        if os.path.exists(new_path) and not cls._same_path(old_path, new_path):
            return False

        unit_history.sync(old_path)
        unit_history.move(old_path, new_path)
        unit.name = new_name
        if not cls.save_unit(unit):
            unit.name = old_name
            unit_history.move(new_path, old_path)
            return False

        cls._roster.pop(old_name, None)
        cls._files.pop(old_name, None)
        if os.path.exists(old_path) and not cls._same_path(old_path, new_path):
            os.remove(old_path)
        return True

    @classmethod
    def delete_unit(cls, unit_name):
        """Удаляет персонажа из памяти и с диска."""
        # 1. Удаляем из памяти
        if unit_name in cls._roster:
            del cls._roster[unit_name]

        # 2. Удаляем файл
        path = cls._files.pop(unit_name, None) or cls._path_for(unit_name)

        if os.path.exists(path):
            try:
                os.remove(path)
                unit_history.retire(path)
                logger.log(f"🗑️ Deleted unit file: {path}", LogLevel.NORMAL, "System")
                return True
            except Exception as e:
                logger.log(f"Error deleting unit file {path}: {e}", LogLevel.NORMAL, "System")
                return False
        return True

    @classmethod
    def get_roster(cls):
        return cls._roster
