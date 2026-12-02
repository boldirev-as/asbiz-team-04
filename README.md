# team_04 - компания под управлением агентов

репозиторий команды из трёх человек для л11
вариант 4 - budget_memory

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
| 3 - Александр Болдырев, @boldirev-as | прогоны, анализ трасс и отчёт | tools/analyze_traces.py, отчёт_практика_11.md |
