# supply_planner/utils/logger.py
import logging
import sys
from typing import Dict, Optional  # <-- ДОБАВИТЬ ЭТОТ ИМПОРТ
from ..config import Config

def setup_logger(config: Config) -> logging.Logger:
    """Настройка логгера"""
    logger = logging.getLogger("SupplyPlanner")
    logger.setLevel(getattr(logging, config.log_level.upper()))
    
    # Форматтер
    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    
    # Консольный хендлер
    if config.log_to_console:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)
    
    # Файловый хендлер
    if config.log_to_file:
        file_handler = logging.FileHandler(config.log_file_path, encoding='utf-8')
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
    
    return logger

class LogMixin:
    """Миксин для добавления логгирования в классы"""
    
    def __init__(self):
        self._logger: Optional[logging.Logger] = None
    
    @property
    def logger(self) -> logging.Logger:
        if self._logger is None:
            self._logger = logging.getLogger(f"{self.__class__.__module__}.{self.__class__.__name__}")
        return self._logger
    
    def log_distribution_matrix(self, matrix_data: Dict[str, Dict[str, float]], title: str = "Матрица распределения"):
        """Логирует матрицу распределения в удобном формате"""
        self.logger.info(f"\n{'='*60}")
        self.logger.info(f"{title}")
        self.logger.info(f"{'='*60}")
        
        # Заголовки
        regions = list(matrix_data.keys())
        articles = set()
        for region_data in matrix_data.values():
            articles.update(region_data.keys())
        articles = sorted(articles)
        
        # Заголовок таблицы
        header = f"{'Регион':<30} " + " ".join([f"{art:>10}" for art in articles])
        self.logger.info(header)
        self.logger.info("-" * len(header))
        
        # Данные
        for region in regions:
            row = f"{region:<30}"
            for article in articles:
                coverage = matrix_data[region].get(article, 0)
                if coverage == 0:
                    row += f"{' -':>10}"
                else:
                    row += f"{coverage*100:>9.1f}%"
            self.logger.info(row)
        
        self.logger.info(f"{'='*60}")