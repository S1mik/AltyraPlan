# supply_planner/data_loader.py
import pandas as pd
import numpy as np
import os 
from typing import Dict, List, Optional, Any
import re

from .config import Config
from .data_models import (
    Product, Stock, OzonRecommendation, WBRecommendation, 
    PriorityRegion, MarketplaceType, Warehouse
)
from .utils.file_utils import find_file_by_pattern, load_excel_file
import logging

logger = logging.getLogger(__name__)

class DataLoader:
    """Загрузчик данных из файлов"""
    
    def __init__(self, config: Config, logger: logging.Logger):
        self.config = config
        self.logger = logger
    
    def load_all_data(self) -> Dict[str, Any]:
        """Загружает все необходимые данные"""
        data = {}
        
        try:
            # 1. Product List
            data['products'] = self.load_products()
            if not data['products']:
                raise ValueError("Не удалось загрузить Product List")
            
            # 2. Остатки
            data['stocks'] = self.load_stocks()
            
            # 3. OZON данные
            data['ozon_recommendations'] = self.load_ozon_recommendations()
            data['ozon_warehouses'] = self.load_ozon_warehouses()
            
            # 4. WB данные
            data['wb_recommendations'] = self.load_wb_recommendations()
            
            # 5. Приоритеты
            data['priorities'] = self.load_priorities()
            
            return data
            
        except Exception as e:
            self.logger.error(f"Ошибка при загрузке данных: {str(e)}")
            raise
    
    def load_products(self) -> List[Product]:
        """Загружает Product List"""
        file_path = os.path.join(self.config.base_path, self.config.product_list_file)
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Файл Product List не найден: {file_path}")
        
        df = load_excel_file(file_path)
        if df is None:
            raise ValueError("Не удалось загрузить Product List")
        
        products = []
        for _, row in df.iterrows():
            try:
                article = str(row['Артикул']).strip()
                name = str(row['Название товара']).strip()
                multiplicity_str = str(row['Кратность']).strip()
                
                # Парсим кратность
                multiplicities = []
                if '/' in multiplicity_str:
                    # Формат "84/42"
                    parts = multiplicity_str.split('/')
                    for part in parts:
                        if part.strip().isdigit():
                            multiplicities.append(int(part.strip()))
                elif multiplicity_str.isdigit():
                    # Просто число
                    multiplicities.append(int(multiplicity_str))
                else:
                    self.logger.warning(f"Некорректный формат кратности для товара {article}: {multiplicity_str}")
                    continue
                
                if not multiplicities:
                    self.logger.error(f"Не удалось определить кратность для товара {article}")
                    continue
                
                product = Product(
                    article=article,
                    name=name,
                    multiplicities=multiplicities
                )
                products.append(product)
                
            except Exception as e:
                self.logger.error(f"Ошибка при обработке товара: {str(e)}")
                continue
        
        self.logger.info(f"Загружено товаров: {len(products)}")
        return products
    
    def load_stocks(self) -> List[Stock]:
        """Загружает остатки из 1С"""
        file_path = find_file_by_pattern(
            self.config.base_path, 
            self.config.stock_file_pattern
        )
        
        if not file_path:
            self.logger.warning("Файл остатков не найден")
            return []
        
        df = load_excel_file(file_path)
        if df is None:
            self.logger.warning("Не удалось загрузить файл остатков")
            return []
        
        stocks = []
        for _, row in df.iterrows():
            try:
                article = str(row['Артикул']).strip()
                quantity = int(row['Остатки'])
                
                stock = Stock(article=article, quantity=quantity)
                stocks.append(stock)
                
            except Exception as e:
                self.logger.warning(f"Ошибка при обработке остатка: {str(e)}")
                continue
        
        self.logger.info(f"Загружено остатков: {len(stocks)}")
        return stocks
    
    def load_ozon_recommendations(self) -> List[OzonRecommendation]:
        """Загружает рекомендации OZON"""
        file_path = find_file_by_pattern(
            os.path.join(self.config.base_path, self.config.ozon_input_path),
            self.config.ozon_recommendations_pattern
        )
        
        if not file_path:
            self.logger.warning("Файл рекомендаций OZON не найден")
            return []
        
        # Пропускаем первые 5 строк (служебная информация)
        df = load_excel_file(file_path, skiprows=5)
        if df is None:
            self.logger.warning("Не удалось загрузить рекомендации OZON")
            return []
        
        recommendations = []
        for _, row in df.iterrows():
            try:
                # Фильтруем только FBO и срочные поставки
                scheme = str(row.get('Схема продаж', '')).strip()
                if scheme != 'FBO':
                    continue
                
                recommendation_type = str(row.get('Рекомендация', '')).strip()
                if recommendation_type != 'Срочно поставить':
                    continue
                
                sku = str(row['SKU']).strip()
                article = str(row['Артикул']).strip()
                name = str(row['Название товара']).strip()
                recommendation = int(row['Рекомендуемая поставка, шт на 28 дней'])
                cluster = str(row['Кластер']).strip()
                avg_delivery_time = float(row.get('Среднее время доставки, ч', 0))
                daily_sales_qty = float(row.get('Среднесуточные продажи, шт. за 28дн', 0))
                fbo_stock = int(row.get('Остаток FBO, шт', 0))
                
                ozon_rec = OzonRecommendation(
                    sku=sku,
                    article=article,
                    name=name,
                    recommendation=recommendation,
                    cluster=cluster,
                    recommendation_type=recommendation_type,
                    avg_delivery_time=avg_delivery_time,
                    daily_sales_qty=daily_sales_qty,
                    fbo_stock=fbo_stock
                )
                recommendations.append(ozon_rec)
                
            except Exception as e:
                self.logger.warning(f"Ошибка при обработке рекомендации OZON: {str(e)}")
                continue
        
        self.logger.info(f"Загружено рекомендаций OZON: {len(recommendations)}")
        return recommendations
    
    def load_ozon_warehouses(self) -> Dict[str, List[Warehouse]]:
        """
        Загружает ограничения складов OZON
        Возвращает: {кластер: [склады]}
        """
        file_path = find_file_by_pattern(
            os.path.join(self.config.base_path, self.config.ozon_input_path),
            self.config.ozon_restrictions_pattern
        )
        
        if not file_path:
            self.logger.warning("Файл ограничений складов OZON не найден")
            return {}
        
        try:
            # Читаем все листы Excel
            xls = pd.ExcelFile(file_path)
            warehouses_by_cluster = {}
            
            for sheet_name in xls.sheet_names:
                # Пропускаем первые 3 строки
                df = pd.read_excel(file_path, sheet_name=sheet_name, skiprows=3)
                
                cluster = sheet_name.strip()
                warehouses = []
                
                for _, row in df.iterrows():
                    try:
                        can_accept = str(row.get('Возможно ли поставить товар', '')).strip() == 'Да'
                        is_equipped = str(row.get('Склад оборудован под хранение товара', '')).strip() == 'Оборудован'
                        warehouse_name = str(row.get('Склад', '')).strip()
                        
                        # Парсим максимальный размер поставки
                        max_shipment_str = str(row.get('Максимальный размер поставки', '')).strip()
                        max_shipment = None
                        
                        if max_shipment_str == 'Без ограничений':
                            max_shipment = None  # Бесконечность
                        elif max_shipment_str.isdigit():
                            max_shipment = int(max_shipment_str)
                        elif max_shipment_str == '-' or max_shipment_str == '0':
                            max_shipment = 0  # Нельзя поставить
                        else:
                            # Пытаемся извлечь число из строки
                            numbers = re.findall(r'\d+', max_shipment_str)
                            if numbers:
                                max_shipment = int(numbers[0])
                            else:
                                max_shipment = 0
                        
                        # Проверяем доступность склада
                        is_available = can_accept and is_equipped and (max_shipment is None or max_shipment > 0)
                        
                        warehouse = Warehouse(
                            name=warehouse_name,
                            cluster=cluster,
                            can_accept=is_available,
                            max_shipment_size=max_shipment
                        )
                        
                        warehouses.append(warehouse)
                        
                    except Exception as e:
                        self.logger.warning(f"Ошибка при обработке склада {sheet_name}: {str(e)}")
                        continue
                
                if warehouses:
                    warehouses_by_cluster[cluster] = warehouses
            
            self.logger.info(f"Загружено складов OZON: {sum(len(w) for w in warehouses_by_cluster.values())}")
            return warehouses_by_cluster
            
        except Exception as e:
            self.logger.error(f"Ошибка при загрузке складов OZОН: {str(e)}")
            return {}
    
    def load_wb_recommendations(self) -> List[WBRecommendation]:
        """Загружает рекомендации WB"""
        wb_input_path = os.path.join(self.config.base_path, self.config.wb_input_path)
        
        # Проверяем существование папки
        if not os.path.exists(wb_input_path):
            self.logger.error(f"Папка WB_in не существует: {wb_input_path}")
            self.logger.info(f"Создаю папку: {wb_input_path}")
            os.makedirs(wb_input_path, exist_ok=True)
            return []
        
        # Ищем файлы
        import glob
        all_files = glob.glob(os.path.join(wb_input_path, "*.xlsx"))
        self.logger.info(f"Найдено Excel файлов в WB_in: {len(all_files)}")
        
        if not all_files:
            self.logger.error(f"В папке {wb_input_path} нет Excel файлов")
            # Покажем содержимое папки
            try:
                files_in_dir = os.listdir(wb_input_path)
                self.logger.info(f"Содержимое папки WB_in: {files_in_dir}")
            except:
                pass
            return []
        
        # Логируем найденные файлы
        # for f in all_files:
        #     filename = os.path.basename(f)
        #     self.logger.info(f"  - {filename} (размер: {os.path.getsize(f)} байт)")
        
        # Ищем файл по шаблону
        file_path = find_file_by_pattern(
            wb_input_path,
            self.config.wb_recommendations_pattern
        )
        
        if not file_path:
            self.logger.error(f"Файл по шаблону '{self.config.wb_recommendations_pattern}' не найден")
            self.logger.info(f"Попробую загрузить первый найденный файл: {all_files[0]}")
            file_path = all_files[0]
        
        self.logger.info(f"Загрузка файла WB: {file_path}")
        
        # Пробуем разные варианты загрузки
        df = None
        skiprows = 0
        
        # Вариант 1: Пробуем прочитать без пропуска строк
        try:
            df = pd.read_excel(file_path)
            self.logger.info("Файл загружен без пропуска строк")
        except Exception as e1:
            self.logger.warning(f"Ошибка при загрузке без пропуска строк: {e1}")
            
            # Вариант 2: Пробуем пропустить 1 строку
            try:
                df = pd.read_excel(file_path, skiprows=1)
                skiprows = 1
                self.logger.info("Файл загружен с пропуском 1 строки")
            except Exception as e2:
                self.logger.warning(f"Ошибка при загрузке с пропуском 1 строки: {e2}")
                
                # Вариант 3: Пробуем пропустить 2 строки
                try:
                    df = pd.read_excel(file_path, skiprows=2)
                    skiprows = 2
                    self.logger.info("Файл загружен с пропуском 2 строк")
                except Exception as e3:
                    self.logger.error(f"Ошибка при загрузке с пропуском 2 строк: {e3}")
                    return []
        
        if df is None or df.empty:
            self.logger.error("DataFrame пустой или не загружен")
            return []
        
        # self.logger.info(f"Размер DataFrame WB: {len(df)} строк, {len(df.columns)} колонок")
        # self.logger.info(f"Первые 5 строк:")
        # self.logger.info(df.head().to_string())
        
        # Проверяем наличие обязательных колонок
        required_columns = ['Артикул продавца', 'Регион', 'Баркоды']
        missing_columns = [col for col in required_columns if col not in df.columns]
        
        if missing_columns:
            self.logger.warning(f"Отсутствуют колонки: {missing_columns}")
            self.logger.info(f"Доступные колонки: {list(df.columns)}")
            
            # Пробуем найти колонки с другими названиями
            column_mapping = {}
            for required in required_columns:
                for actual in df.columns:
                    if required.lower() in actual.lower():
                        column_mapping[required] = actual
                        self.logger.info(f"  Найдена колонка '{actual}' для '{required}'")
                        break
            
            if len(column_mapping) < len(required_columns):
                self.logger.error(f"Не удалось найти все обязательные колонки")
                return []
        else:
            column_mapping = {col: col for col in required_columns}
        
        recommendations = []
        processed_count = 0
        skipped_count = 0
        
        for idx, row in df.iterrows():
            try:
                region = str(row.get(column_mapping['Регион'], '')).strip()
                
                # Игнорируем строку "Все регионы"
                if region == 'Все регионы' or region == '':
                    skipped_count += 1
                    continue
                
                # Проверяем уровень остатка
                level_col = None
                for col in df.columns:
                    if 'уровень' in col.lower() or 'остатк' in col.lower():
                        level_col = col
                        break
                
                if level_col:
                    level_val = row.get(level_col)
                    # Проверяем NaN, None и пустые строки
                    if pd.isna(level_val) or level_val is None or str(level_val).strip() == '':
                        # Пустое значение - обрабатываем строку
                        pass
                    else:
                        # Есть значение уровня - пропускаем строку
                        level_str = str(level_val).strip()
                        if level_str.lower() in ['критично мало', 'оптимально', 'много', 'мало']:
                            skipped_count += 1
                            continue
                
                article = str(row.get(column_mapping['Артикул продавца'], '')).strip()
                if not article or article == '':
                    self.logger.warning(f"Строка {idx}: пустой артикул")
                    skipped_count += 1
                    continue
                
                # Название товара
                name_col = None
                for col in df.columns:
                    if 'наимен' in col.lower() or 'назван' in col.lower():
                        name_col = col
                        break
                
                name = str(row.get(name_col, '')).strip() if name_col else f"Товар {article}"
                
                # Баркод
                barcode = str(row.get(column_mapping['Баркоды'], '')).strip()
                if ',' in barcode:
                    barcodes = [b.strip() for b in barcode.split(',')]
                    barcode = barcodes[0] if barcodes else ''
                
                # Склады
                warehouse_col = None
                for col in df.columns:
                    if 'склад' in col.lower():
                        warehouse_col = col
                        break
                
                warehouses_str = str(row.get(warehouse_col, '')).strip() if warehouse_col else ''
                warehouses = [w.strip() for w in warehouses_str.split(',')] if warehouses_str else []
                
                # Рекомендации
                rec_14 = 0
                rec_21 = 0
                rec_28 = 0
                rec_56 = 0
                
                for col in df.columns:
                    col_lower = col.lower()
                    if 'рекомендуем отгрузить' in col_lower:
                        if '14' in col_lower or 'хватит на 14' in col_lower:
                            rec_14 = int(float(row.get(col, 0)))
                        elif '21' in col_lower or 'хватит на 21' in col_lower:
                            rec_21 = int(float(row.get(col, 0)))
                        elif '28' in col_lower or 'хватит на 28' in col_lower:
                            rec_28 = int(float(row.get(col, 0)))
                        elif '56' in col_lower or 'хватит на 56' in col_lower:
                            rec_56 = int(float(row.get(col, 0)))
                
                # Остаток в регионе
                stock_col = None
                for col in df.columns:
                    if 'остаток в регион' in col.lower():
                        stock_col = col
                        break
                
                stock_in_region = int(float(row.get(stock_col, 0))) if stock_col else 0
                
                # Продажи в день
                sales_col = None
                for col in df.columns:
                    if 'среднее количество заказов' in col.lower():
                        sales_col = col
                        break
                
                daily_orders = float(row.get(sales_col, 0)) if sales_col else 0.0
                
                # Уровень остатка (уже проверяли)
                level = ''
                
                # Текстовая рекомендация
                rec_text_col = None
                for col in df.columns:
                    if 'рекомендация' in col.lower() and 'отгрузить' not in col.lower():
                        rec_text_col = col
                        break
                
                recommendation_text = str(row.get(rec_text_col, '')).strip() if rec_text_col else ''
                
                wb_rec = WBRecommendation(
                    article=article,
                    name=name,
                    barcode=barcode,
                    recommendation_14=rec_14,
                    recommendation_21=rec_21,
                    recommendation_28=rec_28,
                    recommendation_56=rec_56,
                    region=region,
                    warehouses=warehouses,
                    stock_in_region=stock_in_region,
                    daily_orders=daily_orders,
                    level=level,
                    recommendation_text=recommendation_text
                )
                
                recommendations.append(wb_rec)
                processed_count += 1
                
            except Exception as e:
                self.logger.warning(f"Ошибка при обработке строки {idx} WB: {str(e)}")
                skipped_count += 1
                continue
        
        self.logger.info(f"Загружено рекомендаций WB: {processed_count} (пропущено: {skipped_count})")
        
        # Если не загрузилось, покажем пример данных
        # if processed_count == 0 and len(df) > 0:
        #     self.logger.info("Пример данных из файла (первая строка):")
        #     sample_row = df.iloc[0]
        #     for col in df.columns:
        #         self.logger.info(f"  {col}: {sample_row.get(col, '')}")
        
        return recommendations
    
    def load_priorities(self) -> List[PriorityRegion]:
        """Загружает приоритеты поставок"""
        file_path = os.path.join(self.config.base_path, self.config.priority_file)
        
        if not os.path.exists(file_path):
            self.logger.info(f"Файл приоритетов не найден: {file_path}")
            return []
        
        df = load_excel_file(file_path)
        if df is None:
            self.logger.warning("Не удалось загрузить файл приоритетов")
            return []
        
        priorities = []
        for idx, row in df.iterrows():
            try:
                marketplace_str = str(row.get('Тип маркетплейса', '')).strip().upper()
                
                # Пропускаем пустые строки
                if not marketplace_str:
                    continue
                    
                # Обработка разных вариантов написания
                if marketplace_str in ['ОЗОН', 'OZON', 'OЗОН']:
                    marketplace_type = MarketplaceType.OZON
                elif marketplace_str in ['ВБ', 'WB', 'WБ']:
                    marketplace_type = MarketplaceType.WB
                else:
                    self.logger.warning(f"Некорректный тип маркетплейса: '{marketplace_str}'")
                    continue
                
                region = str(row.get('Кластер/Регион', '')).strip()
                if not region:
                    continue
                
                # Преобразуем значение в число
                should_ship_val = row.get('Надо отгружать?', 0)
                if isinstance(should_ship_val, str):
                    should_ship = should_ship_val.strip() in ['1', 'да', 'yes', 'true']
                else:
                    should_ship = bool(int(should_ship_val))
                
                priority = PriorityRegion(
                    marketplace_type=marketplace_type,
                    region=region,
                    should_ship=should_ship,
                    order=idx
                )
                priorities.append(priority)
                
            except Exception as e:
                self.logger.warning(f"Ошибка при обработке приоритета строка {idx}: {str(e)}")
                continue
        
        self.logger.info(f"Загружено приоритетов: {len(priorities)}")
        return priorities