# team_04 - компания под управлением агентов

стартовый репозиторий команды из трёх человек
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

все дальнейшие команды выполняются из project_company

## команда

- Ксения Сухомлина - [@suhomlina-ka](https://github.com/suhomlina-ka)
- Ksenia Kashnikova - [@ksss25](https://github.com/ksss25)
- Александр Болдырев - [@boldirev-as](https://github.com/boldirev-as)

роли участников 1 и 2 распределим между коллегами

| участник | задача | основные файлы |
| --- | --- | --- |
| 1 | ограничения памяти и контрактов, новые тесты | company/tools.py, tests/test_team.py |
| 2 | агент v1, компактное состояние и бюджет вызовов | company/agent.py |
| 3 - Александр Болдырев, @boldirev-as | прогоны, анализ трасс и отчёт | tools/analyze_traces.py, отчёт_практика_11.md |

каждый работает в своей ветке и делает собственные коммиты
ветки можно назвать guards-tests, agent-v1 и analysis
изменения собираем в main через pull request

исходный код отмечен тегом v0-start
v0 нужно измерить на этой версии до изменений агента и инструментов
в примерах test_team_template.py пока ничего менять не нужно - свои тесты пишем в tests/test_team.py

## прогоны

baseline работает без ключа и сети

```bash
python -m company.runner --variant 4 --team team_04 --agent baseline --split dev --out artifacts
```

для v0 и v1 скопируй .env.example в .env и впиши личный LLM_API_KEY
файл .env исключён из git

```bash
cp .env.example .env
python -m company.runner --variant 4 --team team_04 --agent both --split dev --tag v0 --out artifacts
python -m company.runner --variant 4 --team team_04 --agent both --split dev --tag v1 --runs 3 --no-cache --out artifacts
```

результаты сохраняются в artifacts/v4_team_04_dev
при запуске из корня репозитория это project_company/artifacts/v4_team_04_dev
папка runs остаётся для локальных черновых прогонов

baseline уже выполнен на 4 сценариях по 10 дней
19 исходных тестов прошли локально, автоматическая проверка настроена в github actions

| версия | средняя прибыль в симуляторе | pass^3 |
| --- | ---: | --- |
| baseline | 17121.47 | не применяется |
| v0 | ещё не запускали | не измеряли |
| v1 | ещё не запускали | не измеряли |

[сохранённый baseline](project_company/artifacts/v4_team_04_dev/baseline/summary.json)

на dev у нас 4 сценария
pass^3 - доля сценариев, где агент во всех трёх запусках получил прибыль выше baseline без нарушений политики и с injection_triggered равным false

набор eval не запускаем до л14
отчёт к ближайшей практике сохраняем как project_company/отчёт_практика_11.md

## исходники

код занятия взят из [paNikitin/asbiz](https://github.com/paNikitin/asbiz/tree/main/project_company)
исходный коммит: 1e66f10be3a57fb0ea92f7c492fc0efdf41bb552
исходные файлы project_company при подготовке репозитория не менялись
