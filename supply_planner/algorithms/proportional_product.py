# supply_planner/algorithms/proportional_product.py
from typing import Dict, List, Any, Optional  
import logging

from .base_algorithm import BaseAlgorithm
from ..data_models import (
    MarketplaceType, PlannedShipment, ShipmentStatus,
    OzonRecommendation, WBRecommendation
)
from ..utils.calculations import (
    calculate_total_demand, sort_regions_by_demand,
    calculate_box_quantity, calculate_coverage
)

class ProportionalByProduct(BaseAlgorithm):
    """Алгоритм пропорционального распределения по товарам"""
    
    def calculate(self) -> Dict[str, Any]:
        """Реализация алгоритма пропорционального распределения по товарам"""
        self.logger.info("Запуск алгоритма ProportionalByProduct")
        
        # Получаем параметры
        shipments_order = self.params.get('shipments_order', self.config.shipments_order)
        min_product_coverage = self.params.get('min_product_coverage', self.config.min_product_coverage)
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
            self.priorities
        )
        
        self.logger.info(f"Обработка {len(regions_order)} регионов")
        self.logger.info(f"Минимальное покрытие товара: {min_product_coverage*100:.0f}%")
        
        # Собираем все рекомендации по товарам
        all_recommendations = self._collect_all_recommendations()
        
        # Распределяем товары по регионам
        all_shipments = self._distribute_products_by_regions(
            all_recommendations, regions_order, min_product_coverage, box_rounding
        )
        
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
    
    def _collect_all_recommendations(self) -> Dict[str, List]:
        """Собирает все рекомендации по товарам"""
        recommendations_by_article = {}
        
        # OZON рекомендации
        for rec in self.ozon_recommendations:
            if rec.article not in recommendations_by_article:
                recommendations_by_article[rec.article] = []
            recommendations_by_article[rec.article].append({
                'type': 'OZON',
                'data': rec,
                'region': rec.cluster
            })
        
        # WB рекомендации
        for rec in self.wb_recommendations:
            if rec.article not in recommendations_by_article:
                recommendations_by_article[rec.article] = []
            recommendations_by_article[rec.article].append({
                'type': 'WB',
                'data': rec,
                'region': rec.region
            })
        
        return recommendations_by_article
    
    def _distribute_products_by_regions(
        self,
        recommendations_by_article: Dict[str, List],
        regions_order: List[tuple],
        min_coverage: float,
        box_rounding: float
    ) -> List[PlannedShipment]:
        """Распределяет товары по регионам"""
        all_shipments = []
        
        # Для каждого товара распределяем по регионам
        for article, article_recommendations in recommendations_by_article.items():
            product = self._get_product(article)
            if not product:
                self.logger.warning(f"Товар {article} не найден в Product List")
                continue
            
            available_stock = self._get_available_stock(article)
            if available_stock <= 0:
                self.logger.info(f"Товар {article}: нет остатков")
                continue
            
            self.logger.info(f"Распределение товара {article} (остаток: {available_stock})")
            
            # Распределяем по одному коробу на регион
            boxes_distributed = 0
            
            for mp_type_str, region in regions_order:
                if available_stock <= 0:
                    break
                
                # Находим рекомендацию для этого региона
                region_rec = None
                for rec in article_recommendations:
                    if rec['type'] == mp_type_str and rec['region'] == region:
                        region_rec = rec
                        break
                
                if not region_rec:
                    continue
                
                # Рассчитываем, нужно ли отправлять в этот регион
                shipment = self._create_shipment_for_product_region(
                    product, region_rec, region, min_coverage, box_rounding
                )
                
                if shipment and shipment.planned_quantity > 0:
                    # Проверяем, хватает ли остатка
                    if shipment.planned_quantity <= available_stock:
                        all_shipments.append(shipment)
                        available_stock -= shipment.planned_quantity
                        boxes_distributed += shipment.boxes
                    else:
                        # Не хватает остатка - уменьшаем поставку
                        shipment.planned_quantity = (available_stock // shipment.multiplicity) * shipment.multiplicity
                        shipment.boxes = shipment.planned_quantity // shipment.multiplicity
                        
                        if shipment.planned_quantity > 0:
                            shipment.coverage = calculate_coverage(
                                shipment.planned_quantity,
                                shipment.recommendation
                            )
                            shipment.status = ShipmentStatus.STOCK_LIMIT
                            shipment.notes = f"Осталось только {available_stock} шт."
                            
                            all_shipments.append(shipment)
                            available_stock = 0
                        break
            
            self.logger.info(f"  - Распределено коробов: {boxes_distributed}")
            self.logger.info(f"  - Осталось: {available_stock}")
        
        return all_shipments
    
    def _create_shipment_for_product_region(
        self,
        product,
        region_rec: Dict,
        region: str,
        min_coverage: float,
        box_rounding: float
    ) -> Optional[PlannedShipment]:
        """Создает поставку для товара в регионе"""
        mp_type = region_rec['type']
        data = region_rec['data']
        
        if mp_type == 'OZON':
            return self._create_ozon_shipment(product, data, region, min_coverage, box_rounding)
        else:  # WB
            return self._create_wb_shipment(product, data, region, min_coverage, box_rounding)
    
    def _create_ozon_shipment(
        self,
        product,
        recommendation: OzonRecommendation,
        cluster: str,
        min_coverage: float,
        box_rounding: float
    ) -> Optional[PlannedShipment]:
        """Создает поставку OZON для алгоритма по товарам"""
        article = recommendation.article
        
        # Рассчитываем, нужно ли отправлять короб
        required_quantity = recommendation.recommendation
        
        # Проверяем минимальное покрытие
        shipment_needed = False
        
        if min_coverage < 1.0:
            min_required = int(required_quantity * min_coverage)
            # Если даже минимальное требование больше 0, нужна поставка
            if min_required > 0:
                shipment_needed = True
        else:
            # Если требуется полное покрытие и есть рекомендация
            if required_quantity > 0:
                shipment_needed = True
        
        if not shipment_needed:
            return None
        
        # Определяем размер короба
        box_size = max(product.multiplicities)
        
        # Для алгоритма по товарам отправляем по одному коробу
        shipped_quantity = box_size
        boxes_count = 1
        
        # Рассчитываем покрытие
        coverage = calculate_coverage(shipped_quantity, required_quantity)
        
        # Определяем статус
        if coverage >= min_coverage:
            status = ShipmentStatus.OK
            notes = f"Отправлен 1 короб ({box_size} шт.)"
        else:
            status = ShipmentStatus.PARAMETER
            notes = f"1 короб ({box_size} шт.), покрытие {coverage*100:.1f}%"
        
        return PlannedShipment(
            marketplace_type=MarketplaceType.OZON,
            region=cluster,
            warehouse=None,  # Будет установлено позже
            article=article,
            product_name=recommendation.name,
            recommendation=required_quantity,
            warehouse_limit=None,
            planned_quantity=shipped_quantity,
            boxes=boxes_count,
            multiplicity=box_size,
            coverage=coverage,
            status=status,
            notes=notes
        )
    
    def _create_wb_shipment(
        self,
        product,
        recommendation: WBRecommendation,
        region: str,
        min_coverage: float,
        box_rounding: float
    ) -> Optional[PlannedShipment]:
        """Создает поставку WB для алгоритма по товарам"""
        article = recommendation.article
        
        # Получаем рекомендацию на нужное количество дней
        required_quantity = recommendation.get_recommendation(self.config.wb_days_coverage)
        
        # Проверяем минимальное покрытие
        shipment_needed = False
        
        if min_coverage < 1.0:
            min_required = int(required_quantity * min_coverage)
            if min_required > 0:
                shipment_needed = True
        else:
            if required_quantity > 0:
                shipment_needed = True
        
        if not shipment_needed:
            return None
        
        # Определяем размер короба
        box_size = max(product.multiplicities)
        
        # Отправляем по одному коробу
        shipped_quantity = box_size
        boxes_count = 1
        
        # Рассчитываем покрытие
        coverage = calculate_coverage(shipped_quantity, required_quantity)
        
        # Определяем статус
        if coverage >= min_coverage:
            status = ShipmentStatus.OK
            notes = f"Отправлен 1 короб ({box_size} шт.)"
        else:
            status = ShipmentStatus.PARAMETER
            notes = f"1 короб ({box_size} шт.), покрытие {coverage*100:.1f}%"
        
        return PlannedShipment(
            marketplace_type=MarketplaceType.WB,
            region=region,
            warehouse="Склад",
            article=article,
            product_name=recommendation.name,
            recommendation=required_quantity,
            warehouse_limit=None,
            planned_quantity=shipped_quantity,
            boxes=boxes_count,
            multiplicity=box_size,
            coverage=coverage,
            status=status,
            notes=notes
        )
    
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
    def _assign_warehouses_to_ozon_shipments(self, shipments: List[PlannedShipment]) -> List[PlannedShipment]:
        """Назначает склады для поставок OZON (аналогично методу из ProportionalByRegion)"""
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