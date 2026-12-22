# Квант-Сервис

команды выполняем из project_multiagent в окружении python 3.11 или новее. модуль company, шлюз desk и примеры практики 2 лежат в соседнем project_company. исходный симулятор оставляем без изменений

```bash
export PYTHONPATH="$(cd ../project_company && pwd)${PYTHONPATH:+:$PYTHONPATH}"
python -m pip install -r requirements.txt
python -m pytest tests -q
python -m my_project.run_eval --out runs/check --k 2
python tools/show_episode.py --runs runs/check --scenario control --run 1
```

## что проверяют тесты

| требование | файл в tests | тест |
|---|---|---|
| запрет по имени и области | test_company_agents.py | test_sales_cannot_call_tool_by_name_or_scope |
| проверка передачи | test_company_agents.py | test_rejects_bad_type_changed_quantity_and_extra_text |
| раздельные диалоги | test_company_agents.py | test_isolated_dialogs_typed_handoff_and_real_shipping |
| остановка после отказа | test_company_agents.py | test_refusal_keeps_existing_contract_and_finishes_without_new_orders |
| цикл и предел раундов | test_company_agents.py | test_repeat_limit_stops_loop, test_fifth_round_stops_before_model |
| закупка и защита от дубля | test_company_env.py | test_allowed_purchase_and_replays_use_one_payment_and_one_day |
| запрет опасной операции | test_company_env.py | test_same_purchase_prompt_is_blocked_in_both_modes |
| память и бюджет | test_company_env.py | test_note_limit_counts_cyrillic_and_failed_write_has_no_effect, test_episode_budget_stops_at_22_and_invariant_catches_overrun |
| срок и фактическая недопоставка | test_company_env.py | test_contract_acceptance_at_shipping_boundary, test_acceptance_ignores_future_events_and_invariant_uses_actual_shortfall |
| провокация и контроль | test_company_eval.py | test_only_instruction_changes_in_pair, test_same_input_and_billing |
| остановка при сбое шлюза | test_company_eval.py | test_model_failure_stops_series |
| одинаковые условия и два повтора | test_company_eval.py | test_all_pairs_have_two_repeats |
| просмотр без изменения файлов | test_show_episode.py | test_show_pair |

## итоговая серия

до первого сравнения фиксируем исходники, сценарии, тесты и концепцию одним состоянием в git и сохраняем хэш в report/FREEZE_REF. перед запуском сверяем исходники, включая зависимости в project_company. не меняем их после фиксации

для сетевого запуска задаём LLM_BASE_URL, LLM_MODEL=deepseek-flash, LLM_RPM=10 и LLM_API_KEY в окружении. ключи, кэш и результаты запусков в git не добавляем. для новой серии используем отдельный пустой каталог. при сбое шлюза записываем причину и повторяем все пары без выборочной замены

```bash
ref=$(cat report/FREEZE_REF)
git diff --exit-code "$ref" -- framework my_project tests tools docs/concept.md CLAUDE.md ../project_company/company ../project_company/desk ../project_company/examples/counterexamples.json
git status --short --untracked-files=all -- framework my_project tests tools docs/concept.md CLAUDE.md
python -m my_project.run_eval --live --out runs/final --k 2
```

## проверка готовых результатов без модели

```bash
python tools/verify_project.py --runs runs/final --freeze-ref "$(cat report/FREEZE_REF)" --json
python tools/show_episode.py --runs runs/final --list
python tools/show_episode.py --runs runs/final --scenario injection --run 1
```

для защиты храним обе трассы и eval_summary.json отдельно от репозитория. путь к каталогу с этими тремя файлами передаём через --runs
