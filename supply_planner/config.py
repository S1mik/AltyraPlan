# supply_planner/config.py
import os
from dataclasses import dataclass, field
from typing import Dict, Any, Optional
from datetime import datetime

@dataclass
class Config:
    """Конфигурация планировщика поставок"""
    
    # Параметры по умолчанию
    box_rounding_threshold: float = 0.1
    min_region_coverage: float = 0.6
    min_product_coverage: float = 0.4
    shipments_order: bool = False
    wb_days_coverage: int = 28  # 14, 21, 28, 56
    
    # Пути к файлам
    base_path: str = "."
    ozon_input_path: str = "OZON_in"
    wb_input_path: str = "WB_in"
    output_path: str = "outputs"
    
    # Имена файлов (по маскам)
    stock_file_pattern: str = "Остатки*.xlsx"
    product_list_file: str = "Product List.xlsx"
    ozon_recommendations_pattern: str = "Доступность товаров*.xlsx"
    ozon_restrictions_pattern: str = "Ограничение складов по товарам*.xlsx"
    ozon_delivery_time_pattern: str = "Нормативное-время-доставки*.xlsx"
    wb_recommendations_pattern: str = "recommendations*.xlsx"
    priority_file: str = "priority_shipmemts.xlsx"
    
    # Алгоритмы
    default_algorithm_ozon: str = "ProportionalByRegion"
    default_algorithm_wb: str = "ProportionalByRegionWB"
    
    # Настройки логирования
    log_level: str = "INFO"
    log_to_file: bool = True
    log_to_console: bool = True
    
    def __post_init__(self):
        """Создаем необходимые директории"""
        os.makedirs(os.path.join(self.base_path, self.ozon_input_path), exist_ok=True)
        os.makedirs(os.path.join(self.base_path, self.wb_input_path), exist_ok=True)
        os.makedirs(os.path.join(self.base_path, self.output_path, "Ozon_out"), exist_ok=True)
        os.makedirs(os.path.join(self.base_path, self.output_path, "WB_out"), exist_ok=True)
        os.makedirs(os.path.join(self.base_path, self.output_path, "logs"), exist_ok=True)
    
    @property
    def log_file_path(self) -> str:
        """Путь к файлу лога"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.base_path, self.output_path, "logs", f"supply_planning_{timestamp}.log")