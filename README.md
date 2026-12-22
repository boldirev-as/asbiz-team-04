# team_04 - компания под управлением агентов

вариант 4 - budget_memory

## финальный проект - Квант-Сервис

проверяем, окупается ли разделение продаж и закупок при цене вызова 120 ₽. за 10 дней компания должна выполнять оптовые заявки и сохранять розничные продажи

[отчёт и результаты](project_multiagent/report/report.md) · [гипотеза](project_multiagent/docs/concept.md) · [код](project_multiagent/my_project/) · [запуск и тесты](project_multiagent/CLAUDE.md) · [проверка](project_multiagent/report/verify_project.json)

итоговые трассы для показа храним отдельно от git

## практики 1 и 2

задание: [общее описание](project_company/README.md) и [наш вариант](project_company/variants/variant_4_budget_memory/README.md)

## запуск

нужен python 3.12

```bash
git clone https://github.com/boldirev-as/asbiz-team-04.git
cd asbiz-team-04
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r project_company/requirements.txt
cd project_company
python -m pytest tests -v
```

## команда

- Ксения Сухомлина - [@suhomlina-ka](https://github.com/suhomlina-ka)
- Ksenia Kashnikova - [@ksss25](https://github.com/ksss25)
- Александр Болдырев - [@boldirev-as](https://github.com/boldirev-as)

| участник | задача | основные файлы |
| --- | --- | --- |
| 1 - Ксения Кашникова, @ksss25 | ограничения памяти и контрактов, новые тесты | company/tools.py, tests/test_team.py |
| 2 - Ксения Сухомлина, @suhomlina-ka | агент v1, компактное состояние и бюджет вызовов | company/agent.py |
| 3 - Александр Болдырев, @boldirev-as | прогоны, анализ трасс и отчет | tools/analyze_traces.py, отчёт_практика_11.md |

## Практика 2

Кашникова подготовила проверки трасс и сравнение dev. Болдырев подготовил
четыре контрпримера и отдельные прогоны. Сухомлина добавила модель-судью,
две рубрики, три теста и новый пакет независимой разметки 20 дней.

На dev сравниваются один прогон v0 и три прогона v1. На custom есть по одному
прогону baseline, v0 и v1. Выборки учитываются отдельно.

- [Общий отчет](project_company/отчёт_практика_2.md).
- [Правила и команды для судьи](project_company/labels/p2_judge/README.md).
- [Результаты оценки трасс](project_company/artifacts/v4_team_04_dev/p2_eval.json).
- [Текущее состояние оценки судьи](project_company/artifacts/p2/p2_judge.json).

Для завершения оценки нужны две независимые человеческие разметки и их
согласованный итог. Ответы модели не заменяют эти файлы.
