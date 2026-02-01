# supply_planner/reports/shipment_report.py
import pandas as pd
import os
from typing import List, Dict, Any
import logging

from ..data_models import PlannedShipment, MarketplaceType, ShipmentStatus
from ..utils.file_utils import save_excel_file, clean_filename

class ShipmentReport:
    """Генератор отчета по поставкам"""
    
    def __init__(self, config, logger: logging.Logger):
        self.config = config
        self.logger = logger
    
    def generate(self, results: Dict[str, Any]):
        """Генерирует отчет по поставкам"""
        shipments = results.get('planned_shipments', [])
        if not shipments:
            self.logger.warning("Нет данных для отчета по поставкам")
            return
        
        self.logger.info("Создание отчета по поставкам...")
        
        # Создаем DataFrame
        rows = []
        for shipment in shipments:
            # Определяем лимит склада для отображения
            warehouse_limit = shipment.warehouse_limit
            if warehouse_limit is None:
                limit_display = "inf" if shipment.marketplace_type == MarketplaceType.OZON else "-"
            else:
                limit_display = str(warehouse_limit)
            
            row = {
                'Маркетплейс': shipment.marketplace_type.value,
                'Кластер/Регион': shipment.region,
                'Склад': shipment.warehouse or "-",
                'Артикул': shipment.article,
                'Наименование': shipment.product_name,
                'Рекомендация': shipment.recommendation,
                'Лимит склада': limit_display,
                'Запланировано': shipment.planned_quantity,
                'Коробов': shipment.boxes,
                'Кратность короба': shipment.multiplicity,
                'Обеспечение': f"{shipment.coverage*100:.1f}%" if shipment.coverage > 0 else "0%",
                'Статус': shipment.status.value,
                'Примечание': shipment.notes
            }
            rows.append(row)
        
        df = pd.DataFrame(rows)
        
        # Сохраняем отчет
        output_file = os.path.join(
            self.config.base_path, 
            self.config.output_path, 
            "Отчет_по_поставкам.xlsx"
        )
        
        save_excel_file(df, output_file)
        
        # Логируем статистику
        self._log_statistics(df)
        
        return output_file
    
    def _log_statistics(self, df: pd.DataFrame):
        """Логирует статистику отчета"""
        self.logger.info("\nСТАТИСТИКА ПОСТАВОК:")
        self.logger.info("-" * 50)
        
        # Общая статистика
        total_planned = df['Запланировано'].sum()
        total_boxes = df['Коробов'].sum()
        total_recommendation = df['Рекомендация'].sum()
        
        self.logger.info(f"Всего запланировано к отправке: {total_planned} шт.")
        self.logger.info(f"Всего коробов: {total_boxes}")
        
        if total_recommendation > 0:
            coverage_percentage = (total_planned / total_recommendation) * 100
            self.logger.info(f"Общее покрытие рекомендаций: {coverage_percentage:.1f}%")
        
        # По маркетплейсам
        self.logger.info("\nПо маркетплейсам:")
        for mp_type in ['OZON', 'WB']:
            mp_df = df[df['Маркетплейс'] == mp_type]
            if not mp_df.empty:
                mp_planned = mp_df['Запланировано'].sum()
                mp_boxes = mp_df['Коробов'].sum()
                mp_regions = mp_df['Кластер/Регион'].nunique()
                self.logger.info(f"  {mp_type}: {mp_planned} шт., {mp_boxes} коробов, {mp_regions} регионов")
        
        # По статусам
        self.logger.info("\nПо статусам поставок:")
        status_counts = df['Статус'].value_counts()
        for status, count in status_counts.items():
            status_planned = df[df['Статус'] == status]['Запланировано'].sum()
            self.logger.info(f"  {status}: {count} позиций, {status_planned} шт.")
        
        self.logger.info("-" * 50)