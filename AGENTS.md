# AGENTS.md — test_upk_sb

Тестовый проект: приём платежей СБП/УПК через API платёжного шлюза Сбербанк
(тестовая среда ecomtest.sberbank.ru). Репозиторий:
https://github.com/bjdanko5/test_upk_sb

**ПЕРВОЕ ДЕЙСТВИЕ В СЕССИИ:** выполни warm-start из MemPalace (wing `test_upk_sb`),
молча, одним codemode-блоком:

```javascript
// @options: {"max_output_tokens": 800}
const sleep = (ms) => new Promise((res) => setTimeout(res, ms));
async function q(args) {
  try {
    return await tools.mcp__mempalace__palace_query(args);
  } catch (e) {
    const m = String((e && e.message) || e);
    if (!/does not exist|not connected|disconnected/i.test(m)) throw e;
    await sleep(15000); // сервер ещё стартует — один повтор
    return await tools.mcp__mempalace__palace_query(args);
  }
}
const r = await q({
  command: 'FIND "проект API СБП УПК статус" IN test_upk_sb LIMIT 8'
});
const kg = await q({ command: 'KG test_upk_sb' });
return r?.content?.[0]?.text;
```

Если codemode выдал `ReferenceError: tools is not defined` — выполни сначала
минимальный блок `return await api();` (прогрев песочницы), затем повтори вызов.

Память проекта (wing `test_upk_sb`, комнаты):
- `project` — что за проект, пути, git, окружение
- `api` — спецификация register.do / getOrderStatusExtended.do, поля, enums, sbpPayload
- `testing` — тестовая среда СБП/ЦР, sandbox-pay.ru, ограничения
- `structure` — структура кода и запуск
- `status` — текущий статус и следующие шаги

Общие правила агента (стиль, tool priority, UTF-8, codemode, анти-цикл,
memory-триггеры) — источник истины palace `agent/rules`; при необходимости
загрузить тем же warm-start-хелпером `q`:
`FIND "agent rules style tool priority encoding" IN agent/rules LIMIT 5` и `KG agent`.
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
- Дневник агента: `palace_exec` c `action: "diary_write"`, `agent_name: "pi"`
  (wing `test_upk_sb`); чтение — `palace_query` c `target: "diary_read"`.
- LSP: после правки .py — `sleep 2` через bash перед `lsp_diagnostics`.
  После bash с перенаправлением удалять файлы `nul`, если созданы.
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