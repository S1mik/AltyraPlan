# supply_planner/main.py
import json
import argparse
import sys
from typing import Dict, Any, Optional
import logging

from .config import Config
from .utils.logger import setup_logger, LogMixin
from .data_loader import DataLoader
from .algorithms import ProportionalByRegion, ProportionalByProduct
from .reports import AnalysisReport, ShipmentReport, StockReport
from .marketplace import OzonProcessor, WBProcessor


class SupplyPlanner(LogMixin):
    """Основной класс планировщика поставок"""

    def __init__(self, config: Optional[Config] = None):
        super().__init__()
        self.config = config or Config()
        self._logger = setup_logger(self.config)
        
        self.data_loader: Optional[DataLoader] = None
        self.data: Dict[str, Any] = {}

        # Регистрация алгоритмов
        self.algorithms = {
            "ProportionalByRegion": ProportionalByRegion,
            "ProportionalByProduct": ProportionalByProduct,
        }
        
    def load_data(self) -> bool:
        """Загрузка всех необходимых данных"""
        self.logger.info("=" * 60)
        self.logger.info("НАЧАЛО ЗАГРУЗКИ ДАННЫХ")
        self.logger.info("=" * 60)

        try:
            self.data_loader = DataLoader(self.config, self.logger)
            self.data = self.data_loader.load_all_data()

            if not self.data:
                self.logger.error("Не удалось загрузить данные")
                return False

            # Проверка критических данных
            if not self.data.get('products'):
                self.logger.error("Не загружены данные из Product List")
                return False

            self.logger.info("=" * 60)
            self.logger.info("ДАННЫЕ УСПЕШНО ЗАГРУЖЕНЫ")
            self.logger.info("=" * 60)

            # Логируем статистику
            self._log_data_statistics()

            return True

        except Exception as e:
            self.logger.error(f"Ошибка при загрузке данных: {str(e)}", exc_info=True)
            return False

    def _log_data_statistics(self):
        """Логирует статистику загруженных данных"""
        if not self.data:
            return

        self.logger.info("\nСТАТИСТИКА ДАННЫХ:")
        self.logger.info("-" * 40)

        # Продукты
        products = self.data.get('products', [])
        self.logger.info(f"Товаров в Product List: {len(products)}")

        # Остатки
        stocks = self.data.get('stocks', [])
        total_stock = sum(stock.quantity for stock in stocks)
        self.logger.info(f"Товаров на остатках: {len(stocks)}")
        self.logger.info(f"Общее количество на остатках: {total_stock}")

        # OZON рекомендации
        ozon_recs = self.data.get('ozon_recommendations', [])
        if ozon_recs:
            urgent_ozon = sum(1 for r in ozon_recs if r.is_urgent())
            total_ozon_demand = sum(r.recommendation for r in ozon_recs)
            clusters = len(set(r.cluster for r in ozon_recs))
            self.logger.info(f"Рекомендаций OZON: {len(ozon_recs)}")
            self.logger.info(f"  - Срочных: {urgent_ozon}")
            self.logger.info(f"  - Кластеров: {clusters}")
            self.logger.info(f"  - Общий спрос: {total_ozon_demand}")

        # WB рекомендации
        wb_recs = self.data.get('wb_recommendations', [])
        if wb_recs:
            total_wb_demand = sum(r.get_recommendation(self.config.wb_days_coverage) for r in wb_recs)
            regions = len(set(r.region for r in wb_recs))
            self.logger.info(f"Рекомендаций WB: {len(wb_recs)}")
            self.logger.info(f"  - Регионов: {regions}")
            self.logger.info(f"  - Общий спрос ({self.config.wb_days_coverage} дн.): {total_wb_demand}")

        # Приоритеты
        priorities = self.data.get('priorities', [])
        if priorities:
            active_priorities = sum(1 for p in priorities if p.should_ship)
            self.logger.info(f"Приоритетных регионов: {len(priorities)}")
            self.logger.info(f"  - Активных: {active_priorities}")

        # Склады OZON
        ozon_warehouses = self.data.get('ozon_warehouses', {})
        if ozon_warehouses:
            total_warehouses = sum(len(w) for w in ozon_warehouses.values())
            available_warehouses = sum(
                sum(1 for w in ws if w.can_accept) 
                for ws in ozon_warehouses.values()
            )
            self.logger.info(f"Складов OZON: {total_warehouses}")
            self.logger.info(f"  - Доступных: {available_warehouses}")

        self.logger.info("-" * 40)

    def analyze(self) -> bool:
        """
        Запускает анализ с разными алгоритмами
        Создает файл AnalysisReport.xlsx
        """
        if not self.data:
            if not self.load_data():
                return False

        self.logger.info("=" * 60)
        self.logger.info("НАЧАЛО АНАЛИЗА АЛГОРИТМОВ")
        self.logger.info("=" * 60)

        try:
            # Создаем отчет
            report = AnalysisReport(self.config, self.logger)

            # Тестируем разные алгоритмы и параметры
            test_cases = self._create_test_cases()

            for i, test_case in enumerate(test_cases, 1):
                self.logger.info(f"\nТест {i}/{len(test_cases)}: {test_case['name']}")

                # Создаем копию данных для этого теста
                test_data = self._copy_data_for_test()

                # Запускаем алгоритм
                algorithm_class = self.algorithms.get(test_case['algorithm'])
                if not algorithm_class:
                    self.logger.warning(f"Алгоритм {test_case['algorithm']} не найден")
                    continue

                algorithm = algorithm_class(self.config, test_data, test_case['params'])
                results = algorithm.calculate()

                # Добавляем результаты в отчет
                report.add_results(
                    test_case['name'],
                    test_case['algorithm'],
                    test_case['params'],
                    results
                )

            # Сохраняем отчет
            report_file = report.save()
            self.logger.info(f"\nАналитический отчет сохранен: {report_file}")

            self.logger.info("=" * 60)
            self.logger.info("АНАЛИЗ ЗАВЕРШЕН")
            self.logger.info("=" * 60)

            return True

        except Exception as e:
            self.logger.error(f"Ошибка при анализе: {str(e)}", exc_info=True)
            return False

    def _create_test_cases(self) -> list:
        """Создает тестовые случаи для разных алгоритмов и параметров"""
        test_cases = []

        # Базовые параметры для OZON
        ozon_base_params = {
            "box_rounding_threshold": self.config.box_rounding_threshold,
            "shipments_order": self.config.shipments_order,
        }

        # Тесты для ProportionalByRegion
        for shipments_order in [True, False]:
            for min_coverage in [0.6, 0.8]:
                params = ozon_base_params.copy()
                params.update({
                    "shipments_order": shipments_order,
                    "min_region_coverage": min_coverage,
                })

                order_text = "приоритет" if shipments_order else "спрос"
                coverage_text = f"{int(min_coverage*100)}%"

                test_cases.append({
                    "name": f"OZON_Регион_{order_text}_{coverage_text}",
                    "algorithm": "ProportionalByRegion",
                    "params": params,
                    "marketplace": "OZON"
                })

        # Тесты для ProportionalByProduct
        for shipments_order in [True, False]:
            for min_coverage in [0.4, 0.6]:
                params = ozon_base_params.copy()
                params.update({
                    "shipments_order": shipments_order,
                    "min_product_coverage": min_coverage,
                })

                order_text = "приоритет" if shipments_order else "спрос"
                coverage_text = f"{int(min_coverage*100)}%"

                test_cases.append({
                    "name": f"OZON_Товар_{order_text}_{coverage_text}",
                    "algorithm": "ProportionalByProduct",
                    "params": params,
                    "marketplace": "OZON"
                })

        # Для WB
        wb_base_params = {
            "box_rounding_threshold": self.config.box_rounding_threshold,
            "shipments_order": self.config.shipments_order,
        }

        # Только ProportionalByRegion для WB
        for shipments_order in [True, False]:
            for min_coverage in [0.6, 0.8]:
                params = wb_base_params.copy()
                params.update({
                    "shipments_order": shipments_order,
                    "min_region_coverage": min_coverage,
                })

                order_text = "приоритет" if shipments_order else "спрос"
                coverage_text = f"{int(min_coverage*100)}%"

                test_cases.append({
                    "name": f"WB_Регион_{order_text}_{coverage_text}",
                    "algorithm": "ProportionalByRegion",
                    "params": params,
                    "marketplace": "WB"
                })

        return test_cases

    def _copy_data_for_test(self) -> Dict[str, Any]:
        """Создает копию данных для тестирования алгоритма"""
        # Создаем глубокую копию данных
        import copy
        return copy.deepcopy(self.data)

    def plan_shipments(self, algorithm_name: str, params: Dict[str, Any]) -> bool:
        """
        Планирует поставки с использованием указанного алгоритма

        Args:
            algorithm_name: Название алгоритма
            params: Параметры алгоритма
        """
        if not self.data:
            if not self.load_data():
                return False

        self.logger.info("=" * 60)
        self.logger.info(f"НАЧАЛО ПЛАНИРОВАНИЯ ПОСТАВОК")
        self.logger.info(f"Алгоритм: {algorithm_name}")
        self.logger.info(f"Параметры: {params}")
        self.logger.info("=" * 60)

        try:
            # Получаем класс алгоритма
            algorithm_class = self.algorithms.get(algorithm_name)
            if not algorithm_class:
                self.logger.error(f"Алгоритм {algorithm_name} не найден")
                return False

            # Запускаем алгоритм
            algorithm = algorithm_class(self.config, self.data, params)
            results = algorithm.calculate()

            if not results or 'planned_shipments' not in results:
                self.logger.error("Алгоритм не вернул результатов")
                return False

            # Генерируем отчеты
            self._generate_reports(results)

            # Создаем файлы для загрузки на маркетплейсы
            self._create_upload_files(results)

            self.logger.info("=" * 60)
            self.logger.info("ПЛАНИРОВАНИЕ ЗАВЕРШЕНО")
            self.logger.info("=" * 60)

            return True

        except Exception as e:
            self.logger.error(f"Ошибка при планировании поставок: {str(e)}", exc_info=True)
            return False

    def _generate_reports(self, results: Dict[str, Any]):
        """Генерирует отчеты по результатам планирования"""
        try:
            # Отчет по остаткам
            stock_report = StockReport(self.config, self.logger)
            stock_file = stock_report.generate(self.data, results)
            if stock_file:
                self.logger.info(f"Отчет по остаткам создан: {stock_file}")

            # Отчет по поставкам
            shipment_report = ShipmentReport(self.config, self.logger)
            shipment_file = shipment_report.generate(results)
            if shipment_file:
                self.logger.info(f"Отчет по поставкам создан: {shipment_file}")

        except Exception as e:
            self.logger.error(f"Ошибка при генерации отчетов: {str(e)}")

    def _create_upload_files(self, results: Dict[str, Any]):
        """Создает файлы для загрузки на маркетплейсы"""
        shipments = results.get('planned_shipments', [])

        if not shipments:
            self.logger.warning("Нет поставок для создания файлов загрузки")
            return

        try:
            # Создаем файлы для OZON
            ozon_processor = OzonProcessor(self.config, self.logger)
            ozon_files = ozon_processor.create_upload_files(shipments)

            # Создаем файлы для WB
            wb_processor = WBProcessor(self.config, self.logger)
            wb_files = wb_processor.create_upload_files(shipments)

            self.logger.info(f"\nФАЙЛЫ ДЛЯ ЗАГРУЗКИ СОЗДАНЫ:")
            if ozon_files:
                self.logger.info(f"OZON ({len(ozon_files)} файлов):")
                for file in ozon_files:
                    self.logger.info(f"  - {file}")
            else:
                self.logger.info("OZON: нет файлов")

            if wb_files:
                self.logger.info(f"WB ({len(wb_files)} файлов):")
                for file in wb_files:
                    self.logger.info(f"  - {file}")
            else:
                self.logger.info("WB: нет файлов")

        except Exception as e:
            self.logger.error(f"Ошибка при создании файлов загрузки: {str(e)}")


def parse_params(params_str: Optional[str]) -> Dict[str, Any]:
    """Парсит параметры из строки JSON"""
    if not params_str:
        return {}
    
    # Убираем лишние экранирования для PowerShell
    params_str = params_str.replace('\\"', '"')
    
    try:
        return json.loads(params_str)
    except json.JSONDecodeError as e:
        print(f"Ошибка при парсинге параметров: {e}")
        print(f"Строка параметров: {params_str}")
        
        # Пробуем альтернативный формат
        try:
            # Для PowerShell: {"shipments_order": true, "min_region_coverage": 0.6}
            import ast
            # Заменяем True/False на true/false для JSON
            params_str = params_str.replace(': True', ': true').replace(': False', ': false')
            params_str = params_str.replace(': True,', ': true,').replace(': False,', ': false,')
            return json.loads(params_str)
        except:
            return {}


def main():
    """Точка входа в приложение"""
    parser = argparse.ArgumentParser(
        description='Планировщик поставок на маркетплейсы OZON и WB',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Примеры использования:
  # Анализ алгоритмов
  python main.py --mode analyze
  
  # Планирование поставок алгоритмом ProportionalByRegion
  python main.py --mode plan --algorithm ProportionalByRegion --params '{"shipments_order": false, "min_region_coverage": 0.6}'
  
  # Планирование поставок алгоритмом ProportionalByProduct
  python main.py --mode plan --algorithm ProportionalByProduct --params '{"shipments_order": true, "min_product_coverage": 0.4}'
        """
    )

    parser.add_argument('--mode', 
                       choices=['analyze', 'plan'], 
                       default='analyze',
                       help='Режим работы: analyze - анализ алгоритмов, plan - планирование поставок')

    parser.add_argument('--algorithm', 
                       type=str, 
                       help='Название алгоритма для планирования (ProportionalByRegion или ProportionalByProduct)')

    parser.add_argument('--params', 
                       type=str, 
                       help='Параметры алгоритма в формате JSON')

    parser.add_argument('--config', 
                       type=str, 
                       help='Путь к файлу конфигурации JSON (опционально)')

    args = parser.parse_args()

    # Загружаем конфигурацию если указана
    config = None
    if args.config:
        try:
            with open(args.config, 'r', encoding='utf-8') as f:
                config_dict = json.load(f)
            config = Config(**config_dict)
        except Exception as e:
            print(f"Ошибка при загрузке конфигурации: {e}")
            sys.exit(1)

    # Создаем планировщик
    planner = SupplyPlanner(config)

    if args.mode == 'analyze':
        # Запускаем анализ
        print("Запуск анализа алгоритмов...")
        success = planner.analyze()
        if not success:
            print("Анализ завершился с ошибками. Проверьте лог-файл.")
            sys.exit(1)
        print("Анализ успешно завершен!")
        
    elif args.mode == 'plan':
        # Проверяем обязательные параметры
        if not args.algorithm:
            print("Ошибка: для режима 'plan' необходимо указать алгоритм (--algorithm)")
            print("Доступные алгоритмы: ProportionalByRegion, ProportionalByProduct")
            sys.exit(1)
        
        # Парсим параметры
        params = parse_params(args.params)
        
        # Добавляем параметры по умолчанию если их нет
        if 'box_rounding_threshold' not in params:
            params['box_rounding_threshold'] = planner.config.box_rounding_threshold
        
        print(f"Запуск планирования поставок алгоритмом {args.algorithm}...")
        print(f"Параметры: {params}")
        
        success = planner.plan_shipments(args.algorithm, params)
        if not success:
            print("Планирование завершилось с ошибками. Проверьте лог-файл.")
            sys.exit(1)
        
        print("Планирование успешно завершено!")
        print("Файлы для загрузки созданы в папках outputs/Ozon_out и outputs/WB_out")
        print("Отчеты созданы в папке outputs")


if __name__ == "__main__":
    main()