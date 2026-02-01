# supply_planner/algorithms/base_algorithm.py
from abc import ABC, abstractmethod
from typing import Dict, List, Tuple, Optional, Any
import logging

from ..data_models import (
    Product, Stock, OzonRecommendation, WBRecommendation,
    PriorityRegion, MarketplaceType, Warehouse, PlannedShipment, ShipmentStatus
)
from ..utils.calculations import (
    calculate_box_quantity, calculate_coverage,
    calculate_total_demand, sort_regions_by_demand
)
from ..utils.logger import LogMixin

class BaseAlgorithm(ABC, LogMixin):
    """Базовый класс для алгоритмов планирования поставок"""
    
    def __init__(self, config, data: Dict[str, Any], params: Dict[str, Any]):
        super().__init__()
        self.config = config
        self.data = data
        self.params = params
        
        # Извлекаем данные
        self.products: List[Product] = data.get('products', [])
        self.stocks: List[Stock] = data.get('stocks', [])
        self.ozon_recommendations: List[OzonRecommendation] = data.get('ozon_recommendations', [])
        self.ozon_warehouses: Dict[str, List[Warehouse]] = data.get('ozon_warehouses', {})
        self.wb_recommendations: List[WBRecommendation] = data.get('wb_recommendations', [])
        self.priorities: List[PriorityRegion] = data.get('priorities', [])
        
        # Кэши
        self._product_dict: Optional[Dict[str, Product]] = None
        self._stock_dict: Optional[Dict[str, int]] = None
        
        # Результаты
        self.results: Dict[str, Any] = {
            'planned_shipments': [],
            'remaining_stocks': {},
            'coverage_matrix': {},
            'total_demand': {},
            'total_shipped': 0
        }
    
    @abstractmethod
    def calculate(self) -> Dict[str, Any]:
        """Основной метод расчета - должен быть реализован в наследниках"""
        pass
    
    def _get_product(self, article: str) -> Optional[Product]:
        """Получает товар по артикулу"""
        if self._product_dict is None:
            self._product_dict = {p.article: p for p in self.products}
        return self._product_dict.get(article)
    
    def _get_stock(self, article: str) -> int:
        """Получает остаток товара по артикулу"""
        if self._stock_dict is None:
            self._stock_dict = {s.article: s.quantity for s in self.stocks}
        return self._stock_dict.get(article, 0)
    
    def _update_stock(self, article: str, quantity: int):
        """Обновляет остаток товара"""
        if self._stock_dict is None:
            self._stock_dict = {s.article: s.quantity for s in self.stocks}
        
        current_stock = self._stock_dict.get(article, 0)
        new_stock = max(0, current_stock - quantity)
        self._stock_dict[article] = new_stock
    
    def _get_available_stock(self, article: str) -> int:
        """Получает доступный остаток товара"""
        if self._stock_dict is None:
            self._stock_dict = {s.article: s.quantity for s in self.stocks}
        return self._stock_dict.get(article, 0)
    
    def _find_best_warehouse_for_cluster(
        self, 
        cluster: str, 
        product_requirements: Dict[str, int]  # артикул: требуемое количество
    ) -> Tuple[Optional[Warehouse], Dict[str, int], str]:
        """
        Находит лучший склад в кластере для заданных требований
        
        Returns:
            (warehouse, actual_quantities, status)
        """
        warehouses = self.ozon_warehouses.get(cluster, [])
        if not warehouses:
            return None, {}, "no_warehouses"
        
        # Фильтруем доступные склады
        available_warehouses = [
            w for w in warehouses 
            if w.can_accept
        ]
        
        if not available_warehouses:
            return None, {}, "no_suitable_warehouse"
        
        # Выбираем склад с максимальной вместимостью
        best_warehouse = None
        for warehouse in available_warehouses:
            if best_warehouse is None:
                best_warehouse = warehouse
            elif warehouse.max_shipment_size is None:  # Без ограничений
                best_warehouse = warehouse
                break
            elif best_warehouse.max_shipment_size is not None and \
                 warehouse.max_shipment_size > best_warehouse.max_shipment_size:
                best_warehouse = warehouse
        
        if best_warehouse is None:
            return None, {}, "no_suitable_warehouse"
        
        # Проверяем лимиты склада
        total_required = sum(product_requirements.values())
        
        if best_warehouse.max_shipment_size is None:
            # Без ограничений - отправляем всё
            return best_warehouse, product_requirements, "ok"
        elif total_required <= best_warehouse.max_shipment_size:
            # Вмещается полностью
            return best_warehouse, product_requirements, "ok"
        else:
            # Нужно урезать поставку до лимита
            # Распределяем пропорционально требованиям
            scale_factor = best_warehouse.max_shipment_size / total_required
            actual_quantities = {}
            
            for article, required in product_requirements.items():
                actual = int(required * scale_factor)
                if actual > 0:
                    actual_quantities[article] = actual
            
            return best_warehouse, actual_quantities, "warehouse_limit"
    
    def _plan_shipment_for_region(
        self,
        marketplace_type: MarketplaceType,
        region: str,
        region_recommendations: List,
        min_coverage: float
    ) -> List[PlannedShipment]:
        """
        Планирует поставки для региона/кластера
        """
        shipments = []
        
        for rec in region_recommendations:
            if marketplace_type == MarketplaceType.OZON:
                shipment = self._plan_ozon_shipment(rec, region, min_coverage)
            else:  # WB
                shipment = self._plan_wb_shipment(rec, region, min_coverage)
            
            if shipment:
                shipments.append(shipment)
        
        return shipments
    
    def _plan_ozon_shipment(
        self,
        recommendation: OzonRecommendation,
        cluster: str,
        min_coverage: float
    ) -> Optional[PlannedShipment]:
        """Планирует поставку OZON для одного товара в кластере"""
        article = recommendation.article
        product = self._get_product(article)
        
        if not product:
            self.logger.warning(f"Товар {article} не найден в Product List")
            return None
        
        # Получаем доступный остаток
        available_stock = self._get_available_stock(article)
        if available_stock <= 0:
            return PlannedShipment(
                marketplace_type=MarketplaceType.OZON,
                region=cluster,
                warehouse=None,
                article=article,
                product_name=recommendation.name,
                recommendation=recommendation.recommendation,
                warehouse_limit=None,
                planned_quantity=0,
                boxes=0,
                multiplicity=0,
                coverage=0.0,
                status=ShipmentStatus.STOCK_LIMIT,
                notes="Нет остатков"
            )
        
        # Рассчитываем количество для отправки
        required_quantity = recommendation.recommendation
        
        # Применяем минимальное покрытие
        if min_coverage < 1.0:
            required_quantity = int(required_quantity * min_coverage)
        
        # Ограничиваем доступным остатком
        required_quantity = min(required_quantity, available_stock)
        
        # Рассчитываем короба
        box_rounding = self.params.get('box_rounding_threshold', self.config.box_rounding_threshold)
        
        shipped_quantity, boxes_count, box_size = calculate_box_quantity(
            required_quantity=required_quantity,
            multiplicities=product.multiplicities,
            box_rounding_threshold=box_rounding,
            min_coverage=min_coverage
        )
        
        # ВАЖНОЕ ИСПРАВЛЕНИЕ: Проверяем, что shipped_quantity не превышает available_stock
        if shipped_quantity > available_stock:
            # Пересчитываем с учетом реального остатка
            max_boxes = available_stock // box_size
            if max_boxes == 0:
                # Не хватает даже на один короб
                return PlannedShipment(
                    marketplace_type=MarketplaceType.OZON,
                    region=cluster,
                    warehouse=None,
                    article=article,
                    product_name=recommendation.name,
                    recommendation=recommendation.recommendation,
                    warehouse_limit=None,
                    planned_quantity=0,
                    boxes=0,
                    multiplicity=box_size,
                    coverage=0.0,
                    status=ShipmentStatus.STOCK_LIMIT,
                    notes=f"Не хватает остатка для полного короба ({available_stock} из {box_size})"
                )
            
            shipped_quantity = max_boxes * box_size
            boxes_count = max_boxes
        
        # Обновляем остаток
        self._update_stock(article, shipped_quantity)
        
        # Рассчитываем покрытие
        coverage = calculate_coverage(shipped_quantity, recommendation.recommendation)
        
        # Определяем статус
        if shipped_quantity == 0:
            status = ShipmentStatus.STOCK_LIMIT
            notes = "Нет остатков"
        elif coverage >= 0.99:  # Практически 100%
            status = ShipmentStatus.OK
            notes = ""
        elif coverage >= min_coverage:
            status = ShipmentStatus.OK
            notes = f"Достигнуто минимальное покрытие {min_coverage*100:.0f}%"
        else:
            status = ShipmentStatus.PARAMETER
            notes = f"Покрытие {coverage*100:.1f}% ниже минимального {min_coverage*100:.0f}%"
        
        # Для OZON склад будет выбран позже на уровне кластера
        return PlannedShipment(
            marketplace_type=MarketplaceType.OZON,
            region=cluster,
            warehouse=None,  # Будет установлено позже
            article=article,
            product_name=recommendation.name,
            recommendation=recommendation.recommendation,
            warehouse_limit=None,
            planned_quantity=shipped_quantity,
            boxes=boxes_count,
            multiplicity=box_size,
            coverage=coverage,
            status=status,
            notes=notes
        )
    
    def _plan_wb_shipment(
        self,
        recommendation: WBRecommendation,
        region: str,
        min_coverage: float
    ) -> Optional[PlannedShipment]:
        """
        Планирует поставку WB для одного товара в регионе
        """
        article = recommendation.article
        product = self._get_product(article)
        
        if not product:
            self.logger.warning(f"Товар {article} не найден в Product List")
            return None
        
        # Получаем доступный остаток
        available_stock = self._get_available_stock(article)
        if available_stock <= 0:
            return PlannedShipment(
                marketplace_type=MarketplaceType.WB,
                region=region,
                warehouse="Склад",  # Константа для WB
                article=article,
                product_name=recommendation.name,
                recommendation=recommendation.get_recommendation(self.config.wb_days_coverage),
                warehouse_limit=None,  # Для WB лимиты неизвестны
                planned_quantity=0,
                boxes=0,
                multiplicity=0,
                coverage=0.0,
                status=ShipmentStatus.STOCK_LIMIT,
                notes="Нет остатков"
            )
        
        # Получаем рекомендацию на нужное количество дней
        required_quantity = recommendation.get_recommendation(self.config.wb_days_coverage)
        
        # Применяем минимальное покрытие
        if min_coverage < 1.0:
            required_quantity = int(required_quantity * min_coverage)
        
        # Ограничиваем доступным остатком
        required_quantity = min(required_quantity, available_stock)
        
        # Рассчитываем короба
        box_rounding = self.params.get('box_rounding_threshold', self.config.box_rounding_threshold)
        
        shipped_quantity, boxes_count, box_size = calculate_box_quantity(
            required_quantity=required_quantity,
            multiplicities=product.multiplicities,
            box_rounding_threshold=box_rounding,
            min_coverage=min_coverage
        )
        
        # Проверяем, что хватает остатка
        if shipped_quantity > available_stock:
            shipped_quantity = (available_stock // box_size) * box_size
            boxes_count = shipped_quantity // box_size
            
            if shipped_quantity == 0:
                return PlannedShipment(
                    marketplace_type=MarketplaceType.WB,
                    region=region,
                    warehouse="Склад",
                    article=article,
                    product_name=recommendation.name,
                    recommendation=recommendation.get_recommendation(self.config.wb_days_coverage),
                    warehouse_limit=None,
                    planned_quantity=0,
                    boxes=0,
                    multiplicity=box_size,
                    coverage=0.0,
                    status=ShipmentStatus.STOCK_LIMIT,
                    notes=f"Не хватает остатка для полного короба ({available_stock} из {box_size})"
                )
        
        # Рассчитываем покрытие
        original_recommendation = recommendation.get_recommendation(self.config.wb_days_coverage)
        coverage = calculate_coverage(shipped_quantity, original_recommendation)
        
        # Определяем статус
        if shipped_quantity == 0:
            status = ShipmentStatus.STOCK_LIMIT
            notes = "Нет остатков"
        elif coverage >= 0.99:
            status = ShipmentStatus.OK
            notes = ""
        elif coverage >= min_coverage:
            status = ShipmentStatus.OK
            notes = f"Достигнуто минимальное покрытие {min_coverage*100:.0f}%"
        else:
            status = ShipmentStatus.PARAMETER
            notes = f"Покрытие {coverage*100:.1f}% ниже минимального {min_coverage*100:.0f}%"
        
        return PlannedShipment(
            marketplace_type=MarketplaceType.WB,
            region=region,
            warehouse="Склад",
            article=article,
            product_name=recommendation.name,
            recommendation=original_recommendation,
            warehouse_limit=None,
            planned_quantity=shipped_quantity,
            boxes=boxes_count,
            multiplicity=box_size,
            coverage=coverage,
            status=status,
            notes=notes
        )
    
    def _aggregate_shipments_by_region(self, shipments: List[PlannedShipment]) -> Dict[str, List[PlannedShipment]]:
        """Группирует поставки по регионам"""
        aggregated = {}
        for shipment in shipments:
            key = (shipment.marketplace_type.value, shipment.region)
            if key not in aggregated:
                aggregated[key] = []
            aggregated[key].append(shipment)
        return aggregated
    
    def _log_distribution_results(self):
        """Логирует результаты распределения"""
        # Матрица покрытия
        coverage_matrix = {}
        
        for shipment in self.results['planned_shipments']:
            region = shipment.region
            article = shipment.article
            
            if region not in coverage_matrix:
                coverage_matrix[region] = {}
            
            if article not in coverage_matrix[region]:
                coverage_matrix[region][article] = 0
            
            # Используем максимальное покрытие для товара в регионе
            coverage_matrix[region][article] = max(
                coverage_matrix[region][article],
                shipment.coverage
            )
        
        # Логируем матрицу
        self.log_distribution_matrix(coverage_matrix, "Матрица распределения поставок")
        
        # Сводная статистика
        self.logger.info("\nСВОДНАЯ СТАТИСТИКА:")
        self.logger.info("-" * 40)
        
        total_shipped = sum(s.planned_quantity for s in self.results['planned_shipments'])
        total_boxes = sum(s.boxes for s in self.results['planned_shipments'])
        
        self.logger.info(f"Всего запланировано к отправке: {total_shipped} шт.")
        self.logger.info(f"Всего коробов: {total_boxes}")
        
        # По маркетплейсам
        for mp_type in [MarketplaceType.OZON, MarketplaceType.WB]:
            mp_shipments = [s for s in self.results['planned_shipments'] if s.marketplace_type == mp_type]
            if mp_shipments:
                mp_shipped = sum(s.planned_quantity for s in mp_shipments)
                mp_boxes = sum(s.boxes for s in mp_shipments)
                mp_regions = len(set(s.region for s in mp_shipments))
                self.logger.info(f"\n{mp_type.value}:")
                self.logger.info(f"  - Отправлено: {mp_shipped} шт.")
                self.logger.info(f"  - Коробов: {mp_boxes}")
                self.logger.info(f"  - Регионов: {mp_regions}")
        
        self.logger.info("-" * 40)