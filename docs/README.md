# Документы проекта NaturePro / ЗАГРИБАЛКА

Порядок работы: **идея → функционал → архитектура → дизайн → план реализации → репо → агенты → платформа**.

## Текущий пакет
1. [00-prototype-audit.md](00-prototype-audit.md) — аудит старого UI-спайка.
2. [01-concept-v2.md](01-concept-v2.md) — обогащённая концепция.
3. [02-functional-map.md](02-functional-map.md) — функциональная карта и entitlements.
4. [03-architecture-outline.md](03-architecture-outline.md) — архитектурный контур.
5. [04-decision-log.md](04-decision-log.md) — журнал решений.
6. [05-concept-lock.md](05-concept-lock.md) — зафиксированные решения и рамка MVP.
7. [06-culinary-and-chat.md](06-culinary-and-chat.md) — кулинария, заготовка и полноценный чат с фото/видео.
8. [07-sos-forest-safety.md](07-sos-forest-safety.md) — SOS «я заблудился в лесу», варианты реализации, добровольцы, офлайн-маяк.
9. [08-survival-kit.md](08-survival-kit.md) — тревожный чемоданчик выживателя: STOP, тепло, вода, еда, звери, сигналы, батарея, почасовой цикл.
10. [09-personal-spots-map.md](09-personal-spots-map.md) — карта личных грибных мест: приватность, permission, офлайн, круги, агрегат.
11. [10-privacy-data-governance.md](10-privacy-data-governance.md) — default-deny приватность: доступ, оператор-агрегаты, закрытые медиа, аудит.
12. [11-naming-legal-check.md](11-naming-legal-check.md) — предварительный юридический скрининг имён, классы МКТУ, стратегия подачи.
13. [12-brand-identity.md](12-brand-identity.md) — бренд-платформа, лого-концепт, палитра, типографика, голос.
14. [13-tech-stack-and-integrations.md](13-tech-stack-and-integrations.md) — Metalogos-first стек, sidecar'ы, контракт с отделом fosved-acc, платежи BY, auth.
15. [14-implementation-plan.md](14-implementation-plan.md) — Implementation plan v1: срезы S0–S6, ворота, тест-стратегия, AI-бюджет.
16. [15-metalogos-tz.md](15-metalogos-tz.md) — ТЗ для Metalogos: pg/crypto/policy-labels/ws/telemetry/jobs/vision-invariant, примеры и тесты.
17. [16-metalogos-0.42.0-acceptance.md](16-metalogos-0.42.0-acceptance.md) — отчёт приёмки Metalogos v0.42.0: GREEN-WITH-FINDINGS, методология, гейты.
18. [17-metalogos-fix-handoff.md](17-metalogos-fix-handoff.md) — задание (наряд) для Metalogos: F1/F2 + O1–O3, процесс сдачи и re-acceptance.
19. [18-metalogos-0.43.0-reacceptance.md](18-metalogos-0.43.0-reacceptance.md) — re-acceptance v0.43.0: GREEN-WITH-FINDINGS, F2 закрыт, F1 остаётся, пин D-074.

## Бренд-ассеты
- `brand/mark.svg` — изолированный знак (геопин + гриб + водная дуга).
- `brand/logo-zagribalka.svg` — горизонтальный lockup.
- `brand/app-icon.svg` — иконка приложения.
- `brand/palette.svg` — палитра.

## Зафиксировано
- Бренд: **ЗАГРИБАЛКА** (мастер-знак; NaturePro — внутреннее кодовое имя, D-064).
- Клиент MVP: **веб + мобильная обёртка**.
- AI-определитель грибов: **полноценно в MVP**, но только с safety-контуром.
- Характер MVP: **Expert-first**.
- Кулинария и заготовка: **P0 в MVP**.
- Полноценный чат с фото/видео: **P0 в MVP**.
- SOS «я заблудился в лесу»: **P0**, добровольцы только opt-in.
- Тревожный чемоданчик выживателя: **P0**, бесплатно и offline-first.
- Карта личных грибных мест: **P0**, приватность по умолчанию и серверный permission.

## Статус
Сайт-прототип остановлен и не развивается как продакшен-код. Приёмки Metalogos v0.42.0 ([docs/16](16-metalogos-0.42.0-acceptance.md)) и v0.43.0 ([docs/18](18-metalogos-0.43.0-reacceptance.md)) пройдены; пин — 0.43.0 (D-074). Открытый возврат исполнителю: F1 (#19). Следующий шаг — **Platform/S0**: CI-гейты (#5), слой данных (#6), policy-as-code (#8), identity (#7), observability (#9), design-tokens (#10), контент-контракт (#11), ворота #12; параллельно #3/#4 закрывают этап agents.
