# example_usage.py
import json
from supply_planner.main import SupplyPlanner

def example_analysis():
    """Пример использования анализа"""
    planner = SupplyPlanner()
    
    # Запускаем анализ разных алгоритмов
    print("Запуск анализа алгоритмов...")
    success = planner.analyze()
    
    if success:
        print("Анализ завершен успешно!")
        print("Смотрите файл 'Анализ поставок.xlsx' для сравнения алгоритмов")
    else:
        print("Ошибка при анализе")

def example_planning():
    """Пример планирования поставок"""
    planner = SupplyPlanner()
    
    # Параметры алгоритма
    params = {
        "shipments_order": False,
        "min_region_coverage": 0.6,
        "box_rounding_threshold": 0.1
    }
    
    # Запускаем планирование
    print("Запуск планирования поставок...")
    success = planner.plan_shipments(
        algorithm_name="ProportionalByRegion",
        params=params
    )
    
    if success:
        print("Планирование завершено успешно!")
        print("Файлы для загрузки созданы в папках Ozon_out и WB_out")
        print("Отчеты созданы в папке outputs")
    else:
        print("Ошибка при планировании")

def main():
    """Основная функция"""
    print("=" * 60)
    print("ПЛАНИРОВЩИК ПОСТАВОК ДЛЯ МАРКЕТПЛЕЙСОВ")
    print("=" * 60)
    
    while True:
        print("\nВыберите действие:")
        print("1. Анализ алгоритмов (создание отчета сравнения)")
        print("2. Планирование поставок (ProportionalByRegion)")
        print("3. Планирование поставок (ProportionalByProduct)")
        print("4. Выход")
        
        choice = input("Введите номер: ").strip()
        
        if choice == "1":
            example_analysis()
        elif choice == "2":
            example_planning()
        elif choice == "3":
            planner = SupplyPlanner()
            params = {
                "shipments_order": False,
                "min_product_coverage": 0.4,
                "box_rounding_threshold": 0.1
            }
            planner.plan_shipments("ProportionalByProduct", params)
        elif choice == "4":
            print("Выход...")
            break
        else:
            print("Неверный выбор. Попробуйте еще раз.")

if __name__ == "__main__":
    main()