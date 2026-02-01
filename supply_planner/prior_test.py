import pandas as pd

data = {
    'Тип маркетплейса': ['OZON', 'OZON', 'WB'],
    'Кластер/Регион': ['Москва, МО и Дальние регионы', 'Ростов', 'Центральный'],
    'Надо отгружать?': [1, 1, 1]
}

df = pd.DataFrame(data)
df.to_excel('priority_shipmemts_new.xlsx', index=False)
print("Создан файл priority_shipmemts_new.xlsx")