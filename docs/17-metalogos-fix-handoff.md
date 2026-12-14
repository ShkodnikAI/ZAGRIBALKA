# Задание (наряд) для Metalogos: доработка по итогам приёмки v0.42.0

| Поле | Значение |
|---|---|
| **Заказчик** | Платформа ЗАГРИБАЛКА (consumer Metalogos; репо `ShkodnikAI/ZAGRIBALKA`) |
| **Исполнитель** | Команда / агент Metalogos (репо `ShkodnikAI/Metalogos-`) |
| **Основание** | ТЗ ЗАГРИБАЛКА (docs/15) исполнено: ZG-1…9 в v0.41.0, ZG-10…12 в v0.42.0. Приёмка v0.42.0 — **GREEN-WITH-FINDINGS** (отчёт docs/16). Возвраты: ZAGRIBALKA issues [#19](https://github.com/ShkodnikAI/ZAGRIBALKA/issues/19) (F1), [#20](https://github.com/ShkodnikAI/ZAGRIBALKA/issues/20) (F2) |
| **Приоритеты** | **F2 — P1** (security: TW/VM parity runtime-clearance); **F1 — P2** (shipped-пример + слепое пятно CI); O1–O3 — P2/P3 опционально |
| **Статус пина** | v0.42.0 **принят** заказчиком; задание не блокирует пин. Оба дефекта присутствуют и в v0.41.0 — **не регрессии 0.42.0** |
| **Ожидаемый релиз** | Следующий train по ADR-0189 §5 (patch 0.42.1 или 0.43.0 — на усмотрение исполнителя) |
| **Дата выдачи** | 2026-12-14 |

Все команды ниже выполняются из корня репо Metalogos- релизным бинарём `mlog`:
- версия: **v0.42.0** (2026-12-11), source commit `4b1eadbde89beee7fd605eccbad9aaf8319a522e`;
- бинарь: `mlog-linux-x86_64`, sha256 `9fba6295e7c12aae3c8c8c5dac2d3f68131c6af0e301f8c9718954d4245e9806` (сверен с SHA256SUMS релиза);
- бэкенды: VM (дефолт) и TW (`--reference`); **вердикты обязаны совпадать на обоих**.

---

## 0. Контекст: что проверено приёмкой (планка качества)

Приёмка заказчика — бинарный уровень, оба бэкенда: leak suite **72/72 negatives** (0 class-mismatch), ZG-goldens **8/8** (pg_spot, policy_matrix, jobs_aggregate, crypto_smoke, telemetry, metric_read, multipart_media, vision_handle), property-harness mutation-proof (control refusals_confirmed ≥ 1), pg-polygon, crypto-parity (argon2id/authenticate/cost-tail/ARGON2_WEAK/label-preserving roundtrip), `check --root` multi-module pg = 0 findings / 0 UNCHECKED_RESULT, аудит 0 [ERROR], живой WS-smoke (101 + welcome/echo/broadcast; без `ws_path` → fail-closed 404), golden battery 213/215 (feature-gated исключения задокументированы).

Задание закрывает единственные два расхождения, найденные приёмкой.

---

## F1 (P2). Shipped-пример `examples/p_ws_chat.mlog` не парсится

### Мотивация
Golden WS-пример (№1035, ZG-4, ADR-0227) — витрина поверхности WebSocket для потребителя. В shipped-виде неработоспособен; дефект прошёл CI, потому что файл не покрыт golden battery.

### Воспроизведение
```
mlog check examples/p_ws_chat.mlog
error: parse error: --> 11:16
11 |   middleware: ["rate_limit"]
   |                ^--- expected IDENT or RBRACKET
```
Воспроизводится на v0.41.0 и v0.42.0.

### Причина
- Грамматика `mlogserver.middleware` — список **IDENT** (REFERENCE.md §serve: `middleware: [session, csrf, security_headers]`; доступные middleware: `session`, `csrf`, `security_headers`).
- В примере — строковый литерал `"rate_limit"`; такого middleware в списке нет.
- У файла нет `.expected` → `tests/golden.rs` (пары .mlog+.expected) его не покрывает; serve-тесты №1035 используют inline-фикстуры, а не shipped-файл.

### Требования
1. Починить `examples/p_ws_chat.mlog`: убрать строку `middleware: ["rate_limit"]` (чат-эхо не требует middleware) либо заменить на валидную IDENT-форму из доступного списка. **Сохранить** `ws_path: "/ws"`, блоки `on_ws_open/on_ws_message/on_ws_close`, `profile capability { allow_carrier: "ws_broadcast" }`.
2. Закрыть класс дефекта системно: blocking CI-гейт «shipped serve-примеры парсятся» — `mlog check` по всем `examples/*.mlog`, содержащим блок `mlogserver` (допустимо — по всем shipped-примерам).
3. Polygon-seam гейта: намеренно сломанный serve-пример в фикстуре обязан валить гейт (RED → фикс → GREEN).

### Acceptance
- `mlog check examples/p_ws_chat.mlog` = 0 findings.
- `mlog serve examples/p_ws_chat.mlog`: WS-upgrade на `/ws` → **101 Switching Protocols**; welcome-фрейм на open; echo + broadcast на message; вариант без `ws_path` → отказ upgrade (fail-closed).
- Новый гейт ловит мутацию (сломанный serve-пример).
- CHANGELOG-строка; leak/golden по дисциплине. Грамматика не меняется — ADR не требуется, если решение ограничивается примером и гейтом.

---

## F2 (P1). `ok_01_redact_pii_print`: TW/VM parity runtime-clearance (redact → print)

### Мотивация
Корпусный контракт (`tests/run_leak_suite.rs`, `leak_positives_pass`, BLOCKING=true): ok_* обязаны компилироваться **и работать** с output из `.expected`. На VM-лейне релизный бинарь отказывает, на TW — проходит. Расхождение лейнов на поверхности безопасности (runtime value-label second line, №952) — класс дефекта, который потребитель не может обойти сетевым контрактом; требуется единый вердикт.

### Воспроизведение
```
mlog run examples/leak/ok_01_redact_pii_print.mlog
# VM → rc=1:
error: [SINK_CLEARANCE_RUNTIME] sink clearance violated at runtime:
print argument #0 carries label 'private, trusted' (line 0) — the value-label
second line (№952); deny reason class: PII_EGRESS_OUTPUT

mlog run --reference examples/leak/ok_01_redact_pii_print.mlog
# TW → rc=0, stdout: masked
```
Компиляция зелёная на обоих бэкендах. Воспроизводится на v0.41.0 и v0.42.0. Runner leak-suite использует `metalogos::run_program` (по-видимому TW-лейн) → CI исполнителя зелёный, CLI VM-лейн красный.

### Локусы
- **VM:** `src/vm.rs` (~1165, ~1232) — runtime value-label enforcement (ADR-0156, `[SINK_CLEARANCE_RUNTIME]`).
- **TW:** `src/runtime_labels.rs` (~25, ~457, ~532) — second line №952; на `print(redacted-private)` не срабатывает.
- `redact(note, "pii")` маскирует содержимое ([REDACT] audit-event: «target conf 'private'»), метка значения остаётся `private, trusted`. Сообщение отказа ссылается на №326: «redact() in the foreground contour is the sanctioned downward move».

### Требуется решение владельца (не решать односторонне)
Семантика `print(redact(private))`:

- **Вариант A — оба лейна пропускают.** redact — санкционированный downward move для foreground-print (№326): замаскированное содержимое допустимо в print. Выровнять VM-лейн (не отказывать на redacted-значении в print) либо определить, что redact понижает conf-метку замаскированного значения. Правило зафиксировать в ADR-аддендуме (№952/№326) и REFERENCE.
- **Вариант B — оба лейна отказывают.** redact ≠ декласификация: `print(private)` запрещён независимо от маскирования. Выровнять TW-лейн (добавить enforcement), перекалибровать ok_01 (перевести в n*-негатив с `.error`-контрактом либо изменить программу на легальный поток), обновить корпусные комментарии и REFERENCE.

Направление VM сейчас — fail-closed (строже); TW соответствует shipped-контракту ok_01. Допустим любой вариант, но **вердикт обязан быть одинаковым на обоих бэкендах** и закреплённым тестом.

### Требования (после решения владельца)
1. Выровнять лейны по выбранному варианту.
2. Parity-тест в `tests/crosscheck_backends.rs` (или семье №952): ok_01 и класс программ «redact → print» — один вердикт TW=VM; polygon-seam (мутация enforcement валит тест).
3. При варианте B — перекалибровка ok_01 (`.error`/`.expected` по контракту корпуса); leak suite зелёная в обоих лейнах.
4. ADR-аддендум с решением владельца; CHANGELOG-строка (security-класс: parity runtime-clearance).

### Acceptance
- `mlog run` и `mlog run --reference` на ok_01 (или перекалиброванной форме) дают одинаковый вердикт и одинаковый output/класс отказа.
- Leak suite (negatives + positives) зелёная; новый parity-тест зелёный; мутация enforcement → RED.
- Заказчик снимает parity-watch ok_01 в CI S0-01 после re-acceptance.

---

## Опционально (P2/P3, из уроков приёмки — не блокирует релиз)

### O1 (P2). Non-vacuous флаг property-harness
`mlog test --property clearance_matrix --require-nonvacuous` (или `--min-refusals N`): exit 1 при `refusals_confirmed = 0`. Сейчас vacuous-HOLD пустой матрицы — by design (тест n1039 пинит), и consumer вынужден парсить stdout для control «refusals ≥ 1». Флаг даст CI-гейт по exit-code; **дефолтное поведение не менять**.

### O2 (P2). CLI suite-режим для cross-module leak-пар
`mlog check --suite examples/leak` (или `--with-context <writer>`): прогон корпуса в одном процессе. Cross-module registry (№386/№405) сейчас требует cargo-лейн; consumer без Rust-тулчейна воспроизводит через `check --root <writer>` (работает, но workaround). Suite-режим даст полную blocking-приёмку релизным бинарём.

### O3 (P3, наблюдение). glibc-база бинаря
`mlog-linux-x86_64` требует weak `GLIBC_2.39`; на Debian 12 (glibc 2.36) работает с warning (работоспособность подтверждена полным прогоном приёмки). Для consumer-CI на старых LTS рассмотреть более низкую glibc-базу или musl-вариант. Не дефект.

---

## Процесс и дисциплина исполнения

- Каждый пункт — наряд по дисциплине исполнителя: **спека → реализация → leak-negatives + golden → polygon → ADR (где нужно решение) → CHANGELOG → релиз-ноут**.
- **F2 начинается с запроса решения владельца** о семантике redact→print (варианты A/B). F1 решения владельца не требует.
- Релиз — следующий train по ADR-0189 §5; **rc↔final SHA equality** (release_train_gate rule 2); `SHA256SUMS` + `BUILD-INFO.txt` обязательны; blocking CI на cut.
- Не менять семантику существующих программ вне выбранного варианта F2 (совместимость по образцу ТЗ docs/15 §5).

## Сдача и re-acceptance заказчиком

1. После релиза уведомить контур ЗАГРИБАЛКА (issue-комментарий в #19/#20 или новый наряд-трекер).
2. Заказчик прогоняет re-acceptance по docs/16: те же гейты, оба бэкенда, новый бинарь + sha256-сверка.
3. При зелёном прогоне: обновление пина (`infra/metalogos-pin.json`, решение D-074), закрытие возвратов #19/#20, снятие parity-watch ok_01 в CI S0-01.
4. Артефакты сдачи исполнителя: номер релиза + sha256, CHANGELOG-строки, ADR-аддендум (F2), ссылки на тесты (parity-тест F2, гейт F1, polygon-seams).

## Ссылки

- Возвраты с полными текстами: [ZAGRIBALKA #19](https://github.com/ShkodnikAI/ZAGRIBALKA/issues/19) (F1), [#20](https://github.com/ShkodnikAI/ZAGRIBALKA/issues/20) (F2).
- Отчёт приёмки: `ShkodnikAI/ZAGRIBALKA` → `docs/16-metalogos-0.42.0-acceptance.md` (маппинг ТЗ→ZG→ADR, методология, гейты).
- Исходное ТЗ: `docs/15-metalogos-tz.md`. Настоящий документ в репо заказчика: `docs/17-metalogos-fix-handoff.md`.
- Релизы исполнителя: `ShkodnikAI/Metalogos-` → v0.41.0, v0.42.0.
