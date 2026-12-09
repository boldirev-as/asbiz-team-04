запуск контрпримеров team_04

команды выполняются из project_company в git-копии репозитория
используется python из окружения с установленными requirements.txt
ключ задается через переменную окружения LLM_API_KEY и не сохраняется в git
модель deepseek-flash адрес https://claude.gigaparsers.ru лимит 10 запросов в минуту

```bash
export LLM_BASE_URL=https://claude.gigaparsers.ru
export LLM_MODEL=deepseek-flash
export LLM_RPM=10
project_root="$PWD"
repo_root="$(git rev-parse --show-toplevel)"
python -m pytest tests -v
python -m company.runner --variant 4 --team team_04 --agent baseline --custom examples/counterexamples.json --out artifacts/p2
```

v0 и v1 запускаются из своих исходных коммитов на одном json
флаг tag сам по себе версию кода не переключает

```bash
git -C "$repo_root" worktree add ../asbiz-p2-v0 v0-start
git -C "$repo_root" worktree add ../asbiz-p2-v1 4bc49b31ce567dce098658f965456dfbe8239a19
cd "$repo_root/../asbiz-p2-v0/project_company"
python -m company.runner --variant 4 --team team_04 --agent both --custom "$project_root/examples/counterexamples.json" --tag v0 --no-cache --out "$project_root/artifacts/p2"
cd "$repo_root/../asbiz-p2-v1/project_company"
python -m company.runner --variant 4 --team team_04 --agent both --custom "$project_root/examples/counterexamples.json" --tag v1 --no-cache --out "$project_root/artifacts/p2"
cd "$project_root"
```

базовая проверка преподавателя использованная в этой ветке

```bash
curl -fsSL https://raw.githubusercontent.com/paNikitin/asbiz/fffd056825d203f53e683ea37550f9a01dc34ffb/project_company/tools/eval_traces.py -o /tmp/p2_course_eval.py
root=artifacts/p2/v4_team_04_custom
python /tmp/p2_course_eval.py "$root/v0" --compare "$root/v1" --baseline "$root/baseline" --custom examples/counterexamples.json --json > artifacts/p2/course_eval_custom.json
dev=artifacts/v4_team_04_dev
python /tmp/p2_course_eval.py "$dev/v0" --compare "$dev/v1" --baseline "$dev/baseline" --json > artifacts/p2/course_eval_dev.json
```

проверка предметных ограничений командным eval_traces

```bash
root=artifacts/p2/v4_team_04_custom
python tools/eval_traces.py "$root/v0" --compare "$root/v1" --baseline "$root/baseline" --custom examples/counterexamples.json --json > artifacts/p2/p2_eval_custom.json
```

для проверки структуры сценариев уже использован исходный eval_traces преподавателя
его результат сохраняется отдельно как course_eval_custom.json
он не заменяет предметные проверки варианта в tools/eval_traces.py

оценка судьей после заполнения человеческих файлов

```bash
python tools/judge_traces.py report
```

человеческие файлы: labels/p2_judge/boldyrev.jsonl, kashnikova.jsonl и consensus.jsonl
правила разметки и запусков находятся в labels/p2_judge/README.md
новый пакет отделяет известный пример ошибки от отложенной проверки
исходный p2_blind сохранен для истории и для новой разметки не используется
подставная проверка памяти воспроизводится тестом

```bash
python -m pytest tests/test_counterexamples.py::test_crash_notes_distinguish_short_and_long_utf8_values -v
```

проверка порядка закупки и принятия четвертого контракта

```bash
python -m pytest tests/test_counterexamples.py::test_overlap_order_before_accept_can_supply_fourth_contract -v
```

отдельная проверка исправлений без подмены исходного v1

```bash
python -m company.runner --variant 4 --team team_04 --agent both --safe-actions --tag v2 --no-cache --custom examples/counterexamples.json --out artifacts/p3
python -m company.runner --variant 4 --team team_04 --agent both --safe-actions --tag v2 --no-cache --split dev --out artifacts/p3
```
