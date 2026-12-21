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

Память проекта (wing `test_upk_sb`, комнаты):
- `project` — что за проект, пути, git, окружение
- `api` — спецификация register.do / getOrderStatusExtended.do, поля, enums, sbpPayload
- `testing` — тестовая среда СБП/ЦР, sandbox-pay.ru, ограничения
- `structure` — структура кода и запуск
- `status` — текущий статус и следующие шаги

## Правила
- Ответы кратко, на русском.
- UTF-8: явный `encoding='utf-8'`.
- Поиск: palace (wing `test_upk_sb`) → LSP/AST → bash/rg.
- Дневник агента: `palace_exec` c `target: "diary_write"`, `agent_name: "pi"`
  ( wing `test_upk_sb` ).
- Не удалять файлы вне проекта без явной команды Бориса.
- Если модель задана кастом-провайдером в `~/.pi/agent/models.json` и сервер
  поддерживает картинки (проверка: `GET /v1/models` → `architecture.input_modalities`
  содержит `image`), добавь в запись модели `"input": ["text", "image"]`.
  Без этого pi заменяет вложения заглушкой `(image omitted: model does not support images)`
  и модель картинки не видит. После правки — перезагрузить окно VS Code / новую сессию.