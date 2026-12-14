# Архитектурный контур NaturePro v2

Это **контур**, не финальная техническая спецификация. Цель — зафиксировать домены, данные, безопасность и расширяемость до дизайна и репозитория.

## 1. Стиль архитектуры
Старт: **модульный монолит** с чёткими доменными границами.  
Эволюция: выделение сервисов только там, где есть реальная нагрузка/команда:
- geo/rules,
- forecast/ML,
- media/AI,
- community/moderation,
- billing.

Причина: MVP Беларусь нельзя строить как распределённую систему из 20 микросервисов. Сначала доменная целостность, потом масштаб.

## 2. Клиенты
- Web/PWA-first: планирование, справочники, дневник, сообщество.
- Mobile wrapper или нативные клиенты позже: камера, GPS, офлайн, push.
- Admin CMS: правила, виды, контент, модерация, источники.
- B2B/API позже.

## 3. Доменные сервисы/модули
| Домен | Ответственность |
|---|---|
| Identity & Consent | аккаунты, роли, согласия, GDPR-запросы |
| Country Profile | язык, сезоны, традиции, локальные источники |
| Geo & Places | водоёмы, леса, точки, слои, приватность |
| Rules Engine | версии правил, юрисдикции, запрос «можно ли?» |
| Species Knowledge | рыбы, грибы, двойники, инфографика, provenance |
| Observation & Diary | отчёты, фото, условия, качество данных |
| Forecast Engine | погода, вода, почва, модели, калибровка |
| AI Services | RAG, vision, наставник, модерация, аналитика |
| Community | лента, репутация, круги, жалобы |
| Education | статьи, курсы, тесты, видео |
| Culinary & Recipes | кулинарные профили видов, рецепты, техники, партии заготовки |
| Preservation & Safety | засолка, копчение, маринование, консервирование, пищевые риски |
| Chat & Realtime | личные/групповые/клубные чаты, сообщения, presence, unread |
| Incident & SOS | инциденты, доверенные контакты, маяк, добровольцы, штаб, эскалация |
| Survival Content | чемоданчик выживателя, survival packs по странам, карточки, мифы, чек-листы |
| Media Processing | фото/видео, EXIF strip, превью, транскодирование, сканирование |
| Billing & Entitlements | тарифы, платежи, права, чеки |
| Notifications | push/email, события, предпочтения |
| Admin & Audit | модерация, версии, аудит, model cards |

## 4. Данные
### Хранилища-кандидаты
- PostgreSQL + PostGIS: места, точки, правила, юрисдикции, рецепты, партии, комнаты, сообщения.
- Time-series/партиции: погода, наблюдения, метрики моделей.
- Object storage: фото, видео, оригиналы, превью, офлайн-пакеты.
- CDN: раздача медиа чата и рецептов.
- Queue/workers: транскодирование, EXIF strip, модерация, превью, напоминания заготовок.
- Realtime: WebSocket в `serve` Metalogos (`ws_path`, `on_ws_*`, `ws_send`/`ws_broadcast` под profile permit); presence, unread, доставка сообщений; авторизация каждого сообщения — в Metalogos.
- Search: виды, статьи, места, вопросы, рецепты, история чата.
- Cache/queue: Redis или аналог.
- Feature store / model registry: позже, когда моделей станет много.

### Принципы данных
- Каждый факт имеет `source_id`, `confidence`, `version`, `effective_from`, `reviewed_by`.
- Официальные данные отделены от пользовательских.
- Пользовательские координаты имеют `privacy_level`.
- Фото очищаются от EXIF по умолчанию.
- Тепловые карты строятся только на агрегатах с порогом анонимности.

## 5. Ключевые потоки
### Прогноз клёва
`weather ingest → water temp model → species activity model → rules check → explanation card → user feedback → calibration`.

### Грибной прогноз
`rain history → soil moisture proxy → forest type → species fruiting model → wave history → uncertainty → report feedback`.

### Определение гриба
`photo → EXIF strip → vision top-k → RAG species/doubles → safety policy → extra-photo request → expert queue if uncertain`.

### Проверка места
`point → jurisdiction → rules version → protected/spawning/radiation layers → allow/warn/deny → source citation`.

### Публикация точки
`user point → privacy default fuzzed → circle selection → moderation risk → publish aggregate/private → anti-scrape limits`.

### Кулинарный рецепт
`recipe draft → species cooking profile → technique risk check → safety policy → moderation → expert review if risky → publish → community feedback → versioning`.

### Партия заготовки
`batch → species/method validation → safety checklist → storage conditions → reminders → result feedback → personal analytics`.

### Медиа в чате
`upload → EXIF strip → file scan → thumbnail/transcode → moderation if public → realtime delivery → retention/lifecycle`.

### Экспертная проверка из чата
`message with photo → AI hypotheses → expert queue → verdict → linked observation/recipe → reputation update → safety alert if needed`.

### SOS-инцидент
`long-press SOS → GPS/last known point → incident created → emergency dialer + trusted contacts → SMS fallback if no data → offline beacon → opt-in volunteers if available → incident chat → status updates → found/false alarm → privacy cleanup`.

### Добровольческий отклик
`volunteer opt-in → radius/readiness → incident zone alert → accept → coordinator approval → exact coordinates → incident chat → audit log → close incident`.

### Чемоданчик выживателя
`SOS → survival pack (offline) → STOP screen → warmth/water/food/animals/signals → battery plan → hourly loop → offline journal → sync in network window → incident timeline for rescuers`.

### Почасовой цикл
`hourly local notification → position/battery/water/warmth/signal/condition/task → HourlyLogEntry → offline queue → network window sync → rescuer timeline`.

## 6. AI-контур
- RAG поверх курируемой базы знаний, а не «свободный интернет».
- Vision-модель только как гипотезы, не как вердикт.
- Safety policy до ответа пользователю.
- Лимиты, кэш, дешёвые модели для рутины.
- Model cards: версия, данные, метрики, ограничения, инциденты.
- Human-in-the-loop для грибов, права и модерации высокого риска.

## 7. Безопасность и приватность
- RBAC/ABAC: пользователь, модератор, эксперт, редактор, админ.
- Шифрование чувствительных полей и координат.
- Rate limits и анти-скрейпинг точек.
- Аудит действий редакторов и модераторов.
- GDPR: consent, export, delete, retention policy.
- Секреты только в vault/окружении, не в репо.
- Safety-алерты: опасные определения, массовые жалобы, ошибки правил.

## 8. Офлайн
- PWA service worker: справочники, правила, избранные точки, последние прогнозы.
- Офлайн-пакеты региона: тайлы, виды, правила, экстренные контакты.
- Очередь отчётов: создал без сети → синхронизировал → проверил конфликты.
- Явный статус данных: «кэш от такого-то времени».

## 9. Наблюдаемость и качество
- Логи, метрики, трассировка.
- Калибровка прогнозов и отчёты об ошибках.
- SLA обновления правил.
- Тесты: unit, contract, e2e, safety regression.
- CI/CD: линт, тесты, миграции, canary, rollback.
- Feature flags для стран, AI и тарифов.

## 10. Build vs buy
| Область | Решение |
|---|---|
| Карты | Buy/OPEN: OSM/тайлы/провайдер, не писать свой GIS |
| Погода | Buy/API + локальный официальный источник |
| Auth | Buy или стандартный провайдер, не писать с нуля |
| Billing | Локальный провайдер под юрисдикцию |
| AI | Buy модели + свой safety/RAG слой |
| Правила/виды/места | Build: это ядро ценности |
| Репутация/модерация | Build: доменная логика |
| Офлайн-пакеты | Build поверх купленных тайлов/данных |

## 11. Личные грибные места: приватность и тайлы

### Permission-модель
Сервер для каждого запроса сам выбирает представление точки: `exact | area | fuzzy | species_only | none`.
Клиент никогда не получает exact без права. Защита серверная, не клиентская.

### Хранение
- exact-geometry шифруется at rest;
- доступ к exact логируется;
- локально (офлайн) точки шифруются ключом устройства;
- экспорт только своих точек.

### Тайлы
- базовые тайлы общие (OSM/провайдер, офлайн-паки);
- персональный слой НЕ печётся в общие тайлы, приходит отдельным защищённым слоем под токен;
- агрегат-теплокарта строится серверно по k-anon сетке.

### Потоки
`create spot (GPS/photo/import/observation) → flags check (radiation/OOPT/private) → privacy private → offline queue → sync`.
`share to circle → grant level + rules + expiry → member sees permitted representation → view log → revoke`.
`navigate → offline routing + breadcrumb, exact stays local`.

## 12. Что НЕ делаем в MVP
- Маркетплейс.
- Полноценные соревнования.
- Собственный GIS-движок.
- 20 микросервисов.
- AI как единственный арбитр съедобности.
- Все страны сразу.
- Сложную блокчейн-репутацию.
