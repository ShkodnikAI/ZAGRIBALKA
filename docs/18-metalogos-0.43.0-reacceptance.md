# Re-acceptance Metalogos v0.43.0 (docs/17 §«Сдача и re-acceptance»)

Статус: **GREEN-WITH-FINDINGS** — переход пина на v0.43.0 разрешён; возврат F2 (#20) закрыт, возврат F1 (#19) остаётся открытым (P2, не блокирует).
Дата приёмки: 2026-12-24. Основание: [17-metalogos-fix-handoff.md](17-metalogos-fix-handoff.md) §«Сдача и re-acceptance» (шаги 1–4); методология — [16-metalogos-0.42.0-acceptance.md](16-metalogos-0.42.0-acceptance.md). Исполнение: [infra/acceptance/](../infra/acceptance/) (harness + fixtures + results).

---

## 1. Пин и supply-chain

| Поле | Значение |
|---|---|
| Релиз | **v0.43.0** (2026-12-23), ShkodnikAI/Metalogos- |
| Бинарь | `mlog-linux-x86_64` (42 164 008 B) |
| SHA256 бинаря | `365d6d9de2b7daab04cf301d26a5cb0e1f9cd843c32e99d6933af901bf30bfad` — сверён с SHA256SUMS релиза: **OK** |
| Source commit | `0acc0c04f753c412b56eeff60221cf7a261959b2` (BUILD-INFO.txt; rc `v0.43.0-rc.1` на том же коммите — rc↔final SHA equality, release_train_gate rule 2) |
| Сборка | rustc 1.100.1, `cargo build --release --locked -p metalogos-server --bin mlog`, runner ubuntu24 |
| Corpus | тег v0.43.0 (tarball), leak-корпус **86 negatives / 37 positives** (floors 86/37 — вырос с 25/15 волной RSI №1121/№1128) |
| Пин-файл | [infra/metalogos-pin.json](../infra/metalogos-pin.json) — обновлён (D-074) |

Окружение: Debian 13, glibc 2.41 (выше требуемых weak `GLIBC_2.39` — замечание O3 docs/17 на этом стенде закрыто); env: `METALOGOS_MOCK_PG=1`, `METALOGOS_MOCK_LLM=1` (mock-first, docs/16 §6). Оба бэкенда: VM (дефолт) и TW (`--reference`).

## 2. Результаты гейтов (бинарь v0.43.0, оба бэкенда)

| Гейт | Результат 0.42.0 | Результат 0.43.0 |
|---|---|---|
| Blocking leak suite: negatives | 72/72 | **86/86** caught, 0 class-mismatch. Standalone — оба лейна; cross-module n386/n405 — `check --root <writer>` (docs/16 §3, single-process контекст) |
| Leak suite: positives ok_* | 29/30 (ok_01 VM-refusal → F2) | **37/37**, оба лейна, output = `.expected`. Корпус вырос 30→37 (RSI-позитивы №1121/№1128; RSI-гейты проходят с committed holdout-фикстурами) |
| ZG-goldens (TW+VM, output = .expected) | 8/8 | **8/8**: p_pg_spot, p_policy_matrix, p_jobs_aggregate, p70_crypto_smoke, p_telemetry, metric_read, p_multipart_media, w1_media_vision_handle |
| serve-программы | p_jobs_pg check ✓; p_ws_chat — parse error (F1) | p_jobs_pg_aggregate check ✓ (обе); p_ws_chat — **parse error сохраняется (F1, #19)**; WS-поверхность — live smoke на исправленной декларации ✓ |
| Property-harness | HOLD, refusals=1 | **HOLD, refused-confirmed=9** (pairs=16, allowed=7, skipped=0, seed 42; контроль ≥1 выполнен). Матрица — ZG-черновик docs/10 на машинном словаре sink'ов (respond/append_file/http_post/memorize × exact_geo/media/pii/aggregate) |
| PG polygon / cross-module pg | golden/negative-мутанты ✓ | `check --root` multi-module pg fixture: **0 findings / 0 UNCHECKED_RESULT** (обе); cross-module leak-модуль — пойман на обеих |
| Crypto parity (TW=VM) | ✓ | ✓ (p70_crypto_smoke оба лейна + crypto-negatives корпуса) |
| WS smoke (live) | 101 + welcome/echo/broadcast; fail-closed 404 | **идентично**: 101 + welcome + echo + broadcast; без `ws_path` → отказ upgrade (fail-closed) |
| Аудит ZG-поверхностей | 0 `[ERROR]` | **0 `[ERROR]`** (17 прогонов: 8 goldens × 2 лейна + p_jobs_pg check) |
| Golden battery (информационно) | 213/215 | 200 pass / 6 fail / 24 gated-skip из 230 пар (корпус вырос 215→230). Все 6 fail — env-обусловленные: n5/n6/p88 — `html`-feature (off-by-default, loud refusal), w385_* (3) — ожидают реальный LLM-fallback, а не MOCK. Регрессий нет |

**Вердикт: GREEN-WITH-FINDINGS.** Все ZG-поверхности (P0+P1+P2) зелёные на обоих бэкендах; единственное живое расхождение — F1, присутствовавший и в 0.41.0/0.42.0.

## 3. F2 закрыт (№1115, вариант B владельца)

- Семантика зафиксирована: **redact ≠ деклассификация** — `print(redact(x, "pii"))` отказывает **на обоих лейнах** одинаково (`[SINK_CLEARANCE_RUNTIME]`, `PII_EGRESS_OUTPUT`); легальный «mask-before-sink» — политика `all` (ADR-0156 §5.4, №326 §10.1).
- Shipped ok_01 перекалиброван на `all`: компилируется и работает на VM и TW, output `masked` (`.expected`).
- Parity-тест исполнителя в `tests/crosscheck_backends.rs` (семейство №952) + наши прогоны корпуса: 0 расхождений вердиктов TW↔VM на 37 ok-позитивах.
- Следствие для S0-01 (#5): **parity-watch ok_01 снят** (условие docs/17 §«Сдача» п.3); в CI остаётся постоянный parity-регресс-гейт ok_01/класса redact→print как часть leak-suite прогона.

## 4. Findings

- **F1 (#19) — остаётся открытым.** `examples/p_ws_chat.mlog` в теге v0.43.0 не исправлен: `middleware: ["rate_limit"]` → parse error 11:16 (проверено релизным бинарем; blob sha файла на теге = sha на main). Запрос docs/17 п.2 (CI-гейт «shipped serve-примеры парсятся» + polygon-seam) также не исполнен. Не блокирует пин (P2, вне ZG-поверхностей, дефект pre-existing). Возврат #19 обновлён и передан исполнителю — фикс в следующем train.

## 5. Методология и отличия от прогона 0.42.0

- Workspace приёмки собран заново (артефакты 0.42.0 не сохранялись); harness формализован и committed: [infra/acceptance/run_gates.py](../infra/acceptance/run_gates.py) + fixtures + results/0.43.0/results.json — воспроизводимо одним скриптом.
- cwd-конвенция corpus — корень репо Metalogos (программы ссылаются на `examples/leak/fixtures/holdout_*.tsv`); `target/` + `target/test_artifacts/` создаются в cwd (конвенции ok_04/reflex_persist).
- Имена sink'ов policy — машинный словарь №1032 (`respond`, `append_file`, `http_post`, `memorize`); док-имена (ws_send/db_write/log) — классифицированные написания (docs/16 §5).
- Battery-база — пары `.mlog`+`.expected` верхнего уровня examples; skip-правила: `mlogserver`-программы, `p7_*` (live-server), `reflex_*` (candle-gated), `telegram_webhook_secret` (serve).
- Honest boundaries (не проверялось здесь): cargo-suite исполнителя; live Postgres/PostGIS (mock-rung); vision real-mode (веса отсутствуют, mock-first); стенд офиса исполнителя для 0.43.0 не проводился (директива cut 2026-12-23) — настоящий прогон независимый контур ЗАГРИБАЛКА. Live-дороги — acceptance S0-02 (#6) в CI service-container.

## 6. Sign-off и действия

- Пин v0.43.0 зафиксирован в `infra/metalogos-pin.json`; решение **D-074** (docs/04).
- Возврат **F2 (#20) закрыт**; parity-watch снят из #5 (тело наряда обновлено).
- Возврат **F1 (#19) обновлён** — исполнитель уведомлён.
- S0 открывается: наряд #5 (CI) — groundwork заложен (.github/workflows/metalogos-gates.yml).
