# AGENTS.md — test_upk_sb

Общие правила, операционные правила, флоу-триггер и palace-контракт — в глобальном
слое (репо bjdanko5/agent-rule → ~/.pi/agent/AGENTS.md). Здесь — только специфика
проекта. Не дублировать общее.

## Проект (test_upk_sb)
- Тестовый проект: приём платежей СБП/УПК через API платёжного шлюза Сбербанк
  (тестовая среда ecomtest.sberbank.ru). Репозиторий: github.com/bjdanko5/test_upk_sb.
- Код для `sbp_mq` (интеграция СБ, последующие этапы): логирование — только
  собственной системой `sbp_mq` (`modules/logger_config.py`: `logger`,
  `log_error_with_context`), `print` не использовать; стиль — самодокументируемый
  код (Борис, 21.12.2026).

### Память — параметры проекта
- wing: `test_upk_sb`; комнаты: project, api, testing, structure, status, merchants
  (`project` — что за проект, пути, git, окружение; `api` — спецификация register.do /
  getOrderStatusExtended.do, поля, enums, sbpPayload; `testing` — тестовая среда СБП/ЦР,
  sandbox-pay.ru, ограничения; `structure` — структура кода и запуск; `status` — текущий
  статус и следующие шаги).
- контекст проекта: `FIND "проект API СБП УПК статус" IN test_upk_sb LIMIT 8` + `KG test_upk_sb`.
