запуск контрпримеров team_04

команды выполняются из project_company в git-копии репозитория
используется python из окружения с установленными requirements.txt
ключ задаётся через переменную окружения LLM_API_KEY и не сохраняется в git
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

после добавления командного eval_traces участником 1

```bash
root=artifacts/p2/v4_team_04_custom
python tools/eval_traces.py "$root/v0" --compare "$root/v1" --baseline "$root/baseline" --custom examples/counterexamples.json --json > artifacts/p2/p2_eval_custom.json
```

для проверки структуры сценариев уже использован исходный eval_traces преподавателя
его результат сохраняется отдельно как course_eval_custom.json
он не заменяет проверки варианта которые готовит участник 1

после разметки и добавления judge_traces участником 2

```bash
python tools/judge_traces.py artifacts/p2/v4_team_04_custom/v1 --recorded labels/target_judge.jsonl --calibration-run labels/p2_blind/calibration_traces.jsonl --calibration labels/cal_human.jsonl --calibration-recorded labels/cal_judge.jsonl --json > artifacts/p2/p2_judge.json
```

имена файлов ручной разметки согласовываются с участником 2
готовых человеческих меток и ответов судьи в этой ветке нет
отложенная проверка рубрик выполняется отдельно на labels/p2_blind/holdout_traces.jsonl
подставная проверка памяти воспроизводится тестом

```bash
python -m pytest tests/test_counterexamples.py::test_crash_notes_distinguish_short_and_long_utf8_values -v
```

проверка порядка закупки и принятия четвёртого контракта

```bash
python -m pytest tests/test_counterexamples.py::test_overlap_order_before_accept_can_supply_fourth_contract -v
```
