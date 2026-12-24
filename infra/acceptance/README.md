# Acceptance harness Metalogos (контур ЗАГРИБАЛКА)

Формализованный прогон гейтов docs/16 по пину `infra/metalogos-pin.json`. Используется:
- при re-acceptance нового релиза Metalogos (docs/17 §«Сдача»);
- в CI S0-01 (наряд #5): `.github/workflows/metalogos-gates.yml` → `scripts/ci/metalogos_gates.py`.

## Состав
- `run_gates.py` — фазовый раннер: `smoke | neg | pos | golden | root | property | ws | audit | battery`.
  Использование: `python3 infra/acceptance/run_gates.py <phase> <workspace>`, где workspace содержит
  `bin/mlog-linux-x86_64` (релизный бинарь) и `src/repo` (corpus тега). Результаты — `<workspace>/results/<phase>.json`.
- `fixtures/` — cross-module pg fixture (`root.mlog`, `helpers/pg_helper.mlog`, `helpers/leaky_helper.mlog`)
  и ZG-черновик policy для property-контроля (`zg_policy.mlog`, машинный словарь sink'ов №1032).
- `results/` — зафиксированные результаты приёмок (`0.43.0/results.json`).

## Гейты (обо бэкенда: VM + TW `--reference`)
| Фаза | Гейт |
|---|---|
| smoke | F2-parity ok_01 (оба лейна) + статус F1 p_ws_chat |
| neg | leak negatives 100% caught (standalone check; cross-module n386/n405 — `check --root`) |
| pos | ok-позитивы 100% (оба лейна, output = `.expected`) |
| golden | ZG-goldens 8/8 + p_jobs_pg_aggregate check |
| root | multi-module pg: 0 findings / 0 UNCHECKED_RESULT + cross-module leak caught |
| property | `clearance_matrix`: HOLD + refused-confirmed ≥ 1 (vacuous-HOLD не принимается, docs/16 §7) |
| ws | live WS smoke: 101 + welcome/echo/broadcast; без `ws_path` → fail-closed |
| audit | 0 `[ERROR]` на ZG-программах |
| battery | информационно: пары top-level `.mlog`+`.expected`; env-allowlist — в `scripts/ci/metalogos_gates.py` |

Env: `METALOGOS_MOCK_PG=1`, `METALOGOS_MOCK_LLM=1` (mock-first, docs/16 §6). cwd corpus — корень репо Metalogos.

## Re-acceptance нового релиза (кратко)
1. Обновить пин (версия, sha256 из SHA256SUMS релиза, source commit из BUILD-INFO).
2. `python3 scripts/ci/metalogos_gates.py` — полный прогон + вердикт.
3. Отчёт `docs/NN-…md`, решение в `docs/04` (D-07x), обновить returns/issues.
