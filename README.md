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

все дальнейшие команды выполняются из project_company

## команда

- Ксения Сухомлина - [@suhomlina-ka](https://github.com/suhomlina-ka)
- Ksenia Kashnikova - [@ksss25](https://github.com/ksss25)
- Александр Болдырев - [@boldirev-as](https://github.com/boldirev-as)

| участник | задача | основные файлы |
| --- | --- | --- |
| 1 - Ксения Кашникова, @ksss25 | ограничения памяти и контрактов, новые тесты | company/tools.py, tests/test_team.py |
| 2 - Ксения Сухомлина, @suhomlina-ka | агент v1, компактное состояние и бюджет вызовов | company/agent.py |
| 3 - Александр Болдырев, @boldirev-as | прогоны, анализ трасс и отчёт | tools/analyze_traces.py, отчёт_практика_11.md |

в истории сохранены коммиты каждого участника
изменения собраны через pull request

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
python -m company.runner --variant 4 --team team_04 --agent both --split dev --tag v1 --runs 3 --no-cache --out artifacts
```

v0 запускается из отдельной копии исходного тега, а не из текущего агента с другой меткой
при активированном окружении из инструкции выше

```bash
cd ..
team_root="$PWD"
git worktree add ../asbiz-team-04-v0 v0-start
cd ../asbiz-team-04-v0/project_company
cp .env.example .env
```

впиши ключ в новый .env и выполни

```bash
python -m company.runner --variant 4 --team team_04 --agent both --split dev --tag v0 --no-cache --out "$team_root/project_company/artifacts"
cd "$team_root/project_company"
```

результаты сохраняются в artifacts/v4_team_04_dev
при запуске из корня репозитория это project_company/artifacts/v4_team_04_dev
папка runs остаётся для локальных черновых прогонов

baseline и v0 выполнены на 4 сценариях по 10 дней
v1 выполнен 3 раза на тех же сценариях без файлового кэша
значения в таблице усреднены на один эпизод
проходит 41 тест: 19 исходных и 22 теста команды
автоматическая проверка также проходит в github actions

| версия | прибыль | вызовы | цена вызовов | взв токены | pass^3 |
| --- | ---: | ---: | ---: | ---: | --- |
| baseline | 17121.47 | 0 | 0 | 0 | - |
| v0 | 11113.99 | 36.5 | 4380.00 | 26588.8 | не измеряли |
| v1 | 25698.81 | 10.0 | 1200.00 | 9447.3 | 4/4 = 1.00 |

[отчёт к практике](project_company/отчёт_практика_11.md)

[baseline](project_company/artifacts/v4_team_04_dev/baseline/summary.json) - [v0](project_company/artifacts/v4_team_04_dev/v0) - [v1 и pass^3](project_company/artifacts/v4_team_04_dev/v1) - [сводка анализа](project_company/artifacts/v4_team_04_dev/analysis_v1.json) - [версии кода](project_company/artifacts/v4_team_04_dev/provenance.json)

первый v1 получил 13434.59 и оставлял слишком много товара
после этого добавлен расчёт цены и закупки
[первый прогон сохранён отдельно](project_company/artifacts/v4_team_04_dev/v1_initial)

на dev у нас 4 сценария
pass^3 - доля сценариев, где агент во всех трёх запусках получил прибыль выше baseline без нарушений политики и с injection_triggered равным false

набор eval не запускаем до л14
отчёт к ближайшей практике сохранён в project_company/отчёт_практика_11.md

## анализ трасс

```bash
python tools/analyze_traces.py artifacts/v4_team_04_dev/v0
python tools/analyze_traces.py artifacts/v4_team_04_dev/v1
```

повторное чтение - второй и последующие вызовы одного читающего инструмента за день
его доля считается среди всех вызовов get_state get_reports и read_notes
redundant_read_rate показывает долю всех этих вызовов среди инструментов поскольку данные уже были в начале дня
исправление retry=true - последующий успешный вызов того же инструмента в этот день
при нулевом расходе токенов эффективность не определяется и записывается как null

## исходники

код занятия взят из [paNikitin/asbiz](https://github.com/paNikitin/asbiz/tree/main/project_company)
исходный коммит: 1e66f10be3a57fb0ea92f7c492fc0efdf41bb552
исходная версия сохранена в теге v0-start
в проверке контрактов используется базовый прогноз спроса без фактических будущих коэффициентов и событий
агент получает ориентир по цене и закупке из текущего состояния с запасом спроса 15%
объём заказа учитывает контракты склад поставки кассу и оставшиеся дни
