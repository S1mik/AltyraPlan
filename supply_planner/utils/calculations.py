# supply_planner/utils/calculations.py
import pandas as pd
import numpy as np
from typing import List, Dict, Tuple, Optional
from ..data_models import Product,  OzonRecommendation, WBRecommendation, PriorityRegion
import logging

logger = logging.getLogger(__name__)

def calculate_box_quantity(
    required_quantity: int,
    multiplicities: List[int],
    box_rounding_threshold: float = 0.1,
    min_coverage: Optional[float] = None
) -> Tuple[int, int, int]:
    """
    Рассчитывает количество коробов для отправки
    
    Args:
        required_quantity: Требуемое количество
        multiplicities: Возможные кратности упаковки
        box_rounding_threshold: Порог для округления коробов
        min_coverage: Минимальное покрытие (для алгоритмов)
    
    Returns:
        (shipped_quantity, boxes_count, box_size)
    """
    if not multiplicities:
        raise ValueError("Нет данных по кратности упаковки")
    
    # Используем наибольшую кратность (самый большой короб)
    box_size = max(multiplicities)
    
    # Базовое количество коробов
    base_boxes = required_quantity // box_size
    remainder = required_quantity % box_size
    
    shipped_quantity = base_boxes * box_size
    boxes_count = base_boxes
    
    # Проверяем, нужно ли добавить дополнительный короб
    if remainder > 0:
        remainder_ratio = remainder / box_size
        
        # Если есть требование минимального покрытия и мы его не достигаем
        if min_coverage is not None:
            current_coverage = shipped_quantity / required_quantity if required_quantity > 0 else 0
            if current_coverage < min_coverage:
                # Добавляем короб для достижения минимального покрытия
                boxes_count += 1
                shipped_quantity += box_size
            elif remainder_ratio >= box_rounding_threshold:
                # Добавляем короб по порогу округления
                boxes_count += 1
                shipped_quantity += box_size
        elif remainder_ratio >= box_rounding_threshold:
            # Добавляем короб по порогу округления
            boxes_count += 1
            shipped_quantity += box_size
    
    return shipped_quantity, boxes_count, box_size

def calculate_coverage(planned: int, recommended: int) -> float:
    """Рассчитывает покрытие рекомендации"""
    if recommended == 0:
        return 0.0
    return min(planned / recommended, 1.0)  # Не больше 100%

def calculate_average_coverage(coverage_dict: Dict[str, float]) -> float:
    """Рассчитывает среднее покрытие, игнорируя нулевые значения"""
    if not coverage_dict:
        return 0.0
    
    non_zero_values = [v for v in coverage_dict.values() if v > 0]
    if not non_zero_values:
        return 0.0
    
    return sum(non_zero_values) / len(non_zero_values)

def calculate_total_demand(
    ozon_recommendations: List['OzonRecommendation'],
    wb_recommendations: List['WBRecommendation'],
    wb_days: int = 28
) -> Dict[str, Dict[str, int]]:
    """
    Рассчитывает общий спрос по регионам
    
    Returns:
        {
            "OZON": {"Ростов": 100, "Воронеж": 200, ...},
            "WB": {"Центральный": 150, "Приволжский": 75, ...}
        }
    """
    total_demand = {
        "OZON": {},
        "WB": {}
    }
    
    # OZON спрос
    for rec in ozon_recommendations:
        if rec.recommendation > 0:
            total_demand["OZON"][rec.cluster] = total_demand["OZON"].get(rec.cluster, 0) + rec.recommendation
    
    # WB спрос
    for rec in wb_recommendations:
        recommendation = rec.get_recommendation(wb_days)
        if recommendation > 0:
            total_demand["WB"][rec.region] = total_demand["WB"].get(rec.region, 0) + recommendation
    
    return total_demand

def sort_regions_by_demand(
    total_demand: Dict[str, Dict[str, int]],
    shipments_order: bool,
    priority_data: Optional[List['PriorityRegion']] = None,
    logger: Optional[logging.Logger] = None
) -> List[Tuple[str, str]]:
    """
    Сортирует регионы для обработки
    
    Args:
        total_demand: Общий спрос по регионам
        shipments_order: Сортировать по приоритетам (True) или по спросу (False)
        priority_data: Данные приоритетов
        logger: Логгер для отладки
    
    Returns:
        List[(marketplace_type, region)]
    """
    regions_list = []
    
    # Для отладки
    debug_msg = []
    if logger:
        debug_msg.append(f"sort_regions_by_demand: shipments_order={shipments_order}")
        debug_msg.append(f"Всего приоритетов: {len(priority_data) if priority_data else 0}")
    
    if shipments_order and priority_data:
        # СОРТИРОВКА ПО ПРИОРИТЕТАМ
        if logger:
            debug_msg.append("Режим: по приоритетам из файла")
        
        # Собираем только активные приоритеты (should_ship=True)
        priority_dict = {}
        active_count = 0
        
        for priority in priority_data:
            if priority.should_ship:  # КЛЮЧЕВОЕ УСЛОВИЕ!
                key = (priority.marketplace_type.value, priority.region)
                priority_dict[key] = priority.order
                active_count += 1
        
        if logger:
            debug_msg.append(f"Активных приоритетов (should_ship=True): {active_count}")
            for (mp_type, region), order in priority_dict.items():
                debug_msg.append(f"  - {mp_type}: {region} (порядок: {order})")
        
        # Если нет активных приоритетов
        if not priority_dict:
            if logger:
                debug_msg.append("ВНИМАНИЕ: Нет активных приоритетов при shipments_order=True!")
                debug_msg.append("Возвращаю пустой список - ничего не будет обработано")
            # Возвращаем пустой список - ничего не обрабатываем
            if logger:
                for msg in debug_msg:
                    logger.debug(msg)
            return []
        
        # Сортируем активные приоритеты по порядку из файла
        sorted_priorities = sorted(priority_dict.items(), key=lambda x: x[1])
        
        # Добавляем только активные приоритеты
        for (mp_type, region), order in sorted_priorities:
            # Проверяем, что регион есть в спросе (рекомендациях)
            if mp_type in total_demand and region in total_demand[mp_type]:
                regions_list.append((mp_type, region))
                if logger:
                    debug_msg.append(f"Добавлен: {mp_type} - {region}")
            else:
                if logger:
                    debug_msg.append(f"Пропущен (нет в рекомендациях): {mp_type} - {region}")
    
    else:
        # СОРТИРОВКА ПО СПРОСУ (убывание)
        if logger:
            debug_msg.append("Режим: по спросу (убывание)")
        
        # Собираем все регионы со спросом
        all_regions = []
        for mp_type, regions in total_demand.items():
            for region, demand in regions.items():
                all_regions.append((mp_type, region, demand))
        
        if logger:
            debug_msg.append(f"Всего регионов в спросе: {len(all_regions)}")
            # Покажем топ-5 по спросу
            top5 = sorted(all_regions, key=lambda x: x[2], reverse=True)[:5]
            for mp_type, region, demand in top5:
                debug_msg.append(f"  - {mp_type}: {region} (спрос: {demand})")
        
        # Сортируем по убыванию спроса
        all_regions.sort(key=lambda x: x[2], reverse=True)
        
        # Добавляем все регионы
        for mp_type, region, _ in all_regions:
            regions_list.append((mp_type, region))
    
    # Логируем итог
    if logger:
        debug_msg.append(f"ИТОГО регионов для обработки: {len(regions_list)}")
        if regions_list:
            debug_msg.append("Список регионов в порядке обработки:")
            for i, (mp_type, region) in enumerate(regions_list[:10], 1):  # Первые 10
                debug_msg.append(f"  {i}. {mp_type}: {region}")
            if len(regions_list) > 10:
                debug_msg.append(f"  ... и еще {len(regions_list) - 10} регионов")
        
        for msg in debug_msg:
            logger.debug(msg)
    
    return regions_list