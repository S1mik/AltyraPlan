# supply_planner/marketplace/ozon_processor.py
import pandas as pd
import os
from typing import List, Dict, Any
import logging

from .base_marketplace import BaseMarketplaceProcessor
from ..data_models import PlannedShipment, MarketplaceType
from ..utils.file_utils import save_excel_file, clean_filename

class OzonProcessor(BaseMarketplaceProcessor):
    """Процессор для создания файлов OZON"""
    
    def __init__(self, config, logger: logging.Logger):
        super().__init__(config, logger)
    
    def get_output_directory(self) -> str:
        return os.path.join(self.config.base_path, self.config.output_path, "Ozon_out")
    
    def create_upload_files(self, shipments: List[PlannedShipment]) -> List[str]:
        """Создает файлы для загрузки на OZON"""
        ozon_shipments = [s for s in shipments if s.marketplace_type == MarketplaceType.OZON]
        
        if not ozon_shipments:
            self.logger.info("Нет поставок для OZON")
            return []
        
        # Группируем по кластеру и складу
        grouped = self._group_shipments_by_cluster_and_warehouse(ozon_shipments)
        
        created_files = []
        
        for (cluster, warehouse), cluster_shipments in grouped.items():
            # Создаем DataFrame для этого кластера и склада
            df = self._create_dataframe_for_cluster(cluster_shipments)
            
            if df.empty:
                continue
            
            # Создаем имя файла
            filename = self._create_filename(cluster, warehouse)
            filepath = os.path.join(self.get_output_directory(), filename)
            
            # Сохраняем файл
            save_excel_file(df, filepath)
            created_files.append(filepath)
            
            self.logger.info(f"Создан файл для OZON: {filename} ({len(df)} позиций)")
        
        return created_files
    
    def _group_shipments_by_cluster_and_warehouse(
        self, 
        shipments: List[PlannedShipment]
    ) -> Dict[tuple, List[PlannedShipment]]:
        """Группирует поставки по кластеру и складу"""
        grouped = {}
        for shipment in shipments:
            if shipment.planned_quantity > 0 and shipment.warehouse:
                key = (shipment.region, shipment.warehouse)
                if key not in grouped:
                    grouped[key] = []
                grouped[key].append(shipment)
        return grouped
    
    def _create_dataframe_for_cluster(self, shipments: List[PlannedShipment]) -> pd.DataFrame:
        """Создает DataFrame для кластера"""
        rows = []
        for shipment in shipments:
            rows.append({
                'Артикул': shipment.article,
                'имя': shipment.product_name,
                'количество': shipment.planned_quantity
            })
        
        df = pd.DataFrame(rows)
        
        # Сортируем по артикулу
        df = df.sort_values('Артикул')
        
        return df
    
    def _create_filename(self, cluster: str, warehouse: str) -> str:
        """Создает имя файла для OZON"""
        # Очищаем имена
        clean_cluster = clean_filename(cluster)
        clean_warehouse = clean_filename(warehouse)
        
        filename = f"Ozon.{clean_cluster}.{clean_warehouse}.xlsx"
        
        # Ограничиваем длину
        max_length = 100
        if len(filename) > max_length:
            # Оставляем начало и конец
            name_part = filename[:-5]  # Без .xlsx
            if len(name_part) > max_length - 5:
                name_part = name_part[:max_length - 5]
            filename = name_part + ".xlsx"
        
        return filename