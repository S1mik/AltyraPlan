# supply_planner/marketplace/wb_processor.py
import pandas as pd
import os
from typing import List, Dict, Any
import logging

from .base_marketplace import BaseMarketplaceProcessor
from ..data_models import PlannedShipment, MarketplaceType, WBRecommendation
from ..utils.file_utils import save_excel_file, clean_filename
from ..data_loader import DataLoader

class WBProcessor(BaseMarketplaceProcessor):
    """Процессор для создания файлов WB"""
    
    def __init__(self, config, logger: logging.Logger):
        super().__init__(config, logger)
        self.barcode_cache: Dict[str, str] = {}  # Кэш баркодов
    
    def get_output_directory(self) -> str:
        return os.path.join(self.config.base_path, self.config.output_path, "WB_out")
    
    def create_upload_files(self, shipments: List[PlannedShipment]) -> List[str]:
        """Создает файлы для загрузки на WB"""
        wb_shipments = [s for s in shipments if s.marketplace_type == MarketplaceType.WB]
        
        if not wb_shipments:
            self.logger.info("Нет поставок для WB")
            return []
        
        # Загружаем баркоды
        self._load_barcodes(shipments)
        
        # Группируем по региону
        grouped = self._group_shipments_by_region(wb_shipments)
        
        created_files = []
        
        for region, region_shipments in grouped.items():
            # Создаем DataFrame для этого региона
            df = self._create_dataframe_for_region(region_shipments)
            
            if df.empty:
                continue
            
            # Создаем имя файла
            filename = self._create_filename(region)
            filepath = os.path.join(self.get_output_directory(), filename)
            
            # Сохраняем файл
            save_excel_file(df, filepath)
            created_files.append(filepath)
            
            self.logger.info(f"Создан файл для WB: {filename} ({len(df)} позиций)")
        
        return created_files
    
    def _load_barcodes(self, shipments: List[PlannedShipment]):
        """Загружает баркоды для товаров"""
        # Получаем все артикулы
        articles = set(s.article for s in shipments if s.marketplace_type == MarketplaceType.WB)
        
        # Загружаем рекомендации WB для получения баркодов
        data_loader = DataLoader(self.config, self.logger)
        wb_recommendations = data_loader.load_wb_recommendations()
        
        # Создаем кэш баркодов
        for rec in wb_recommendations:
            if rec.article in articles and rec.barcode:
                self.barcode_cache[rec.article] = rec.barcode
    
    def _create_dataframe_for_region(self, shipments: List[PlannedShipment]) -> pd.DataFrame:
        """Создает DataFrame для региона"""
        rows = []
        for shipment in shipments:
            # Получаем баркод
            barcode = self.barcode_cache.get(shipment.article, "")
            
            if not barcode:
                self.logger.warning(f"Не найден баркод для товара {shipment.article}")
                continue
            
            rows.append({
                'Баркод': barcode,
                'Количество': shipment.planned_quantity
            })
        
        df = pd.DataFrame(rows)
        
        # Сортируем по баркоду
        df = df.sort_values('Баркод')
        
        return df
    
    def _create_filename(self, region: str) -> str:
        """Создает имя файла для WB"""
        # Очищаем имя региона
        clean_region = clean_filename(region)
        
        filename = f"WB.{clean_region}.xlsx"
        
        # Ограничиваем длину
        max_length = 100
        if len(filename) > max_length:
            # Оставляем начало и конец
            name_part = filename[:-5]  # Без .xlsx
            if len(name_part) > max_length - 5:
                name_part = name_part[:max_length - 5]
            filename = name_part + ".xlsx"
        
        return filename