# supply_planner/data_models.py
from typing import List, Dict, Optional, Tuple, Any
from dataclasses import dataclass, field
from enum import Enum

class MarketplaceType(str, Enum):
    OZON = "OZON"
    WB = "WB"

class ShipmentStatus(str, Enum):
    OK = "ok"
    STOCK_LIMIT = "stock_limit"
    WAREHOUSE_LIMIT = "warehouse_limit"
    PARAMETER = "parameter"
    NO_SUITABLE_WAREHOUSE = "no_suitable_warehouse"

@dataclass
class Product:
    """Товар из Product List"""
    article: str  # Может быть "1019,2023"
    name: str
    multiplicities: List[int] = field(default_factory=list)  # [72] или [84, 42]
    
    def get_best_multiplicity(self, quantity: int) -> Tuple[int, int]:
        """
        Возвращает (количество коробов, количество в коробе) для заданного количества
        с учетом кратности и параметра box_rounding_threshold
        """
        if not self.multiplicities:
            raise ValueError(f"Нет данных по кратности для товара {self.article}")
        
        # Используем наибольшую кратность (самый большой короб)
        best_multiplicity = max(self.multiplicities)
        
        # Рассчитываем количество коробов
        full_boxes = quantity // best_multiplicity
        remainder = quantity % best_multiplicity
        
        # Проверяем, нужно ли добавить дополнительный короб
        if remainder > 0:
            remainder_ratio = remainder / best_multiplicity
            # Если остаток больше порога - добавляем короб
            if remainder_ratio >= self.box_rounding_threshold:
                full_boxes += 1
        
        return full_boxes, best_multiplicity
    
    def calculate_boxes(self, quantity: int, box_rounding_threshold: float) -> Tuple[int, int, int]:
        """
        Рассчитывает количество коробов для отправки
        Возвращает: (отправляемое количество, количество коробов, размер короба)
        """
        if not self.multiplicities:
            raise ValueError(f"Нет данных по кратности для товара {self.article}")
        
        # Используем наибольшую кратность
        multiplicity = max(self.multiplicities)
        
        boxes_needed = quantity // multiplicity
        remainder = quantity % multiplicity
        
        if remainder > 0:
            remainder_ratio = remainder / multiplicity
            if remainder_ratio >= box_rounding_threshold:
                boxes_needed += 1
        
        shipped_quantity = boxes_needed * multiplicity
        return shipped_quantity, boxes_needed, multiplicity
    
    @property
    def box_rounding_threshold(self):
        # Будет установлено из конфига
        return 0.1

@dataclass
class Stock:
    """Остатки товара"""
    article: str
    quantity: int

@dataclass
class PriorityRegion:
    """Приоритетный регион из файла priority_shipmemts"""
    marketplace_type: MarketplaceType
    region: str
    should_ship: bool
    order: int  # Порядок в файле

@dataclass
class Warehouse:
    """Склад OZON"""
    name: str
    cluster: str
    can_accept: bool
    max_shipment_size: Optional[int]  # None = без ограничений
    
    def can_accept_quantity(self, quantity: int) -> bool:
        """Проверяет, может ли склад принять указанное количество"""
        if not self.can_accept:
            return False
        if self.max_shipment_size is None:  # "Без ограничений"
            return True
        return quantity <= self.max_shipment_size

@dataclass
class OzonRecommendation:
    """Рекомендация поставки от OZON"""
    sku: str
    article: str
    name: str
    recommendation: int  # Рекомендуемая поставка, шт на 28 дней
    cluster: str
    recommendation_type: str  # "Срочно поставить", "Скоро поставить" и т.д.
    avg_delivery_time: float  # Среднее время доставки, ч
    daily_sales_qty: float  # Среднесуточные продажи, шт.
    fbo_stock: int  # Остаток FBO, шт
    
    def is_urgent(self) -> bool:
        """Является ли рекомендация срочной"""
        return self.recommendation_type == "Срочно поставить"

@dataclass
class WBRecommendation:
    """Рекомендация поставки от WB"""
    article: str
    name: str
    barcode: str
    recommendation_14: int
    recommendation_21: int
    recommendation_28: int
    recommendation_56: int
    region: str
    warehouses: List[str]  # Склады в регионе
    stock_in_region: int  # Остаток в регионе
    daily_orders: float  # Среднее количество заказов в день
    level: str  # Уровень остатка
    recommendation_text: str  # Текстовая рекомендация
    
    def get_recommendation(self, days: int = 28) -> int:
        """Получает рекомендацию на указанное количество дней"""
        if days == 14:
            return self.recommendation_14
        elif days == 21:
            return self.recommendation_21
        elif days == 28:
            return self.recommendation_28
        elif days == 56:
            return self.recommendation_56
        else:
            raise ValueError(f"Неподдерживаемое количество дней: {days}")

@dataclass
class PlannedShipment:
    """Плановая поставка"""
    marketplace_type: MarketplaceType
    region: str
    warehouse: Optional[str]  # Только для OZON
    article: str
    product_name: str
    recommendation: int
    warehouse_limit: Optional[int]  # Лимит склада
    planned_quantity: int
    boxes: int
    multiplicity: int
    coverage: float  # Планируемое количество / рекомендация
    status: ShipmentStatus
    notes: str = ""