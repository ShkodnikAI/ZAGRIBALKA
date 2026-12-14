# Технический стек, Metalogos-first и интеграции

Статус: **зафиксированные решения + контур интеграций**, база для Implementation plan v1.  
Связано: [03-architecture-outline.md](03-architecture-outline.md), [10-privacy-data-governance.md](10-privacy-data-governance.md), [04-decision-log.md](04-decision-log.md).

---

## 1. Зафиксированные решения (владельцем)

| ID | Решение | Выбор владельца |
|---|---|---|
| D-059 | Язык платформы | **Максимально Metalogos** для серверной доменной логики |
| D-060 | Аутентификация | Собственный identity-сервис (рекомендация принята) |
| D-061 | Источники данных | Смешанно по доменам (рекомендация принята) |
| D-062 | Платежи BY | Исследование → bePaid основным; старт free-first, биллинг P1 |
| D-063 | Редактура/экспертиза/юр-research | **Отдел fosved-acc** (действующая система на Metalogos) |
| D-064 | Бренд | **Только ЗАГРИБАЛКА**; NaturePro полностью выведен; суб-бренды отложены |

---

## 2. Почему Metalogos подходит именно этому продукту

Metalogos — security-by-design язык: SQL-инъекции, XSS и утечки секретов являются **ошибками компиляции**, есть статический аудит, tree-walking interpreter и bytecode VM, builtins `serve`/`kv`/`cron`, версионные релизы и дисциплина ADR/нарядов (видно по истории репозитория и по тому, как на нём построен fosved-acc).

Для продукта, чьё ядро — **default-deny приватность, safety-policy грибов/рецептов, версионируемые правила и SOS** — язык, где целый класс уязвимостей исключён на уровне компилятора, является не экзотикой, а стратегическим преимуществом. Он также даёт единый язык для платформы и для отдела fosved-acc, который уже эксплуатрует production-нагрузку на Metalogos.

---

## 3. Архитектура «Metalogos-first + тонкие доверенные sidecar'ы»

### 3.1 На Metalogos (.mlog) — вся доменная политика и состояние
- identity & consent (пароли, сессии, scope-токены, 2FA);
- rules engine (версии правил, юрисдикции, «можно ли здесь сейчас»);
- permission/privacy policy (серверный permission на exact/media; матрица default-deny);
- species knowledge (рыбы, грибы, двойники, provenance);
- observation & diary;
- culinary & preservation safety policy;
- incident & SOS state machine + survival content delivery;
- entitlements & billing orchestration (provider-agnostic);
- notifications orchestration;
- admin & audit;
- orchestration агрегат-пайплайна (карты грибниц) — политика и k-anon пороги.

Принцип: **решение о праве доступа всегда принимается в Metalogos**, никогда не делегируется sidecar'у или клиенту.

### 3.2 Клиент — TypeScript/React
- `apps/web`: PWA (React + TS), дизайн-токены из `packages/`.
- `apps/mobile`: Capacitor-обёртка поверх web (камера, GPS, push, SMS-fallback, офлайн-очередь).
- Клиент не содержит приватной логики permission; только рендер разрешённого сервером представления.

### 3.3 Доверенные sidecar'ы (не-Metalogos, минимальные, аудируемые)
Постоянные sidecar'ы — только тяжёлые вычисления без policy-семантики (минимальные, аудируемые):

- `media-service`: приём загрузок, EXIF strip, сканирование, превью, транскодирование, object storage.
- `ml-service`: vision top-k (определитель), RAG-инференс; возвращает гипотезы, не вердикты.
- `pack-builder`: сборка векторных тайлов и офлайн-паков (тяжёлое вычисление без policy-семантики).
- `weather-ingest`: официальный источник + коммерческий fallback, нормализация.

PostGIS-запросы, fuzzing и k-anon агрегация — в Metalogos (`std/db/pg` + policy-метки); решение о праве доступа всегда принимается в Metalogos.

Каждый sidecar: узкий HTTP-контракт, egress-политика, аудит, отдельные тесты, возможность заменить без изменения доменной логики.

> **Исполнено (D-073):** sidecar'ы `data-service`, `crypto-service`, `realtime-gateway` **удалены** по приёмке Metalogos **v0.42.0** (ТЗ [15](15-metalogos-tz.md): P0-1 pg → №1034/ADR-0225, P0-2 crypto → №1033/ADR-0226, P1-1 WS → №1035/ADR-0227; отчёт [16](16-metalogos-0.42.0-acceptance.md)). Поверхности безопасности живут в языке под compile-time гарантиями. Постоянные sidecar'ы: `media-service`, `ml-service`, `pack-builder`, `weather-ingest`.

### 3.4 Хранилища
- Postgres + PostGIS — напрямую `std/db/pg` (№1034, ADR-0225): константный SQL + серверные $n-параметры, метки колонок; приёмка [16](16-metalogos-0.42.0-acceptance.md).
- Object storage — через `media-service`.
- Metalogos `kv` — сессии, флаги, очереди-маркеры.
- Search — sidecar на этапе P1.

---

## 4. Supply-chain и дисциплина качества (перенимаем у fosved-acc)

- Пин версии Metalogos (`MLOG_VERSION` + sha256) в CI и README; сверка бинарей.
- Статический аудит Metalogos как **обязательный CI-гейт**: ноль `UNCHECKED_RESULT`, ноль `[ERROR]` аудита на merge.
- Дисциплина ADR + нарядов для изменений безопасности/приватности.
- Полигон-фикстуры (mutation-тесты) для permission, safety-policy, правил — по образцу `tests/polygon` в fosved-acc.
- Политика окна обновлений Metalogos: плановые апгрейды, регрессия, rollback.

---

## 5. Контракт с отделом fosved-acc (редактура, экспертиза, юр-research)

Отдел fosved-acc берёт на себя функции, которые раньше планировались как найм редакторов:

- **Правовой research**: мониторинг и вычитка правил рыболовства/ООПТ/радиации через pravo.by/tega.plus → версионные пакеты правил с источником и датой.
- **Микологическая/ихтиологическая редактура**: карточки видов, двойники, сезоны, provenance.
- **Кулинарная safety-редактура**: техники, рискованные рецепты, блоки «НЕ делать».
- **Survival-контент**: чемоданчик выживателя, мифы, региональные карточки зверей.
- **Sign-off**: каждый контент-пакет выходит с записью одобрения (наряд/ADR), для права и safety — с подтверждением владельца.

Интерфейс платформа ↔ отдел:
- версионный контент-пакет (схема: сущность, поля, provenance, источник, дата, подписант);
- очередь ревью с SLA;
- журнал sign-off, доступный админке и аудиту;
- откат пакета при ошибке.

Human-in-the-loop сохраняется там, где закон/безопасность требуют человека: финальное одобрение правовых и safety-пакетов владельцем.

---

## 6. Аутентификация (собственный identity)

- Postgres-таблица пользователей; пароли argon2id (или эквивалент из crypto-набора Metalogos; **open verification**).
- Сессии привязаны к устройству; короткоживущие токены + refresh.
- Scope-токены: `exact`, `media`, `export`, `aggregate-consent`, `chat`.
- 2FA TOTP; обязательна для staff/модераторов/экспертов.
- Без impersonation; break-glass с двойным одобрением и уведомлением владельца.
- Аномалии входа → уведомление.

---

## 7. Платежи: исследование и рекомендация

### Ландшафт BY
- Международные провайдеры (Stripe и т.п.) для BY-мерчанта фактически недоступны из-за санкционных ограничений на платёжные услуги — см. разъяснения EU по Reg 833/2014 [4](https://globalsanctions.com/2026/03/eu-issues-faq-guidance-on-provision-of-payment-services-under-reg-833/).
- Локальные провайдеры:
  - **bePaid**: карты Visa/MasterCard/БЕЛКАРТ, Apple Pay, ЕРИП; интернет-эквайринг ~3%, ЕРИП ~1% [1](https://bepaid.by/);
  - **WebPay**: аккредитован в т.ч. под high-risk сегменты [2](https://webpay.by/);
  - сравнение тарифов bePaid ~2.4–2.9% карты / 0.5–1.0% ЕРИП, WebPay аналогично [4](http://tophosting.by/articles/onlajn-oplata-internet-magazin-belarus-bepaid-webpay-erip).

### Рекомендация
1. **MVP стартует free-first**: биллинг не блокирует релиз.
2. Биллинг в P1: **bePaid основным** (карты + ЕРИП + Apple/Google Pay), **WebPay резервным**, ЕРИП для разовых платежей.
3. При подключении уточнить: рекуррентные/подписочные платежи, фискальные чеки по праву BY, возвраты, холдирование.
4. Billing-интерфейс в Metalogos — provider-agnostic, чтобы сменить провайдера без переписывания entitlements.
5. Международный провайдер добавляется только на этапе европейского расширения (круг 3–4), отдельным контуром.

---

## 8. Риски Metalogos-first и митигации

| Риск | Митигация |
|---|---|
| Молодая экосистема, мало библиотек | Тонкие sidecar'ы для geo/media/ML/realtime; клиент на TS не блокируется |
| Нет драйвера PostGIS/WS/crypto из коробки | Open verification до плана; если нет — sidecar; не пишем драйверы сами на старте |
| Найм/компетенции | Единый язык с отделом fosved-acc; документация и полигоны; онбординг через наряды |
| Производительность VM под нагрузкой | Бенчи из репо Metalogos как база; горячие пути выносим в sidecar'ы; кэш |
- Зависимость от одного языка | Пины + регрессия + возможность заменить sidecar; доменная логика изолирована контрактами |

---

## 9. Open verification — РЕЗУЛЬТАТЫ (v0.40.2; исторический срез)

| Вопрос | Результат | Следствие |
|---|---|---|
| sql/Postgres-драйвер | Есть `db` builtin с SQL, но **embedded**; Postgres/PostGIS не подтверждены | System of record = Postgres+PostGIS через sidecar `data-service`; Metalogos держит политику и оркестрацию |
| WebSocket в `serve` | Не подтверждён | sidecar `realtime-gateway` для чата; авторизация каждого сообщения в Metalogos |
| Crypto (argon2id) | Не подтверждён | sidecar `crypto-service` (Rust, argon2); Metalogos не логирует хеши |
| HTTP-egress | Есть `http_get/http_post` с taint + отказы `SECRET_EGRESS_NETWORK`, private-url | Вызовы sidecar'ов и внешних API под egress-политикой; allowlist через serve-env |
| Релевантные builtins | `serve`, `kv`, `cron`, `db`, `http`, `respond`, `redact`, AI-конструкты (LLM/memory/learn, model passport), std string/math/collections | Достаточны для доменной логики, напоминаний, очередей, AI-оркестрации |
| Стабильный релиз + sha256 | **v0.40.2**, commit `952eb93`; binary sha256 `f828a286589b9db525b470478e9a1d42a0f4411b588a09277161d6147c45a688`; SHA256SUMS `a22ab54748c907638a83e356ec1d0063338625e3a7dcc615bc21f5765ff7e6e6` | Пин в CI и README |

> **Обновление (2026-12-14, D-073):** пробелы закрыты релизами 0.41.0/0.42.0 (ZG-1…12): Postgres/PostGIS — `std/db/pg`, WebSocket — `serve`, crypto — `std/crypto`, метки+матрица clearance — policy-код. Актуальный пин **v0.42.0** ([infra/metalogos-pin.json](../infra/metalogos-pin.json)), приёмка — [16](16-metalogos-0.42.0-acceptance.md). Строки выше — исторический срез verification v0.40.2.

Гарантии, на которые опираемся: `SECRET_LEAK`, `SECRET_EGRESS_NETWORK`, `SQL_DYNAMIC`, `HTML_INJECTION`, `IRREVERSIBLE_NO_GRANT`, `UNTRUSTED_EXEC_DECISION`; меж-паттерн taint-граница закрыта (№950+); serve-контекст denied-by-default для `env`/`exec`. С 0.41.0/0.42.0 добавлены: `CLEARANCE`/`USER_CLEARANCE` (матрица меток), `PG_SCHEMA_LABEL`, `SAFETY_DOUBLES_REQUIRED`, `WS_UPGRADE_FORBIDDEN`/`WS_ROOM_REQUIRED`, `GRANT_REQUIRED`, `ARGON2_WEAK` (аудит), `JOB_ACK_STALE`, `HTTP_LIMITS_REQUIRED`, `MPART_*`.

---

## 10. Следствие для структуры репозитория

- `services/` → доменные модули `.mlog` + пин Metalogos + CI-гейт аудита.
- `services/sidecars/` → geo, media, ml, weather-ingest, realtime-gateway.
- `apps/web`, `apps/mobile` → TS/React + Capacitor.
- `packages/` → design-tokens, shared TS types, i18n.
- `infra/` → CI/CD, пины, observability, секреты.
- Контент-пакеты от fosved-acc → `services/content/` (версионные, подписанные).
