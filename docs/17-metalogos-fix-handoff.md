# Бриф агенту Metalogos: доработка по итогам приёмки v0.42.0 (F1, F2)

От: контур ЗАГРИБАЛКА (consumer, пин v0.42.0 принят, GREEN-WITH-FINDINGS).
Кому: агент/команда Metalogos (ShkodnikAI/Metalogos-).
Основание: приёмка по ТЗ [15](15-metalogos-tz.md) — отчёт [16](16-metalogos-0.42.0-acceptance.md); возвраты ZAGRIBALKA [#19](https://github.com/ShkodnikAI/ZAGRIBALKA/issues/19) (F1), [#20](https://github.com/ShkodnikAI/ZAGRIBALKA/issues/20) (F2).
Приоритеты: **F2 — P1** (security-parity), **F1 — P2** (shipped-пример + слепое пятно CI). Оба не блокируют пин; присутствуют в v0.41.0 и v0.42.0 (не регрессии 0.42.0).

Все команды ниже — из корня репо Metalogos-, релизным бинарём `mlog` (v0.42.0, sha256 `9fba6295e7c12aae3c8c8c5dac2d3f68131c6af0e301f8c9718954d4245e9806`).

---

## F1 (P2). Shipped-пример p_ws_chat.mlog не парсится

### Воспроизведение
```
mlog check examples/p_ws_chat.mlog
error: parse error: --> 11:16
11 |   middleware: ["rate_limit"]
   |                ^--- expected IDENT or RBRACKET
```

### Причина
- Грамматика `mlogserver.middleware` — список IDENT (REFERENCE.md §serve: `middleware: [session, csrf, security_headers]`; доступные middleware: `session`, `csrf`, `security_headers`).
- В примере (№1035, ZG-4, ADR-0227) — строковый литерал `"rate_limit"`, которого нет в списке доступных middleware.
- Файл без `.expected` → golden battery (`tests/golden.rs`, пары .mlog+.expected) его не покрывает; serve-тесты №1035 используют inline-фикстуры, а не shipped-файл. Дефект прошёл CI незамеченным.

### Что сделать
1. Починить `examples/p_ws_chat.mlog`: убрать строку `middleware: ["rate_limit"]` (чат-эхо не требует middleware) либо заменить на валидную IDENT-форму из доступного списка. Сохранить `ws_path: "/ws"`, `on_ws_*` и `profile capability { allow_carrier: "ws_broadcast" }`.
2. Закрыть класс дефекта: CI-гейт «shipped serve-примеры парсятся» — `mlog check` по всем `examples/*.mlog`, содержащим блок `mlogserver` (или по всем shipped-примерам), blocking. Polygon-seam: намеренно сломанный serve-пример в фикстуре обязан валить гейт.

### Acceptance
- `mlog check examples/p_ws_chat.mlog` = 0 findings.
- `mlog serve examples/p_ws_chat.mlog`: WS-upgrade на `/ws` → 101; welcome-фрейм на open; echo + broadcast на message; без `ws_path` → отказ upgrade (fail-closed).
- Новый гейт ловит сломанный serve-пример (мутация RED → фикс GREEN).
- CHANGELOG-строка; leak/golden по дисциплине; без изменения грамматики (ADR не требуется, если решение — только пример).

---

## F2 (P1). ok_01_redact_pii_print: TW/VM parity runtime-clearance (redact → print)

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
Компиляция зелёная на обоих бэкендах. Контракт корпуса (`tests/run_leak_suite.rs`, `leak_positives_pass`, BLOCKING): ok_* обязаны компилироваться И работать с output из `.expected` (`masked`). Runner использует `metalogos::run_program` — по-видимому TW-лейн, поэтому CI зелёный, а CLI VM-лейн красный.

### Локусы
- VM: `src/vm.rs` (~1165, 1232) — runtime value-label enforcement (ADR-0156, `[SINK_CLEARANCE_RUNTIME]`).
- TW: `src/runtime_labels.rs` (~25, 457, 532) — second line №952; на print(redacted-private) не срабатывает.
- `redact(note, "pii")` маскирует содержимое ([REDACT] audit-event: «target conf 'private'»), но метка значения остаётся `private, trusted`. Сообщение отказа само ссылается на №326: «redact() in the foreground contour is the sanctioned downward move».

### Требуется решение владельца (не решать односторонне)
Семантика `print(redact(private))`:
- **Вариант A — оба пропускают.** redact — санкционированный downward move для print (№326): маскированное содержимое допустимо в foreground-print. Выровнять VM-лейн (не отказывать на redacted-значении в print) либо определить, что redact понижает conf-метку для замаскированного значения. Зафиксировать правило в ADR-аддендуме (№952/№326) и REFERENCE.
- **Вариант B — оба отказывают.** redact ≠ декласификация: print(private) запрещён независимо от маскирования. Выровнять TW-лейн (добавить enforcement), перекалибровать ok_01 (перевести в n*-негатив с .error-контрактом либо изменить программу на легальный поток), обновить корпусные комментарии и REFERENCE.

Направление VM сейчас — fail-closed (строже); TW соответствует shipped-контракту ok_01. Любой вариант допустим, но **вердикт обязан быть одинаковым на обоих бэкендах** и закреплённым тестом.

### Что сделать (после решения)
1. Выровнять лейны по выбранному варианту.
2. Parity-тест в `tests/crosscheck_backends.rs` (или семье №952): ok_01 и класс программ «redact → print» — один вердикт TW=VM; polygon-seam (мутация enforcement валит тест).
3. Если вариант B — перекалибровка ok_01 + .error/.expected по контракту корпуса; leak suite зелёная в обоих лейнах.
4. ADR-аддендум с решением владельца; CHANGELOG-строка (security-класс: parity runtime-clearance).

### Acceptance
- `mlog run` и `mlog run --reference` на ok_01 (или его перекалиброванной форме) дают одинаковый вердикт и одинаковый output/класс отказа.
- Leak suite (negatives + positives) зелёная; новый parity-тест зелёный; мутация enforcement → RED.
- ZAGRIBALKA снимает parity-watch ok_01 в CI S0-01 после re-acceptance.

---

## Опционально (P2/P3, из уроков приёмки — не блокирует)

1. **`mlog test --property clearance_matrix --require-nonvacuous`** (или `--min-refusals N`): exit 1 при refusals_confirmed = 0. Сейчас vacuous-HOLD пустой матрицы — by design (тест n1039 это пинит), и consumer вынужден парсить stdout для control «refusals ≥ 1». Флаг даст CI-гейт по exit-code без парсинга; дефолтное поведение не менять.
2. **CLI suite-режим для cross-module leak-пар**: `mlog check --suite examples/leak` (или `--with-context <writer>`) — прогон корпуса в одном процессе. Сейчас cross-module registry (№386/№405) требует cargo-лейн; consumer без Rust-тулчейна воспроизводит через `check --root <writer>` (работает, но это workaround). Suite-режим даст полную blocking-приёмку релизным бинарём.
3. **glibc-база бинаря (P3, наблюдение)**: `mlog-linux-x86_64` требует weak `GLIBC_2.39`; на Debian 12 (glibc 2.36) работает с warning. Для consumer-CI на старых LTS рассмотреть сборку с более низкой glibc-базой (или musl-вариант). Не дефект — работоспособность подтверждена полным прогоном.

---

## Процесс и сдача

- Каждый пункт — наряд по дисциплине: спека → реализация → leak-negatives/golden → polygon → ADR (где нужно решение) → CHANGELOG → релиз-ноут.
- F2 начинается с **запроса решения владельца** о семантике redact→print (варианты A/B выше); F1 решения владельца не требует.
- Релиз — следующий train по ADR-0189 §5 (patch 0.42.1 или 0.43.0 — на усмотрение исполнителя); rc↔final SHA equality; SHA256SUMS + BUILD-INFO обязательны.
- После релиза — уведомить контур ЗАГРИБАЛКА: re-acceptance по [16](16-metalogos-0.42.0-acceptance.md) (те же гейты, оба бэкенда), обновление пина (infra/metalogos-pin.json, D-074), закрытие возвратов #19/#20, снятие parity-watch.
- Ссылки для агента: ZAGRIBALKA issues #19/#20 (полные тексты возвратов), docs/16 (отчёт приёмки с маппингом ТЗ→ZG→ADR и методологией), docs/15 (исходное ТЗ).
