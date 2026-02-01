# supply_planner/reports/analysis_report.py
import pandas as pd
import os
from typing import Dict, List, Any, Optional
import logging
import openpyxl
from openpyxl.utils import get_column_letter

from ..utils.file_utils import save_excel_file
from ..data_models import MarketplaceType

class AnalysisReport:
    """Генератор аналитического отчета"""
    
    def __init__(self, config, logger: logging.Logger):
        self.config = config
        self.logger = logger
        self.results = []
    
    def add_results(
        self,
        test_name: str,
        algorithm_name: str,
        params: Dict[str, Any],
        results: Dict[str, Any]
    ):
        """Добавляет результаты теста"""
        self.results.append({
            'test_name': test_name,
            'algorithm_name': algorithm_name,
            'params': params,
            'results': results
        })
    
    def save(self) -> str:
        """Сохраняет отчет в Excel файл"""
        if not self.results:
            self.logger.warning("Нет данных для отчета")
            return ""
        
        # Создаем Excel writer
        output_file = os.path.join(self.config.base_path, "Анализ поставок.xlsx")
        
        # Удаляем старый файл если существует
        if os.path.exists(output_file):
            try:
                os.remove(output_file)
            except:
                pass
        
        try:
            with pd.ExcelWriter(output_file, engine='openpyxl') as writer:
                # 1. Создаем отдельные листы для каждого теста
                for i, test_result in enumerate(self.results):
                    sheet_name = self._create_sheet_name(test_result['test_name'], i)
                    df = self._create_analysis_dataframe(test_result)
                    df.to_excel(writer, sheet_name=sheet_name, index=False)
                
                # 2. Создаем сводный лист
                summary_df = self._create_summary_sheet()
                if not summary_df.empty:
                    summary_df.to_excel(writer, sheet_name='Сводная_таблица', index=False)
                    
                    # Настраиваем ширину столбцов для сводной таблицы
                    worksheet = writer.sheets['Сводная_таблица']
                    for idx, col in enumerate(summary_df.columns):
                        max_length = max(
                            summary_df[col].astype(str).apply(len).max(),
                            len(str(col))
                        ) + 2
                        worksheet.column_dimensions[chr(65 + idx)].width = min(max_length, 50)
                
            
            self.logger.info(f"Аналитический отчет сохранен: {output_file}")
            return output_file
            
        except Exception as e:
            self.logger.error(f"Ошибка при сохранении отчета: {str(e)}")
            return ""

    def _create_summary_sheet(self) -> pd.DataFrame:
        """Создает сводную таблицу со всеми алгоритмами"""
        if not self.results:
            return pd.DataFrame()
        
        # СОРТИРУЕМ тесты по имени (test_name)
        sorted_results = sorted(self.results, key=lambda x: x['test_name'])
        
        # 1. Собираем все уникальные регионы из всех тестов
        all_regions = set()
        
        for test_result in sorted_results:
            coverage_matrix = self._extract_coverage_matrix(test_result['results'])
            for (mp_type, region) in coverage_matrix.keys():
                all_regions.add((mp_type, region))
        
        # Сортируем регионы: сначала OZON, потом WB
        sorted_regions = sorted(all_regions, key=lambda x: (x[0], x[1]))
        
        # 2. Создаем ДЛИННЫЕ описательные заголовки для каждого теста
        test_headers = []
        
        for i, test_result in enumerate(sorted_results, 1):
            # Формируем длинный заголовок как в примере
            algorithm_name = test_result['algorithm_name']
            params = test_result['params']
            
            # Создаем многострочный заголовок
            header_lines = [
                f"АЛГОРИТМ: {algorithm_name}",
                "ПАРАМЕТРЫ АЛГОРИТМА:"
            ]
            
            for key, value in params.items():
                header_lines.append(f"{key}: {value}")
            
            # Объединяем в одну строку с переносами
            column_header = "\n".join(header_lines)
            test_headers.append(column_header)
        
        # 3. Создаем структуру данных
        summary_data = []
        
        for mp_type, region in sorted_regions:
            row = {
                'Маркетплейс': mp_type,
                'Регион': region
            }
            
            # Для каждого теста добавляем процент покрытия
            for i, test_result in enumerate(sorted_results):
                coverage_matrix = self._extract_coverage_matrix(test_result['results'])
                column_header = test_headers[i]
                
                # Получаем покрытие для этого региона
                if (mp_type, region) in coverage_matrix:
                    articles_data = coverage_matrix[(mp_type, region)]
                    if articles_data:
                        # Берем среднее по всем артикулам региона
                        coverages = [c for c in articles_data.values() if c > 0]
                        if coverages:
                            avg_coverage = sum(coverages) / len(coverages)
                            row[column_header] = f"{avg_coverage*100:.0f}%"
                        else:
                            row[column_header] = "-"
                    else:
                        row[column_header] = "-"
                else:
                    row[column_header] = "-"
            
            summary_data.append(row)
        
        # 4. Создаем DataFrame
        df = pd.DataFrame(summary_data)
        
        return df

    # def _create_test_column_header(self, test_result: Dict) -> str:
    #     """Создает заголовок столбца для теста"""
    #     algorithm_name = test_result['algorithm_name']
    #     params = test_result['params']
        
    #     header_lines = [
    #         f"АЛГОРИТМ: {algorithm_name}",
    #         "ПАРАМЕТРЫ АЛГОРИТМА:"
    #     ]
        
        for key, value in params.items():
            header_lines.append(f"{key}: {value}")
        
        return "\n".join(header_lines)
    
    def _save_simple(self, output_file: str) -> str:
        """Простой способ сохранения без настройки ширины столбцов"""
        try:
            with pd.ExcelWriter(output_file, engine='openpyxl') as writer:
                for i, test_result in enumerate(self.results):
                    sheet_name = f"Test_{i+1:02d}"  # Простое имя
                    df = self._create_analysis_dataframe(test_result)
                    
                    # Очищаем заголовки
                    df.columns = [str(col).replace('[', '_').replace(']', '_') 
                                 for col in df.columns]
                    
                    df.to_excel(writer, sheet_name=sheet_name[:31], index=False)
            
            self.logger.info(f"Аналитический отчет сохранен (простой режим): {output_file}")
            return output_file
            
        except Exception as e:
            self.logger.error(f"Ошибка при простом сохранении: {str(e)}")
            return ""
    
    def _create_sheet_name(self, test_name: str, index: int) -> str:
        """Создает имя листа для Excel"""
        # Очищаем имя от недопустимых символов
        invalid_chars = '[]:*?/\\'
        sheet_name = test_name
        for char in invalid_chars:
            sheet_name = sheet_name.replace(char, '_')
        
        # Заменяем проценты
        sheet_name = sheet_name.replace('%', 'perc')
        
        # Заменяем пробелы
        sheet_name = sheet_name.replace(' ', '_')
        
        # Ограничиваем длину
        max_length = 30
        if len(sheet_name) > max_length:
            # Оставляем префикс и суффикс
            prefix = sheet_name[:15]
            suffix = f"_{index+1:02d}"
            middle_length = max_length - len(prefix) - len(suffix)
            if middle_length > 0:
                sheet_name = prefix + "_" + sheet_name[-middle_length:] + suffix
            else:
                sheet_name = prefix + suffix
        
        # Если все еще слишком длинное, обрезаем
        if len(sheet_name) > max_length:
            sheet_name = sheet_name[:max_length]
        
        return sheet_name
    
    def _create_analysis_dataframe(self, test_result: Dict) -> pd.DataFrame:
        """Создает DataFrame для анализа"""
        test_name = test_result['test_name']
        params = test_result['params']
        results = test_result['results']
        algorithm_name = test_result.get('algorithm_name', 'Неизвестно')  # <-- Используй get
        
        # Собираем данные для матрицы покрытия
        coverage_matrix = self._extract_coverage_matrix(results)
        
        # Создаем DataFrame
        rows = []
        
        # Добавляем заголовок с параметрами
        rows.append({"Тип маркетплейса": "АЛГОРИТМ:"})
        rows.append({"Тип маркетплейса": algorithm_name})  # <-- Имя алгоритма
        rows.append({"Тип маркетплейса": ""})
        rows.append({"Тип маркетплейса": "ПАРАМЕТРЫ АЛГОРИТМА:"})
        for key, value in params.items():
            rows.append({"Тип маркетплейса": f"{key}: {value}"})
        rows.append({"Тип маркетплейса": ""})
        
        # Создаем матрицу покрытия
        if coverage_matrix:
            # Определяем все артикулы
            all_articles = set()
            for region_data in coverage_matrix.values():
                all_articles.update(region_data.keys())
            
            # Очищаем артикулы от недопустимых символов
            clean_articles = []
            for article in sorted(all_articles):
                # Заменяем недопустимые символы в артикулах
                clean_article = str(article).replace('[', '_').replace(']', '_').replace(':', '_')
                clean_articles.append(clean_article)
            
            # Заголовки столбцов
            columns = ["Тип маркетплейса", "Регион"] + clean_articles + ["Среднее"]
            
            # Добавляем данные
            for (mp_type, region), articles_data in coverage_matrix.items():
                row = {
                    "Тип маркетплейса": mp_type,
                    "Регион": region
                }
                
                # Данные по артикулам
                for orig_article, clean_article in zip(sorted(all_articles), clean_articles):
                    coverage = articles_data.get(orig_article, 0)
                    if coverage == 0:
                        row[clean_article] = "-"
                    else:
                        row[clean_article] = f"{coverage*100:.1f}%"
                
                # Среднее покрытие
                coverages = [c for c in articles_data.values() if c > 0]
                if coverages:
                    avg_coverage = sum(coverages) / len(coverages)
                    row["Среднее"] = f"{avg_coverage*100:.1f}%"
                else:
                    row["Среднее"] = "-"
                
                rows.append(row)
        
        # Создаем DataFrame
        df = pd.DataFrame(rows)
        
        # Добавляем сводную статистику
        summary_rows = self._create_summary_rows(results)
        if summary_rows:
            # Очищаем заголовки в summary
            clean_summary_rows = []
            for summary_row in summary_rows:
                clean_row = {}
                for key, value in summary_row.items():
                    clean_key = str(key).replace('[', '_').replace(']', '_').replace(':', '_')
                    clean_row[clean_key] = value
                clean_summary_rows.append(clean_row)
            
            summary_df = pd.DataFrame(clean_summary_rows)
            df = pd.concat([df, pd.DataFrame([{}]), summary_df], ignore_index=True)
        
        return df
    
    def _extract_coverage_matrix(self, results: Dict) -> Dict[tuple, Dict[str, float]]:
        """Извлекает матрицу покрытия из результатов"""
        matrix = {}
        shipments = results.get('planned_shipments', [])
        
        for shipment in shipments:
            key = (shipment.marketplace_type.value, shipment.region)
            if key not in matrix:
                matrix[key] = {}
            
            # Используем максимальное покрытие для товара в регионе
            current_coverage = matrix[key].get(shipment.article, 0)
            matrix[key][shipment.article] = max(current_coverage, shipment.coverage)
        
        return matrix
    
    def _create_summary_rows(self, results: Dict) -> List[Dict]:
        """Создает строки со сводной статистикой"""
        rows = []
        
        shipments = results.get('planned_shipments', [])
        remaining_stocks = results.get('remaining_stocks', {})
        
        if not shipments:
            return rows
        
        # Общая статистика
        total_shipped = sum(s.planned_quantity for s in shipments)
        total_boxes = sum(s.boxes for s in shipments)
        total_regions = len(set((s.marketplace_type.value, s.region) for s in shipments))
        
        rows.append({"Тип маркетплейса": "СВОДНАЯ СТАТИСТИКА:"})
        rows.append({"Тип маркетплейса": f"Всего отправлено: {total_shipped} шт."})
        rows.append({"Тип маркетплейса": f"Всего коробов: {total_boxes}"})
        rows.append({"Тип маркетплейса": f"Обработано регионов: {total_regions}"})
        
        # По маркетплейсам
        rows.append({"Тип маркетплейса": ""})
        rows.append({"Тип маркетплейса": "ПО МАРКЕТПЛЕЙСАМ:"})
        
        for mp_type in [MarketplaceType.OZON, MarketplaceType.WB]:
            mp_shipments = [s for s in shipments if s.marketplace_type == mp_type]
            if mp_shipments:
                mp_shipped = sum(s.planned_quantity for s in mp_shipments)
                mp_boxes = sum(s.boxes for s in mp_shipments)
                mp_regions = len(set(s.region for s in mp_shipments))
                
                rows.append({
                    "Тип маркетплейса": f"{mp_type.value}:",
                    "Регион": f"Отправлено: {mp_shipped} шт., Коробов: {mp_boxes}, Регионов: {mp_regions}"
                })
        
        # Остатки
        rows.append({"Тип маркетплейса": ""})
        rows.append({"Тип маркетплейса": "ОСТАТКИ ПОСЛЕ РАСПРЕДЕЛЕНИЯ:"})
        
        for article, quantity in remaining_stocks.items():
            if quantity > 0:
                rows.append({
                    "Тип маркетплейса": article,
                    "Регион": f"{quantity} шт."
                })
        
        return rows