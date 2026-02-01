# supply_planner/algorithms/proportional_region.py
from typing import Dict, List, Any, Tuple
import logging

from .base_algorithm import BaseAlgorithm
from ..data_models import (
    MarketplaceType, PlannedShipment, ShipmentStatus,
    OzonRecommendation, WBRecommendation, Warehouse
)
from ..utils.calculations import (
    calculate_total_demand, sort_regions_by_demand,
    calculate_box_quantity, calculate_coverage
)

class ProportionalByRegion(BaseAlgorithm):
    """Алгоритм пропорционального распределения по регионам"""
    
    def calculate(self) -> Dict[str, Any]:
        self.logger.info(f"=== ОТЛАДКА ПРИОРИТЕТОВ ===")
        self.logger.info(f"shipments_order из params: {self.params.get('shipments_order')}")
        self.logger.info(f"Всего приоритетов: {len(self.priorities)}")
        
        # Активные приоритеты
        active = [p for p in self.priorities if p.should_ship]
        self.logger.info(f"Активных (should_ship=True): {len(active)}")
        
        for p in active:
            self.logger.info(f"  - {p.marketplace_type.value}: {p.region}")
        
        # Проверяем, что shipments_order действительно True
        actual_shipments_order = self.params.get('shipments_order', self.config.shipments_order)
        self.logger.info(f"Фактический shipments_order: {actual_shipments_order}")
        
        # Получаем параметры
        shipments_order = self.params.get('shipments_order', self.config.shipments_order)
        min_region_coverage = self.params.get('min_region_coverage', self.config.min_region_coverage)
        box_rounding = self.params.get('box_rounding_threshold', self.config.box_rounding_threshold)
        
        # Рассчитываем общий спрос
        total_demand = calculate_total_demand(
            self.ozon_recommendations,
            self.wb_recommendations,
            self.config.wb_days_coverage
        )
        
        # Сортируем регионы
        regions_order = sort_regions_by_demand(
            total_demand,
            shipments_order,
            self.priorities,
            self.logger 
        )
        
        self.logger.info(f"Обработка {len(regions_order)} регионов")
        self.logger.info(f"Минимальное покрытие региона: {min_region_coverage*100:.0f}%")
        
        # Инициализируем результаты
        all_shipments = []
        
        # Первый проход: обеспечиваем минимальное покрытие
        for mp_type_str, region in regions_order:
            mp_type = MarketplaceType(mp_type_str)
            
            if mp_type == MarketplaceType.OZON:
                shipments = self._process_ozon_region(region, min_region_coverage, box_rounding)
            else:
                shipments = self._process_wb_region(region, min_region_coverage, box_rounding)
            
            all_shipments.extend(shipments)
        
        # Второй проход: увеличиваем покрытие до 100% если остались остатки
        self._increase_coverage(all_shipments)
        
        # Обновляем склад для OZON поставок
        all_shipments = self._assign_warehouses_to_ozon_shipments(all_shipments)
        
        # Сохраняем результаты
        self.results['planned_shipments'] = all_shipments
        self.results['remaining_stocks'] = self._get_remaining_stocks()
        self.results['total_demand'] = total_demand
        self.results['total_shipped'] = sum(s.planned_quantity for s in all_shipments)
        
        # Логируем результаты
        self._log_distribution_results()
        
        return self.results
    
    def _process_ozon_region(
        self, 
        cluster: str,
        min_coverage: float,
        box_rounding: float
    ) -> List[PlannedShipment]:
        """Обрабатывает регион OZON"""
        # Фильтруем рекомендации по кластеру
        cluster_recommendations = [
            rec for rec in self.ozon_recommendations 
            if rec.cluster == cluster
        ]
        
        if not cluster_recommendations:
            return []
        
        shipments = []
        product_requirements = {}
        
        # Планируем поставки для каждого товара
        for rec in cluster_recommendations:
            shipment = self._plan_ozon_shipment(rec, cluster, min_coverage)
            if shipment and shipment.planned_quantity > 0:
                shipments.append(shipment)
                product_requirements[rec.article] = shipment.planned_quantity
        
        return shipments
    
    def _process_wb_region(
        self,
        region: str,
        min_coverage: float,
        box_rounding: float
    ) -> List[PlannedShipment]:
        """Обрабатывает регион WB"""
        # Фильтруем рекомендации по региону
        region_recommendations = [
            rec for rec in self.wb_recommendations
            if rec.region == region
        ]
        
        if not region_recommendations:
            return []
        
        shipments = []
        
        # Планируем поставки для каждого товара
        for rec in region_recommendations:
            shipment = self._plan_wb_shipment(rec, region, min_coverage)
            if shipment and shipment.planned_quantity > 0:
                shipments.append(shipment)
        
        return shipments
    
    def _increase_coverage(self, shipments: List[PlannedShipment]):
        """Увеличивает покрытие до 100% если есть остатки"""
        # Группируем поставки по товарам
        shipments_by_article = {}
        for shipment in shipments:
            if shipment.article not in shipments_by_article:
                shipments_by_article[shipment.article] = []
            shipments_by_article[shipment.article].append(shipment)
        
        # Для каждого товара пытаемся увеличить покрытие
        for article, article_shipments in shipments_by_article.items():
            product = self._get_product(article)
            if not product:
                continue
            
            available_stock = self._get_available_stock(article)
            if available_stock <= 0:
                continue
            
            # Сортируем поставки по покрытию (от меньшего к большему)
            article_shipments.sort(key=lambda x: x.coverage)
            
            for shipment in article_shipments:
                if shipment.coverage >= 0.99:  # Уже почти 100%
                    continue
                
                # Рассчитываем, сколько нужно добавить до 100%
                required_for_100 = shipment.recommendation - shipment.planned_quantity
                if required_for_100 <= 0:
                    continue
                
                # Ограничиваем доступным остатком
                to_add = min(required_for_100, available_stock)
                if to_add <= 0:
                    continue
                
                # Рассчитываем, сколько коробов нужно добавить
                box_size = shipment.multiplicity
                boxes_to_add = (to_add + box_size - 1) // box_size  # Округление вверх
                quantity_to_add = boxes_to_add * box_size
                
                # Проверяем, что хватает остатка
                if quantity_to_add > available_stock:
                    boxes_to_add = available_stock // box_size
                    quantity_to_add = boxes_to_add * box_size
                
                if quantity_to_add <= 0:
                    continue
                
                # Обновляем поставку
                shipment.planned_quantity += quantity_to_add
                shipment.boxes += boxes_to_add
                shipment.coverage = calculate_coverage(
                    shipment.planned_quantity, 
                    shipment.recommendation
                )
                
                # Обновляем остаток
                self._update_stock(article, quantity_to_add)
                available_stock -= quantity_to_add
                
                if shipment.coverage >= 0.99:
                    shipment.status = ShipmentStatus.OK
                    shipment.notes = "Достигнуто полное покрытие"
                else:
                    shipment.notes = f"Покрытие увеличено до {shipment.coverage*100:.1f}%"
                
                if available_stock <= 0:
                    break
    
    def _assign_warehouses_to_ozon_shipments(self, shipments: List[PlannedShipment]) -> List[PlannedShipment]:
        """Назначает склады для поставок OZON"""
        # Группируем поставки OZON по кластерам
        ozon_shipments_by_cluster = {}
        for shipment in shipments:
            if shipment.marketplace_type == MarketplaceType.OZON:
                if shipment.region not in ozon_shipments_by_cluster:
                    ozon_shipments_by_cluster[shipment.region] = []
                ozon_shipments_by_cluster[shipment.region].append(shipment)
        
        result_shipments = []
        
        # Обрабатываем каждый кластер
        for cluster, cluster_shipments in ozon_shipments_by_cluster.items():
            # Собираем требования по товарам
            product_requirements = {}
            for shipment in cluster_shipments:
                product_requirements[shipment.article] = shipment.planned_quantity
            
            # Находим лучший склад
            warehouse, actual_quantities, status = self._find_best_warehouse_for_cluster(
                cluster, product_requirements
            )
            
            # Обновляем поставки
            for shipment in cluster_shipments:
                if warehouse:
                    shipment.warehouse = warehouse.name
                    shipment.warehouse_limit = warehouse.max_shipment_size
                    
                    # Проверяем, не была ли поставка урезана из-за лимита склада
                    if status == "warehouse_limit":
                        actual_quantity = actual_quantities.get(shipment.article, 0)
                        if actual_quantity < shipment.planned_quantity:
                            shipment.planned_quantity = actual_quantity
                            shipment.boxes = shipment.planned_quantity // shipment.multiplicity
                            shipment.coverage = calculate_coverage(
                                shipment.planned_quantity, 
                                shipment.recommendation
                            )
                            shipment.status = ShipmentStatus.WAREHOUSE_LIMIT
                            shipment.notes = f"Ограничение склада: {warehouse.max_shipment_size} шт."
                
                elif status == "no_suitable_warehouse":
                    shipment.status = ShipmentStatus.WAREHOUSE_LIMIT
                    shipment.notes = "Нет подходящего склада в кластере"
                
                result_shipments.append(shipment)
        
        # Добавляем WB поставки (у них склад уже назначен)
        wb_shipments = [s for s in shipments if s.marketplace_type == MarketplaceType.WB]
        result_shipments.extend(wb_shipments)
        
        return result_shipments
    
    def _get_remaining_stocks(self) -> Dict[str, int]:
        """Возвращает остатки после распределения"""
        remaining = {}
        for stock in self.stocks:
            article = stock.article
            initial = stock.quantity
            shipped = sum(
                s.planned_quantity for s in self.results['planned_shipments'] 
                if s.article == article
            )
            remaining[article] = max(0, initial - shipped)
        return remaining