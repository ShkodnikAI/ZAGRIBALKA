# infra

Будущая инфраструктура и CI/CD:
- контейнеризация и оркестрация сервисов;
- базы: PostgreSQL+PostGIS, object storage, search, cache/queue;
- CDN и офлайн-паки;
- CI/CD: линт, тесты, миграции, canary, rollback;
- observability: логи, метрики, трассировка, safety-алерты;
- секреты: vault/CI-secrets, никаких ключей в репозитории.

Пин Metalogos: [`metalogos-pin.json`](metalogos-pin.json) — **v0.42.0**, sha256, приёмка [docs/16](../docs/16-metalogos-0.42.0-acceptance.md) (GREEN-WITH-FINDINGS).
CI/CD и гейты стартуют на S0 (наряд #5): check --root / leak suite / аудит / property-harness / sha256-сверка пина.
