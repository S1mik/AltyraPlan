# run.py
'''
1. Аргументы командной строки:
--mode: analyze (анализ) или plan (планирование)

--algorithm: Название алгоритма для планирования

--params: Параметры в JSON формате

--config: Путь к файлу конфигурации

====================


# Анализ алгоритмов
python -m supply_planner.main --mode analyze

# Планирование поставок
python -m supply_planner.main --mode plan --algorithm ProportionalByRegion --params '{"shipments_order": false, "min_region_coverage": 0.6}'
python -m supply_planner.main --mode plan --algorithm ProportionalByRegion --params '{"shipments_order": true, "min_region_coverage": 0.6}'

==================


Примеры использования:

# 1. Анализ алгоритмов
python main.py --mode analyze

# 2. Планирование поставок алгоритмом ProportionalByRegion
python main.py --mode plan --algorithm ProportionalByRegion --params '{"shipments_order": false, "min_region_coverage": 0.6}'

# 3. Планирование поставок алгоритмом ProportionalByProduct
python main.py --mode plan --algorithm ProportionalByProduct --params '{"shipments_order": true, "min_product_coverage": 0.4}'

# 4. С пользовательской конфигурацией
python main.py --mode analyze --config custom_config.json
'''



import subprocess
import sys
import json

def main():
    # Параметры по умолчанию
    params = {
        "shipments_order": True,
        "min_region_coverage": 0.6,
        "box_rounding_threshold": 0.1
    }
    
    # Можно менять параметры здесь
    # params["shipments_order"] = False
    # params["min_region_coverage"] = 0.8
    
    # Конвертируем в JSON строку
    params_json = json.dumps(params)
    
    # Формируем команду
    cmd = [
        sys.executable, "-m", "supply_planner.main",
        "--mode", "analyze",
        "--algorithm", "ProportionalByRegion",
        "--params", params_json
    ]
    
    print(f"Запуск команды:")
    print(" ".join(cmd[:6]) + f" --params '{params_json}'")
    
    # Запускаем
    result = subprocess.run(cmd, capture_output=False, text=True)
    
    if result.returncode != 0:
        print(f"Ошибка выполнения: {result.returncode}")
        sys.exit(1)

if __name__ == "__main__":
    main()