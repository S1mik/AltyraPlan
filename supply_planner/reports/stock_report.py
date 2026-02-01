# supply_planner/reports/stock_report.py
import pandas as pd
import os
from typing import List, Dict, Any
import logging

from ..data_models import Stock
from ..utils.file_utils import save_excel_file

class StockReport:
    """Генератор отчета по остаткам"""
    
    def __init__(self, config, logger: logging.Logger):
        self.config = config
        self.logger = logger
    
    def generate(self, data: Dict[str, Any], results: Dict[str, Any]):
        """Генерирует отчет по остаткам"""
        stocks = data.get('stocks', [])
        shipments = results.get('planned_shipments', [])
        
        if not stocks:
            self.logger.warning("Нет данных для отчета по остаткам")
            return
        
        self.logger.info("Создание отчета по остаткам...")
        
        # Создаем словарь для агрегации
        stock_dict = {stock.article: stock.quantity for stock in stocks}
        
        # Рассчитываем рекомендации и отправленные количества
        recommendations = {}
        shipped = {}
        
        for shipment in shipments:
            article = shipment.article
            recommendations[article] = recommendations.get(article, 0) + shipment.recommendation
            shipped[article] = shipped.get(article, 0) + shipment.planned_quantity
        
        # Создаем DataFrame
        rows = []
        all_articles = set(list(stock_dict.keys()) + list(recommendations.keys()))
        
        for article in sorted(all_articles):
            initial_stock = stock_dict.get(article, 0)
            recommendation = recommendations.get(article, 0)
            shipped_qty = shipped.get(article, 0)
            remaining = max(0, initial_stock - shipped_qty)
            
            # Находим название товара
            product_name = ""
            for shipment in shipments:
                if shipment.article == article:
                    product_name = shipment.product_name
                    break
            
            if not product_name:
                # Ищем в Product List
                products = data.get('products', [])
                for product in products:
                    if product.article == article:
                        product_name = product.name
                        break
            
            rows.append({
                'Артикул': article,
                'Наименование': product_name,
                'Остатки 1С': initial_stock,
                'Рекомендация по отправке': recommendation,
                'Отправлено': shipped_qty,
                'Остатки после отправки': remaining
            })
        
        df = pd.DataFrame(rows)
        
        # Сохраняем отчет
        output_file = os.path.join(
            self.config.base_path, 
            self.config.output_path, 
            "Отчет_по_остаткам.xlsx"
        )
        
        save_excel_file(df, output_file)
        
        # Логируем статистику
        self._log_statistics(df)
        
        return output_file
    
    def _log_statistics(self, df: pd.DataFrame):
        """Логирует статистику остатков"""
        self.logger.info("\nСТАТИСТИКА ОСТАТКОВ:")
        self.logger.info("-" * 50)
        
        initial_total = df['Остатки 1С'].sum()
        recommendation_total = df['Рекомендация по отправке'].sum()
        shipped_total = df['Отправлено'].sum()
        remaining_total = df['Остатки после отправки'].sum()
        
        self.logger.info(f"Начальные остатки: {initial_total} шт.")
        self.logger.info(f"Общая рекомендация: {recommendation_total} шт.")
        self.logger.info(f"Запланировано к отправке: {shipped_total} шт.")
        self.logger.info(f"Останется после отправки: {remaining_total} шт.")
        
        if recommendation_total > 0:
            coverage = (shipped_total / recommendation_total) * 100
            self.logger.info(f"Покрытие рекомендаций: {coverage:.1f}%")
        
        # Товары с недостаточными остатками
        shortage_df = df[df['Отправлено'] < df['Рекомендация по отправке']]
        if not shortage_df.empty:
            self.logger.info("\nТовары с недостаточными остатками:")
            for _, row in shortage_df.iterrows():
                shortage = row['Рекомендация по отправке'] - row['Отправлено']
                if shortage > 0:
                    self.logger.info(f"  {row['Артикул']}: не хватает {shortage} шт.")
        
        self.logger.info("-" * 50)