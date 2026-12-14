# Приёмка Metalogos v0.42.0 по ТЗ ЗАГРИБАЛКА (docs/15)

Статус: **GREEN-WITH-FINDINGS** — переход на пин v0.42.0 разрешён; два не-блокирующих дефекта возвращены исполнителю (наряды #19, #20).
Дата приёмки: 2026-12-14. Наряд: [#1](https://github.com/ShkodnikAI/ZAGRIBALKA/issues/1). Основание: [15-metalogos-tz.md](15-metalogos-tz.md) §4–6, D-071/D-072.

---

## 1. Пин и supply-chain

| Поле | Значение |
|---|---|
| Релиз | **v0.42.0** (2026-12-11), ShkodnikAI/Metalogos- |
| Бинарь | `mlog-linux-x86_64` (41 767 608 B) |
| SHA256 бинаря | `9fba6295e7c12aae3c8c8c5dac2d3f68131c6af0e301f8c9718954d4245e9806` — сверен с SHA256SUMS релиза: **OK** |
| Source commit | `4b1eadbde89beee7fd605eccbad9aaf8319a522e` (rc↔final SHA equality, release_train_gate rule 2) |
| Сборка | rustc 1.100.1, `cargo build --release --locked -p metalogos-server --bin mlog`, runner ubuntu24 |
| Пин-файл | [infra/metalogos-pin.json](../infra/metalogos-pin.json) |

Плановым по D-072 был 0.41.0; фактический переход — на **0.42.0**: он включает ZG-1…9 (0.41.0) **плюс** ZG-10…12 (pg-rung очереди с lease reclaim, metric read seam, binary multipart ingress) — прямые улучшения для S0/S3. Оба findings присутствуют и в 0.41.0 (проверено отдельным прогоном бинаря 0.41.0) — **не регрессии 0.42.0**.

## 2. Маппинг ТЗ → реализация

| ТЗ (docs/15) | Наряд исполнителя | ADR | Артефакты приёмки |
|---|---|---|---|
| P0-1 `std/db/pg` + PostGIS | ZG-3, №1034 (0.41.0) | ADR-0225 | golden `p_pg_spot` (mock-rung); negatives `n49_pg_sql_concat`, `n50_pg_dsn_env_respond`, `n51_pg_geom_respond`, `n52_pg_exec_drop` |
| P0-2 `std/crypto` | ZG-2, №1033 (0.41.0) | ADR-0226 | `hash_password`/`authenticate` (argon2id, cost-tail, `[ARGON2_WEAK]`), `generate_key`, `ct_eq`, label-preserving `encrypt`/`decrypt`; negatives `n47/n48/n49_roundtrip_*`; golden `p70_crypto_smoke` |
| P0-3 метки + матрица clearance | ZG-1, №1032 (0.41.0) | label-lattice (ADR-0154 ext) | golden `p_policy_matrix`; negatives `n46_clearance_exact_respond`, `n47_clearance_media_log`, `n48_clearance_pii_ws` |
| P1-1 WebSocket в serve | ZG-4, №1035 (0.41.0) | ADR-0227 | живой smoke: 101 + welcome/echo/broadcast; без `ws_path` → fail-closed 404; negative `n49_ws_untrusted_exec` |
| P1-2 телеметрия | ZG-5, №1036 (0.41.0) | ADR-0228 | goldens `p_telemetry`, `metric_read`; negative `n50_log_exact_geo` |
| P1-3 durable jobs | ZG-6, №1037 (0.41.0) | ADR-0229 | golden `p_jobs_aggregate` (idempotency/retries/DLQ) |
| P2-1 vision-инвариант | ZG-7, №1038 (0.41.0) | ADR-0232 | negative `n53_vision_no_doubles`; positive `ok_1038_vision_review_wrap`; `w1_media_vision_handle` |
| P2-2 property-harness | ZG-8, №1039 (0.41.0) | ADR-0230 | `mlog test --property clearance_matrix`; mutation-proof (см. §3) |
| P2-3 http-stream/multipart | ZG-9, №1040 (0.41.0) | ADR-0231 | `http_post_stream_open/next/close`, обязательные opts `{max_bytes, timeout_ms}` |
| ZG-волна 2: jobs pg-rung | ZG-10, №1058 (0.42.0) | ADR-0234 | `p_jobs_pg_aggregate` (check), `ok_1058_jobs_pg_reap`, negative `n1058_jobs_secret_payload_pg`; `jobs_backend`-селектор, lease reclaim, `[JOB_ACK_STALE]` |
| ZG-волна 2: metric read seam | ZG-11, №1059 (0.42.0) | ADR-0233 | golden `metric_read` |
| ZG-волна 2: multipart ingress | ZG-12, №1060 (0.42.0) | ADR-0237 | golden `p_multipart_media`; `ok_1060_media_file_with_grant`; negative `n1060_exact_geo_file_field_no_grant` |

BREAKING №865 (0.41.0) учтён: deny-path carriers `pg_exec_with_grant`, `ws_broadcast`, `http_post_stream_open` — fail-closed lanes (grant-record / ws-declaration / profile permit). Для S0 это означает: grant-потоки pg несут живую grant-запись; ws-broadcast требует объявления lane и profile permit.

## 3. Результаты гейтов (бинарь v0.42.0, оба бэкенда: VM + TW `--reference`)

| Гейт | Результат |
|---|---|
| Blocking leak suite: negatives | **72/72** caught (VM + TW + run-gate), 0 class-mismatch. Cross-module пары (n386/n405) — через `check --root <writer>` (single-process контекст) |
| Leak suite: positives ok_* | **29/30**; `ok_01_redact_pii_print` — VM runtime refusal, TW зелёный → **F2** (#20) |
| ZG-goldens (TW+VM, output = .expected) | **8/8**: p_pg_spot, p_policy_matrix, p_jobs_aggregate, p70_crypto_smoke, p_telemetry, metric_read, p_multipart_media, w1_media_vision_handle |
| serve-программы | `p_jobs_pg_aggregate` check ✓; `p_ws_chat` shipped — parse error (**F1**, #19), исправленная декларация — check ✓ + живой smoke ✓ |
| Property-harness | positive: HOLD, refusals-confirmed=1; shipped-mutated и live-мутация: refusals=0 → control (≥1) RED — **mutation-proof выполнен**; ZG-черновик матрицы (docs/10): 16 пар, 8 refused-confirmed, 8 allowed-confirmed, 0 counterexamples, sweep seed=42 ✓ |
| PG polygon | golden-мутант (конкатенация вместо $1) → `[SQL_DYNAMIC]` ✓; negative-мутант (параметризация n49) → компилируется ✓ |
| Crypto parity (TW=VM) | auth pass/fail ✓, cost-tail ✓, `[ARGON2_WEAK]` warning ✓, rt_deny → `[USER_CLEARANCE]/[CLEARANCE]` на обоих ✓, rt_allow (direct-call form) → compile ✓ на обоих |
| `check --root` multi-module pg | 0 findings / **0 UNCHECKED_RESULT** ✓; module-with-root ✓; run multi-module ✓ |
| Аудит ZG-поверхностей | **0 `[ERROR]`** на всех 10 программах |
| WS smoke (live) | `ws_path` объявлен → **101 Switching Protocols**, фреймы `welcome, ws-0` / `echo: hello` / `said: hello`; без объявления → **404 fail-closed** ✓ |
| Golden battery (информационно) | **213/215** (1 TBD-skip; исключения: p7_* — live-server, reflex_seq_*/reflex_gen_*/reflex_batch_train(TW) — candle-gated `[BUILTIN_PARKED]`, p88/n5/n6 — feature-gated; p100_mcp_echo — exec-gated, прошёл с METALOGOS_ALLOW_EXEC=1) |

**Вердикт: GREEN-WITH-FINDINGS.** Все поверхности безопасности ТЗ (P0+P1+P2) зелёные на обоих бэкендах; findings — вне ZG-поверхностей и не блокируют пин.

## 4. Findings (возвраты исполнителю)

- **F1 (#19):** `examples/p_ws_chat.mlog` не парсится (`middleware: ["rate_limit"]` — грамматика ждёт IDENT; REFERENCE: `[session, csrf, security_headers]`). Присутствует в 0.41.0 и 0.42.0. У файла нет `.expected` → golden battery не покрывает. WS-поверхность проверена на исправленной декларации.
- **F2 (#20):** `ok_01_redact_pii_print` — VM runtime `[SINK_CLEARANCE_RUNTIME]` на `print(redact(private))`, TW passes `masked`. TW/VM parity break runtime value-label second line (№952). Присутствует в 0.41.0 и 0.42.0. Направление VM — fail-closed. Запрошено решение владельца о семантике redact→print; до решения — parity-watch в CI S0-01 (#5).

Токен интеграции ограничен репо ZAGRIBALKA, поэтому возвраты заведены в трекере ZAGRIBALKA (#19, #20) и подлежат передаче команде Metalogos.

## 5. Методология и отклонения от формулировок ТЗ

- Приёмка — **бинарный уровень** (релизный артефакт), репликация cargo-suite семантики: `run_leak_suite.rs` (EXPECTED-класс из `.error`, ok_* output = `.expected`), `golden.rs` (stdout = `.expected`), `naryad_1039_property.rs` (mutation-proof = control refusals_confirmed ≥ 1, а не exit-code: vacuous-HOLD на пустой матрице — by design), `naryad_1033_crypto.rs` (rt_allow — direct-call form без flow).
- Нумерация negatives исполнителя отличается от предложенной в ТЗ (append-only корпус): n49–n53 вместо n40–n43; маппинг в §2.
- Имена API: `pg_exec_with_grant` (grant-лейн), `http_post_stream_open/next/close`, `ws_broadcast` под profile permit, `jobs_backend: "kv"|"pg"` селектор, `--property clearance_matrix` (вместо permission_matrix). Sink-имена политики: `respond`, `append_file`, `http_post`, `memorize` (классифицированные написания log/ws/db-лейнов).
- Argon2: defaults — OWASP floor crate (19456 KiB/2/1); явный cost-tail поддержан; ниже floor — `[ARGON2_WEAK]` audit-warning (соответствует ТЗ «предупреждение аудита»).
- Окружение приёмки: Debian 12 sandbox, glibc < 2.39 (weak-version warning бинаря — работоспособность подтверждена полным прогоном); `target/` и `target/test_artifacts/` созданы (cwd-конвенции ok_04/reflex_persist).

## 6. Честные границы (не проверялось здесь)

- **Cargo-suite исполнителя** (tests/*.rs) в sandbox не запускался (нет Rust-тулчейна); на cut 0.41.0 исполнитель заявляет CI 61 success / 0 blocking-fails; 0.42.0 — rc↔final SHA equality. Бинарная приёмка покрывает поверхности ТЗ.
- **Live Postgres/PostGIS** не поднимался: golden-лейн — детерминированный mock-rung (`METALOGOS_MOCK_PG=1`, №898). Live-дорога (allowlisted DSN env) — acceptance S0-02 (#6) в CI service-container.
- **Vision real-mode**: mock-first; без весов real-mode отказывает громко (№294). Приёмка весов определителя — S2 (#14).
- Офисный стенд исполнителя для 0.42.0: «not verified — Sunday stand 2026-12-13»; вердикт владельца — акт при draft pinning. Наша приёмка — независимый контур ЗАГРИБАЛКА.

## 7. Уроки для CI S0 (наряд #5)

1. Property-гейт обязан ассертить **refusals_confirmed ≥ 1** (vacuous-HOLD пустой матрицы — by design, exit 0).
2. Cross-module negatives требуют single-process контекста: cargo-лейн либо `check --root <writer>`.
3. ok_04-подобные фикстуры требуют `target/` в cwd; candle/exec-gated goldens — отдельные job'ы с флагами.
4. **Parity-watch ok_01** (F2) до решения исполнителя: VM и TW обязаны давать один вердикт на redact→print.
5. Пин-сверка sha256 в CI на каждом PR (supply-chain, docs/13 §4).

## 8. Sign-off

- Приёмка проведена: интеграционный контур ЗАГРИБАЛКА (автоматизированный прогон, артефакты: results.json / failures/ в workspace приёмки).
- Вердикт владельца контура: **ожидается** (акт при pinning, процесс исполнителя). Пин v0.42.0 зафиксирован в infra/metalogos-pin.json; переход docs — D-073.
