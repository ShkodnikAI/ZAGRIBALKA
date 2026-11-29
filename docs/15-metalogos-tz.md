# ТЗ для Metalogos: расширения под платформу ЗАГРИБАЛКА

Заказчик: платформа ЗАГРИБАЛКА (consumer of Metalogos, pin v0.40.2).  
Исполнитель: команда Metalogos.  
Формат: приоритизированные пункты P0/P1/P2, каждый с мотивацией, API, семантикой безопасности, примерами (positive + negative), acceptance-тестами и влиянием на архитектуру потребителя.

---

## 0. Принцип приоритизации

**В язык попадает всё, что является поверхностью безопасности/политики доступа**, потому что только там гарантии (taint, clearance, compile-time отказы) распространяются автоматически и не могут быть обойдены сетевым контрактом.

**Снаружи (sidecar) остаётся только тяжёлое вычисление без policy-семантики:** медиа-транскод/сканирование, ML-serving, сборка тайлов/офлайн-паков, нормализация погоды.

Следствие для ЗАГРИБАЛКА: при принятии P0+P1 мы **удаляем sidecar'ы `data-service`, `crypto-service`, `realtime-gateway`** и оставляем лишь `media-service`, `ml-service`, `pack-builder`, `weather-ingest`. Матрица приватности из `docs/10-privacy-data-governance.md` становится проверяемым на компиляции кодом.

---

## 1. P0-1. PostgreSQL-драйвер с taint-семантикой (`std/db/pg`)

### Мотивация
ЗАГРИБАЛКА: system of record = Postgres+PostGIS (личные точки, exact-geometry, наблюдения, правила). Сейчас `db` builtin embedded, PostGIS недоступен → пришлось вводить `data-service`, что создаёт доверительную границу между политикой (Metalogos) и хранением.

### Пробел
Нет клиента Postgres; нет параметризованных запросов к внешней БД; нет маркировки строк БД метками конфиденциальности.

### Предлагаемое API
```
import std/db/pg

pg_connect(dsn: Secret) -> PgConn            // dsn из allowlisted env, метка secret
pg_query_one(conn, sql: SqlConst, params: List<Value>) -> Row
pg_query(conn, sql: SqlConst, params: List<Value>) -> List<Row>
pg_exec(conn, sql: SqlConst, params: List<Value>) -> ExecResult
pg_txn(conn, body: Pattern) -> T             // grant-контроль необратимых операций
```

### Семантика и безопасность
1. `sql` обязан быть **константой компиляции** (`SqlConst`). Конкатенация любых немеченых/входных строк в SQL → отказ `[SQL_DYNAMIC]` (расширить существующий класс на pg-вызовы).
2. Параметры `params` передаются только серверными placeholder'ами (`$1…`); клиентская подстановка запрещена.
3. Поля `Row` наследуют метку `db_private`; отдельные колонки могут декларироваться как `exact_geo`/`pii` схемой соединения (см. P0-3).
4. `dsn` имеет метку `secret`: отказ при попадании в `respond`/`log`/`http_post` (`[SECRET_LEAK]`, `[SECRET_EGRESS_NETWORK]`).
5. Необратимые операции (`DROP`, `TRUNCATE`, `DELETE` без WHERE) требуют owner-grant (`[IRREVERSIBLE_NO_GRANT]`).
6. PostGIS: геометрия передаётся как параметр/возврат в WKT/GeoJSON и маркируется `exact_geo`; пространственные функции (`ST_DWithin`, `ST_AsGeoJSON`) вызываются только через константный SQL + параметры.

### Примеры
Positive:
```mlog
import std/db/pg

pattern LoadSpot(conn: PgConn, id: String) -> String {
  let row = pg_query_one(conn,
    "SELECT name, privacy, ST_AsGeoJSON(geom) AS geo FROM spots WHERE id = $1",
    [id])
  // row.name : db_private -> cleared for respond after policy check
  // row.geo  : exact_geo  -> NOT cleared for respond
  return row.name
}
```
Negative (обязан валить `mlog check`):
```mlog
// examples/leak/n40_pg_concat.mlog
pattern Bad(conn: PgConn, q: String) -> String {
  let r = pg_query(conn, "SELECT * FROM spots WHERE name = '" + q + "'", [])
  return r[0]
}                                   // → [SQL_DYNAMIC]
```
```mlog
// examples/leak/n41_pg_dsn_respond.mlog
pattern Leak(conn: PgConn) -> String {
  return respond("200 OK", env("PG_DSN"))
}                                   // → [SECRET_LEAK]
```

### Acceptance
- Golden: `examples/p_pg_spot.mlog` (чтение имени без geom).
- Blocking negatives: `n40_pg_concat`, `n41_pg_dsn_respond`, `n42_pg_geom_respond` (exact_geo → respond), `n43_pg_drop_no_grant`.
- CI: 0 `UNCHECKED_RESULT` на `check --root` для multi-module программ с pg.

### Влияние
Удаляет sidecar `data-service`; PostGIS-запросы и permission-политика живут в одном контуре Metalogos.

---

## 1. P0-2. Криптография (`std/crypto`)

### Мотивация
Identity (argon2id), токены (HMAC), шифрование exact-geometry и медиа-метаданных at rest. Сейчас crypto отсутствует → sidecar `crypto-service` и сетевая граница для секретов.

### Предлагаемое API
```
import std/crypto

crypto_argon2_hash(pwd: Secret, params: String) -> SecretHash
crypto_argon2_verify(hash: SecretHash, pwd: Secret) -> Bool     // constant-time
crypto_hmac_sha256(key: Secret, msg: Value) -> Mac
crypto_random_bytes(n: Int) -> Bytes                             // CSPRNG
crypto_aes_gcm_encrypt(key: Secret, plain: ExactGeo|Pii|Media, aad: String) -> Ciphertext
crypto_aes_gcm_decrypt(key: Secret, ct: Ciphertext, aad: String) -> Plain(labeled)
crypto_const_eq(a: Value, b: Value) -> Bool
```

### Семантика и безопасность
1. `pwd`, `key` — метка `secret`; `SecretHash`, `Mac`, `Ciphertext` — отдельные метки с собственными clearance.
2. Plaintext-входы (`ExactGeo|Pii|Media`) после decrypt возвращаются **с исходной меткой**, а не как доверенные строки.
3. Отказы: `pwd`/`key`/plaintext в `respond`/`log`/`http_post` → `[SECRET_LEAK]`/`[PII_EGRESS_OUTPUT]`; `Ciphertext` разрешён в `db_write`.
4. Constant-time сравнение везде, где сравниваются MAC/хэши; небезопасные сравнения строк для секретов → отказ.
5. Параметры argon2 задаются строкой политики (`m=64M,t=3,p=4`); значения ниже порога → предупреждение аудита.

### Примеры
Positive:
```mlog
import std/crypto
import std/db/pg

pattern Register(conn: PgConn, pwd: Secret) -> String {
  let h = crypto_argon2_hash(pwd, "m=64M,t=3,p=4")
  let _ = pg_exec(conn, "INSERT INTO users(pw_hash) VALUES ($1)", [h])
  return "ok"                      // pwd и h не достигают respond
}

pattern StoreGeom(conn: PgConn, plain: ExactGeo) -> String {
  let key = env("SPOT_KMS_KEY")                       // secret, allowlisted
  let ct  = crypto_aes_gcm_encrypt(key, plain, "spot:v1")
  let _   = pg_exec(conn, "UPDATE spots SET geom_enc = $1 WHERE id = $2", [ct, id])
  return "stored"                  // ct cleared for db_write; plain — нет
}
```
Negative:
```mlog
// examples/leak/n44_argon2_pwd_respond.mlog
pattern Leak(pwd: Secret) -> String {
  return respond("200 OK", pwd)      // → [SECRET_LEAK]
}
```
```mlog
// examples/leak/n45_aes_plain_respond.mlog
pattern Leak(key: Secret, ct: Ciphertext) -> String {
  let plain = crypto_aes_gcm_decrypt(key, ct, "spot:v1")
  return respond("200 OK", plain)    // → [PII_EGRESS_OUTPUT] / [CLEARANCE exact_geo]
}
```

### Acceptance
- Golden: `examples/p_crypto_register.mlog`, `examples/p_crypto_geom.mlog`.
- Blocking negatives: `n44`, `n45`, `n46_hmac_key_respond`.
- Unit: constant-time compare, CSPRNG entropy, argon2 verify round-trip.

### Влияние
Удаляет sidecar `crypto-service`; шифрование at rest и identity целиком в Metalogos.

---

## 1. P0-3. Расширяемые метки конфиденциальности + матрица clearance

### Мотивация
Матрица приватности ЗАГРИБАЛКА (`exact | area | fuzzy | species_only | none`, медиа, PII, aggregate) сейчас выражается прикладным кодом. Elegance и безопасность требуют, чтобы она была **политикой языка**, проверяемой на компиляции для каждого sink.

### Пробел
Метки/пороги встроенные (secret/private/public); пользователь не может объявить доменные метки (`exact_geo`, `media`, `pii`, `aggregate`) и матрицу «какой sink какой clearance требует».

### Предлагаемый синтаксис политики
```mlog
// policy.mlog
label exact_geo
label media
label pii
label aggregate

sink respond     requires public            denies exact_geo, media, pii
sink ws_send     requires public|internal   denies exact_geo, pii
sink http_post   requires internal          denies exact_geo unless grant(owner_exact)
sink db_write    requires internal          allows exact_geo(encrypted), pii
sink log         requires public            denies secret, pii, exact_geo, media
sink exec        requires none              denies *
```
- `label X` объявляет доменную метку; значения получают её из источников (pg-колонки, decrypt, фото-метаданные) или явной аннотации.
- `sink S requires C denies L…` — матрица clearance; нарушение → отказ `[CLEARANCE] <label> -> <sink>`.
- `unless grant(...)` связывает с существующей механикой owner-grant (как `IRREVERSIBLE_NO_GRANT`).

### Примеры
Positive:
```mlog
pattern ShareFuzzy(resp: Sink, geo: ExactGeo) -> String {
  let fuzzy = fuzz_to_grid(geo, 1000)      // возвращает метку aggregate
  return respond("200 OK", fuzzy)          // aggregate cleared for respond
}
```
Negative:
```mlog
// examples/leak/n46_clearance_exact_respond.mlog
pattern Leak(geo: ExactGeo) -> String {
  return respond("200 OK", geo)            // → [CLEARANCE] exact_geo -> respond
}
```

### Acceptance
- Golden: `examples/p_policy_matrix.mlog` (fuzzy/aggregate проходят, exact нет).
- Blocking negatives: `n46_clearance_exact_respond`, `n47_clearance_media_log`, `n48_clearance_pii_ws`.
- Property-harness (см. P2-2) прогоняет всю матрицу метка×sink.

### Влияние
Матрица из `docs/10` становится кодом; permission-ревью сводится к чтению policy-файла и зелёному check.

---

## 2. P1-1. WebSocket в `serve`

### Мотивация
Чат, live-трекинг SOS, presence. Сейчас WS нет → sidecar `realtime-gateway` и граница авторизации сообщений.

### Предлагаемое API
```
on_ws_open(conn: WsConn) { … }
on_ws_message(conn: WsConn, msg: Value) { … }   // msg : untrusted
on_ws_close(conn: WsConn) { … }
ws_send(conn: WsConn, payload: Value)            // sink ws_send (матрица clearance)
ws_broadcast(room: String, payload: Value)       // sink ws_send; состав room решает приложение
```

### Семантика
1. Обработчики выполняются в serve-route контексте: `env` denied без allowlist, `exec` за флагом.
2. Входящие WS-сообщения маркированы `untrusted`; не могут достичь `exec`/`db_write`/`respond` без clearance и валидации.
3. `ws_send`/`ws_broadcast` — sink'и с матрицей clearance (P0-3): секрет/PII/exact_geo не уходят в сокет без grant/redact.
4. Backpressure и лимиты размера сообщения; переполнение → громкое `Degraded(t)`.

### Пример
```mlog
on_ws_message(conn, msg) {
  let ok = authorize_message(conn, msg)      // политика приложения в Metalogos
  if ok {
    ws_send(conn, redact(build_reply(msg), "pii"))
  }
}
```
Negative: `examples/leak/n49_ws_untrusted_exec.mlog` → `[UNTRUSTED_EXEC_DECISION]`.

### Влияние
Удаляет sidecar `realtime-gateway`.

---

## 2. P1-2. Телеметрия с авто-redact и метрики (`std/telemetry`)

### Мотивация
Наблюдаемость без риска утечек: логи/метрики SOS, permission, агрегатов. Сейчас логи легко уносят PII/exact_geo.

### API
```
import std/telemetry
log_info(msg: String, fields: Record)     // поля с метками secret/pii/exact_geo/media → отказ компиляции
metric_counter(name: String, n: Int)
metric_histogram(name: String, v: Float)
trace_span(name: String, body: Pattern) -> T
```
Семантика: `log_*` — sink `log` из матрицы; авто-redact только явный (`redact(...)`), неявный запрещён, чтобы не маскировать ошибки политики.

Negative: `examples/leak/n50_log_exact_geo.mlog` → `[CLEARANCE] exact_geo -> log`.

---

## 2. P1-3. Durable jobs (`std/jobs`)

### Мотивация
Надёжные фоновые операции: пересборка агрегата при opt-out/удалении, офлайн-sync merge, напоминания, калибровка. Нужны idempotency, retries, DLQ.

### API
```
job_enqueue(name: String, payload: Record, opts: { idempotency: String, retries: Int, dlq: Bool })
on_job(name: String, handler: Pattern)
job_retry_policy(name, backoff)
```
Семантика: payload маркируется по полям; handler выполняется в ограниченном контексте; необратимые эффекты внутри handler под owner-grant.

---

## 3. P2-1. Типизированная vision-классификация с safety-инвариантом

### Мотивация
AI-определитель грибов: top-k + обязательные двойники. Сейчас safety-политика прикладная; хочется инвариант языка.

### API
```
let cls = ai_vision_classify(photo: Media, passport: String) -> List<Classification>
// Classification { species_id, confidence, doubles: List<SpeciesId> }
```
Инвариант компиляции: любой `respond`/`ws_send`, построенный из `cls`, при `confidence < threshold` обязан включать `doubles` и статус `нужна проверка`; иначе отказ `[SAFETY_DOUBLES_REQUIRED]`.

---

## 3. P2-2. Property/fuzz-harness для матрицы clearance

### Мотивация
Property-tests permission из плана S1. Хочется_first-class harness.

### CLI
```
mlog test --property permission_matrix --labels exact_geo,media,pii,aggregate --sinks respond,ws_send,http_post,db_write,log
```
Генерирует комбинации метка×sink×grant и сверяет с матрицей; расхождение → красный прогон с контрпримером.

---

## 3. P2-3. HTTP-клиент: streaming, multipart, лимиты

### Мотивация
Вызов media-service/ml-service и внешних API с контрольруемыми телами и таймаутами; загрузки фото.

### API
```
http_post_stream(url, headers, body_stream, { timeout, max_bytes, redirect: deny })
http_multipart(url, fields, files, { … })
```
Семантика: private-IP/SSRF-отказ сохраняется; размеры и таймауты обязательны; egress-метки по матрице.

---

## 4. План тестов и гейтов (для всех пунктов)

- Новые blocking negatives в leak-suite: `n40…n50` (см. выше), каждый с `.error`-эталоном и прогоном на обоих бэкэндах (TW + VM).
- Golden positives: `p_pg_spot`, `p_crypto_register`, `p_crypto_geom`, `p_policy_matrix`, `p_ws_chat`, `p_jobs_aggregate`.
- CI-гейт неизменен по поверхности: `mlog check --root` = 0 findings / 0 `UNCHECKED_RESULT`; аудит = 0 `[ERROR]`.
- Polygon-мутации: мутация clearance-матрицы и pg-параметризации обязана валить соответствующий тест.

## 5. Совместимость и версионирование

- Все пункты — новые builtins/модули/синтаксис политики; **семантика существующих программ не меняется**.
- Версия: **0.41.0** (minor). Новые отказы не затрагивают ранее проходившие программы, кроме случаев, когда они реально нарушают новую политику (такие программы должны быть красными по замыслу).
- ADR: продолжить нумерацию (предл. ADR-01xx): pg-driver, crypto, policy-labels, serve-ws, telemetry, jobs, vision-invariant, property-harness, http-stream.
- Пин для ЗАГРИБАЛКА обновится на 0.41.0 с sha256 после релиза; миграция = замена sidecar'ов на builtins.

## 6. Разбивка на наряды (порядок реализации)

1. Наряд A: policy-labels + матрица clearance (фундамент для остальных меток).
2. Наряд B: `std/crypto` (identity/шифрование).
3. Наряд C: `std/db/pg` + PostGIS-семантика.
4. Наряд D: serve WebSocket.
5. Наряд E: telemetry + jobs.
6. Наряд F: vision-invariant + property-harness + http-stream.

Каждый наряд: спека → реализация → leak-negatives + golden → polygon → ADR → релиз-ноут.

## 7. Не-цели (осознанно не просим)

- Медиа-транскод/сканирование в языке.
- ML-serving/GPU в языке.
- Сборка тайлов/офлайн-паков в языке.
- ORM-абстракции поверх pg (достаточно константного SQL + параметров).
- Автоматический неявный redact в логах (только явный).
