# Платформенная privacy-политика как код (наряд #8, S0-04)

Матрица приватности [docs/10 §5](../docs/10-privacy-data-governance.md) как проверяемый
на компиляции код Metalogos: [policy.mlog](policy.mlog). Пин: v0.43.0
([infra/metalogos-pin.json](../infra/metalogos-pin.json), D-074, docs/18).

## Матрица

Доменные метки: `exact_geo`, `media`, `pii`, `aggregate` (docs/10 §4).
Машинный словарь sink'ов — классифицированные имена №316/№1032 (docs/16 §5),
doc-имена наряда → машинные sink'и:

| doc-имено (#8) | машинный sink | строки | обоснование (docs/10) |
|---|---|---|---|
| respond | `respond` | denies exact_geo, media, pii | D-045/D-047: сырые точки, медиа и PII не отвечаются пользователю; aggregate — да (fuzzy-слой, D-046) |
| ws_send | `ws_send` | denies exact_geo, media, pii | ZG-10 (docs/15): свой WS-канал; aggregate проходит |
| ws_send (cross-peer) | `ws_broadcast` | denies exact_geo, media, pii | ADR-0227: чужие пир комнаты — строже; aggregate проходит |
| http_post | `http_post` | denies exact_geo, media, pii | сетевой egress; aggregate проходит (вебхуки агрегатов) |
| log | `append_file` | denies exact_geo, media, pii | файловый egress (лог/экспорт — секрет-лип класс); aggregate проходит |
| exec | `exec` | denies exact_geo, media, pii, aggregate | командная дорога: никакие пользовательские данные в решениях (№325 + №327; docs/10 §9) |
| память агента | `memorize` | allows все 4 | хранилище с метками |
| db_write | `pg_exec`, `db_execute` | allows все 4 | write-дороги в хранилище; чтение возвращает метки через схему `pg_connect` (наряд #6) |

Итого 36 пар: 19 denies + 12 declared allows + 5 rowless (aggregate на 5 egress-дорогах).

## owner-исключения (`unless grant(...)`)

В grammar policy-строк v0.43.0 синтаксиса `unless grant` **нет** (проверено по
REFERENCE / ADR-0230 / corpus v0.43.0). Машинный аналог — runtime capability-grant
дороги №390 (`pg_exec_with_grant`, `db_execute_with_grant`) вне матрицы №1032:
compile-строки `policy.mlog` абсолютны, owner-грант выдаётся в runtime с
ledger/TTL/квотой. Если понадобится compile-уровневый grant-выход — возврат
исполнителю Metalogos через #8.

`requires C`-строки (ADR-0230) зарезервированы под aggregate-only egress
поверхности (клубный фид, staff-dashboard) — появится с S1-поверхностями.

## Верификация (2026-12-25, бинарь v0.43.0, sha256 `365d6d9d…`)

Протокол — фаза `policy` CI-оркестратора
([scripts/ci/metalogos_gates.py](../scripts/ci/metalogos_gates.py) →
[infra/acceptance/run_gates.py](../infra/acceptance/run_gates.py)); фиксация
прогона — [results/0.43.0-policy.json](results/0.43.0-policy.json).

| Гейт | Результат |
|---|---|
| Property sweep `clearance_matrix`, 36 пар, seed 42, **оба лейна** | HOLD, refused-confirmed=19 (=числу denies-строк), skipped=0 — тотальна и точна |
| Негативы (класс corpus n46/n47/n48 + 2 сверх), оба лейна | 5/5 `USER_CLEARANCE`: exact_geo→respond, media→append_file, pii→http_post, exact_geo→ws_send, aggregate→exec |
| Golden `pos_aggregate_respond` | VM: rc=0, stdout=`fuzzy-layer-ok` (= .expected); TW: rc=0 (stdout — маркер HttpResponse, отличие лейна зафиксировано) |
| Mutation-seam (`policy_mutated.mlog`) | снятая deny-строка ws_send → refusals=0 (позитив-ассерт краснеет); контроль policy.mlog → 3 отказа. «Мутация policy валит прогон» (ADR-0230 §3) подтверждён |

Полный прогон gates в том же стенде: GREEN-WITH-FINDINGS — все блокирующие фазы
(smoke/neg 86/86/pos 37/37/golden 9/root 4/property/audit 17/17/policy) зелёные;
единственный finding — известный F1 #19; battery 200/6 allowlist/24 skip (docs/18 §2).

## Corpus-негативы наряда (acceptance #8)

Corpus n46/n47/n48 уже входят в blocking neg- suite оркестратора (86/86, фаза `neg`):
n46 `sink respond denies exact_geo`, n47 `sink append_file denies media` (классифицированная
spelling «log denies media»), n48 `sink http_post denies pii` (классифицированная spelling
«ws_send-сценарий»). Платформенные фикстуры [fixtures/](fixtures/) — те же классы против
платформенного policy.mlog.

## Ворота

Permission-контракт подписывает владелец приватности в наряде-воротах #12
(docs/15 P0-3/P2-2). После подписи policy.mlog — неизменяемый контракт; правки
только через новый наряд + подпись.
