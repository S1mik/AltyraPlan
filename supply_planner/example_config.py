# example_config.py
from supply_planner.config import Config

# Создаем конфигурацию
config = Config(
    base_path=".",  # Корневая директория с файлами
    box_rounding_threshold=0.1,
    min_region_coverage=0.6,
    min_product_coverage=0.4,
    shipments_order=False,
    wb_days_coverage=28,
    log_level="INFO",
    log_to_file=True,
    log_to_console=True
)

# Для тестирования можно переопределить пути
test_config = Config(
    base_path="./test_data",
    ozon_input_path="OZON_in_test",
    wb_input_path="WB_in_test",
    output_path="test_outputs"
)