# services

Будущий модульный монолит с чёткими доменными границами (см. `docs/03`).

Планируемые домены:
- identity & consent
- country profile / i18n
- geo & places (PostGIS, permission-filtered)
- rules engine (версионируемые правила, юрисдикции)
- species knowledge (рыбы, грибы, двойники, provenance)
- observation & diary
- forecast engine (вода/почва/виды, калибровка)
- ai services (RAG, vision top-k, safety policy, модерация-assist)
- culinary & recipes / preservation safety
- chat & realtime / media processing
- incident & SOS / survival content
- billing & entitlements
- notifications
- admin & audit

Правило: сначала доменная целостность монолита; выделение сервисов только по реальной нагрузке/команде.
