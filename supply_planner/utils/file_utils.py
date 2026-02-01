# supply_planner/utils/file_utils.py
import os
import glob
import pandas as pd
from typing import List, Optional, Dict, Any
from pathlib import Path
import logging

logger = logging.getLogger(__name__)

def find_file_by_pattern(directory: str, pattern: str) -> Optional[str]:
    """
    Находит файл по шаблону в указанной директории
    Возвращает путь к первому найденному файлу
    """
    search_path = os.path.join(directory, pattern)
    files = glob.glob(search_path)
    
    if not files:
        logger.warning(f"Файл по шаблону '{pattern}' не найден в {directory}")
        return None
    
    if len(files) > 1:
        logger.warning(f"Найдено несколько файлов по шаблону '{pattern}'. Используется первый: {files[0]}")
    
    return files[0]

def load_excel_file(file_path: str, **kwargs) -> Optional[pd.DataFrame]:
    """Загружает Excel файл в DataFrame"""
    if not os.path.exists(file_path):
        logger.error(f"Файл не существует: {file_path}")
        return None
    
    try:
        df = pd.read_excel(file_path, **kwargs)
        logger.info(f"Загружен файл: {file_path} ({len(df)} строк)")
        return df
    except Exception as e:
        logger.error(f"Ошибка при загрузке файла {file_path}: {str(e)}")
        return None

def save_excel_file(df: pd.DataFrame, file_path: str, **kwargs):
    """Сохраняет DataFrame в Excel файл"""
    try:
        os.makedirs(os.path.dirname(file_path), exist_ok=True)
        df.to_excel(file_path, index=False, **kwargs)
        logger.info(f"Сохранен файл: {file_path}")
    except Exception as e:
        logger.error(f"Ошибка при сохранении файла {file_path}: {str(e)}")
        raise

def clean_filename(filename: str, max_length: int = 30) -> str:
    """
    Очищает имя файла от недопустимых символов и обрезает до максимальной длины
    """
    # Заменяем недопустимые символы
    invalid_chars = '<>:"/\\|?*'
    for char in invalid_chars:
        filename = filename.replace(char, '_')
    
    # Заменяем пробелы на подчеркивания
    filename = filename.replace(' ', '_')
    
    # Обрезаем до максимальной длины
    if len(filename) > max_length:
        name, ext = os.path.splitext(filename)
        filename = name[:max_length-len(ext)] + ext
    
    return filename