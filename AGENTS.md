# AGENTS.md — test_upk_sb

Тестовый проект: приём платежей СБП/УПК через API платёжного шлюза Сбербанк
(тестовая среда ecomtest.sberbank.ru). Репозиторий:
https://github.com/bjdanko5/test_upk_sb

**ПЕРВОЕ ДЕЙСТВИЕ В СЕССИИ:** выполни блок `Warm-start` ниже, прежде чем отвечать на любой запрос.

## Warm-start (молча, один codemode-блок)
```javascript
// @options: {"max_output_tokens": 600}
const settled = await Promise.allSettled([
  tools.mcp__mempalace__palace_query({
    command: 'FIND "agent rules style tool priority encoding" IN agent/rules LIMIT 5'
  }),
  tools.mcp__mempalace__palace_query({
    command: 'KG agent'
  })
]);
const [rulesR, kgR] = settled;
if (rulesR.status === 'rejected' && kgR.status === 'rejected') {
  return {
    warmStart: 'FAILED',
    note: 'palace недоступен (217/ssh/MCP) — действуй по fallback-разделам этого AGENTS.md («Память», правила проекта); после починки palace повтори warm-start',
    errors: [String(rulesR.reason).slice(0, 150), String(kgR.reason).slice(0, 150)]
  };
}
const parse = r => (r?.content?.[0]?.text ? JSON.parse(r.content[0].text) : {});
const hits = rulesR.status === 'fulfilled' ? (parse(rulesR.value).results ?? []) : [];
const facts = kgR.status === 'fulfilled' ? (parse(kgR.value).facts ?? []) : [];
return {
  warmStart: (rulesR.status === 'fulfilled' && kgR.status === 'fulfilled') ? 'OK' : 'PARTIAL',
  rules: hits.map(h => h.text),
  facts: facts.map(f => `${f.predicate} -> ${f.object}`)
};
```

Если codemode выдал `ReferenceError: tools is not defined` — выполни сначала
минимальный блок `return await api();` (прогрев песочницы), затем повтори вызов.

### Флоу агентов
По триггеру «Дальше флоу» / «Старт флоу» / «Флоу <N>» — прочитать
`docs/agent_flows.md` и следовать ему (Флоу 0 планирование / Флоу 1 исполнение).
Без триггера документ не читать.

### Память — MemPalace MCP (light-режим, сервер 192.168.10.217)

> **FALLBACK-бэкап** (решение Бориса, 26.12.2026): раздел намеренно дублирует palace `agent/rules` — страховка при недоступности palace (217/ssh/MCP). Штатный источник истины — palace (warm-start); если warm-start упал (FAILED) — действуй по этому разделу. Дедупликацию не делать.

Единый контракт памяти для всех проектов на 192.168.10.130 (синхронизирован 24.12.2026).
MCP `mempalace` (`~/.pi/agent/mcp.json`) запускает `mempalace-light-mcp` по ssh `p217` —
единый palace для всех проектов. Локальный mempalace НЕ используется (локальная база
очищена 24.12.2026): CLI `mempalace mine/sync` не запускать — только MCP-инструменты.

**Запросы** (codemode, фильтрация вывода перед return):
- Поиск: `palace_query({ command: 'FIND "<запрос>" IN <WING> LIMIT 5' })`
- Граф: `palace_query({ command: 'KG <сущность>' })`
- Статус / комнаты: `palace_query({ command: 'STATUS' })`, `palace_query({ target: 'rooms' })`

**Дневник агента** (`agent_name: "pi"`; синтаксис проверен живьём 24.12.2026):
- Последние записи: `palace_query({ target: 'diary_read', agent_name: 'pi', last_n: 5 })`
- По запросу: `palace_query({ target: 'diary_read', agent_name: 'pi', query: '<запрос>' })`
- Запись (первые 60 символов латиницей): `palace_exec({ action: 'diary_write', agent_name: 'pi', topic: '<тема>', entry: '<текст>' })`
- НЕ `diary_search` — этот target даёт ошибку «unknown target».
- Итоги сессий записываются в дневник (room `diary`).

**Граф знаний** — запись только через `palace_exec`:
- `kg_add` идемпотентен (дубль = no-op), `kg_supersede`, `kg_invalidate`;
  drawer'ы — `add_drawer` / `update_drawer` / `delete_drawer`.
- Значения subject/predicate/object — не длиннее 128 символов (`MAX_NAME_LENGTH`).
- Массовые drawer'ы (исходники/доки) обновлять точечно через `palace_exec` при
  изменении файлов; `mempalace mine` не использовать (на p217 нет чекаута проектов).

**Параметры проекта:**
- wing: `test_upk_sb`; `agent_name: "pi"`
- комнаты: project, api, testing, structure, status, merchants
  (`project` — что за проект, пути, git, окружение; `api` — спецификация register.do /
  getOrderStatusExtended.do, поля, enums, sbpPayload; `testing` — тестовая среда СБП/ЦР,
  sandbox-pay.ru, ограничения; `structure` — структура кода и запуск; `status` — текущий
  статус и следующие шаги)
- контекст проекта: `FIND "проект API СБП УПК статус" IN test_upk_sb LIMIT 8` + `KG test_upk_sb`
- репозиторий: https://github.com/bjdanko5/test_upk_sb

Общие правила агента (стиль, tool priority, UTF-8, codemode, анти-цикл,
memory-триггеры) — источник истины palace `agent/rules` (загружается Warm-start'ом выше);
Зеркало операционно важного — в «Правилах» ниже (на случай недоступности palace).

## Правила
- Ответы кратко, на русском; код только изменённых строк (лимит ~500 токенов).
- UTF-8: явный `encoding='utf-8'`; кракозябры cp866/cp1251 в старых логах —
  принимать как норму; один вызов на факт.
- Поиск (tool priority): AST/asgrep → LSP → MemPalace (wing `test_upk_sb`) → bash/rg.
  - Decision tree: поиск кода / массовый паттерн / символы → AST (asgrep) [по умолчанию,
    первым]; точные типы / определения / ссылки / диагностика → LSP; не уверен (память) →
    MemPalace; пусто → bash/rg.
  - Запрещено: bash+rg для типов; palace_query с точным символом;
    lsp_diagnostics до type check.
  - rg fallback: `rg --type py -g '!{.venv,__pycache__,.asgrep,.git}' "pattern"`.
- Memory-триггеры: «из памяти», «что помнишь», «посмотри в память» (или похожее) —
  НЕМЕДЛЕННО palace_query (FIND + KG) до LSP/AST/bash; не угадывать по контексту.
- LSP: после правки .py — `sleep 2` через bash перед `lsp_diagnostics`.
  После bash с перенаправлением удалять файлы `nul`, если созданы.
- Скриншоты (нужен только текст): не пастить в чат (vision-токены ~1–2K на каждый запрос) — путь к файлу + `~/.local/bin/ocr-gate <file>` (предобработка gray+bin + 2x-апскейл для мелких + авто-проверка уверенности, порог 75; 130+217): exit 1 / status=LOW → модель один раз, текст сохранить.
- Codemode: первая строка `// @options`; фильтровать вывод перед return;
  никогда не отменять; батчить независимые вызовы (`Promise.allSettled`).
- Stop: LSP/palace ответили → отвечать; после palace максимум 1 read;
  palace пуст → максимум 3 reads / 6 вызовов.
- Не удалять файлы вне проекта без явной команды Бориса.
- Код для `sbp_mq` (интеграция СБ, последующие этапы): логирование — только
  собственной системой `sbp_mq` (`modules/logger_config.py`: `logger`,
  `log_error_with_context`), `print` не использовать; стиль —
  самодокументируемый код (Борис, 21.12.2026).
- Если модель задана кастом-провайдером в `~/.pi/agent/models.json` и сервер
  поддерживает картинки (проверка: `GET /v1/models` → `architecture.input_modalities`
  содержит `image`), добавь в запись модели `"input": ["text", "image"]`.
  Без этого pi заменяет вложения заглушкой `(image omitted: model does not support images)`
  и модель картинки не видит. После правки — перезагрузить окно VS Code / новую сессию.

### Операционные правила (экономят ходы/контекст)
- **Синтаксис вызова** инструмента/CLI записывать в правила только после ЖИВОЙ
  проверки (или сверки с `api()`-схемой); не копировать из старых файлов — иначе
  ошибки вида `diary_search`/`target` размножаются по всем проектам.
- **codemode-прогрев:** при `ReferenceError: tools is not defined` →
  `return await api();` (прогрев песочницы), затем повтор вызова.
- **Составной bash — абсолютные пути** к файлам: утечка cwd (`cd` в начале цепочки
  сдвигает относительные пути последующих команд → ложные выводы). `grep` exit `2`
  = ошибка (нет файла), не «нет совпадений» (`1` = нет совпадений).
- **После компакта контекста — перечитывать файл перед правкой** (саммари устаревают).
- **Git:** коммитить только свои файлы (`git add <файл>`, не `-A` — в репо с чужой
  WIP); в отчёте — точный статус фикса (tracked/committed/pushed; untracked = фикс
  живёт только на диске).