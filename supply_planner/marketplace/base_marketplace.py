# supply_planner/marketplace/base_marketplace.py
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
import logging
import os

from ..data_models import PlannedShipment, MarketplaceType
from ..utils.file_utils import save_excel_file, clean_filename

class BaseMarketplaceProcessor(ABC):
    """Базовый класс для обработки данных маркетплейса"""
    
    def __init__(self, config, logger: logging.Logger):
        self.config = config
        self.logger = logger
    
    @abstractmethod
    def create_upload_files(self, shipments: List[PlannedShipment]) -> List[str]:
        """Создает файлы для загрузки на маркетплейс"""
        pass
    
    @abstractmethod
    def get_output_directory(self) -> str:
        """Возвращает директорию для сохранения файлов"""
        pass
    
    def _group_shipments_by_region(self, shipments: List[PlannedShipment]) -> Dict[str, List[PlannedShipment]]:
        """Группирует поставки по регионам"""
        grouped = {}
        for shipment in shipments:
            if shipment.planned_quantity > 0:  # Только ненулевые поставки
                if shipment.region not in grouped:
                    grouped[shipment.region] = []
                grouped[shipment.region].append(shipment)
        return grouped