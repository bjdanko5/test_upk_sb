# test_upk_sb

Тестовый проект: приём платежей **СБП / УПК (универсальная платёжная ссылка)**
через API платёжного шлюза Сбербанк (тестовая среда).

Документация: <https://ecomtest.sberbank.ru/doc>
(OpenAPI-спецификация: <https://ecomtest.sberbank.ru/yaml/ecom.yaml>)

## Сценарий

1. `POST /ecomm/gw/partner/api/v1/register.do` с блоком
   `jsonParams: {"qrType": "DYNAMIC_QR_SBP", "sbp.scenario": "C2B"}`.
2. В ответе — `orderId` и `externalParams.sbpPayload`: универсальная
   платёжная ссылка НСПК вида `https://qr.nspk.ru/...`.
3. Из ссылки формируется QR-код (PNG) — его можно показать покупателю
   или встроить в виджет НСПК `https://widget.cbrpay.ru/v1`.
4. Тестовая оплата выполняется на <https://sandbox-pay.ru/> по `orderId`.
5. Статус заказа проверяется `getOrderStatusExtended.do` (флаг `--poll`).

Особенности тестовой среды СБП/ЦР — одностадийный сценарий;
подробности в разделе «Оплата с помощью Универсальной Платежной Ссылки
и Цифрового Рубля» документации.

## Установка

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env   # заполнить SB_USERNAME / SB_PASSWORD
```

## Запуск

```bash
.venv/bin/python main.py                 # сумма из .env (SB_AMOUNT)
.venv/bin/python main.py --amount 50000  # 500.00 ₽
.venv/bin/python main.py --no-qr         # только ссылка
.venv/bin/python main.py --poll 15       # опрос статуса заказа
```

Вывод: `orderId`, QR-ссылка и файл `qr_<id>.png`.

## Конфигурация (.env)

| Переменная                 | Назначение                                        |
|----------------------------|---------------------------------------------------|
| `SB_USERNAME` / `SB_PASSWORD` | учётные данные тестовой среды                  |
| `SB_BASE_URL`              | шлюз (по умолчанию `https://ecomtest.sberbank.ru`) |
| `SB_AMOUNT`                | сумма в копейках (по умолчанию 19900 = 199 ₽)     |
| `SB_RETURN_URL`            | адрес возврата после оплаты                       |
| `SB_PAYMENT_SERVICE_IDS`   | `PS0000000001` — СБП, `PS0000000002` — ЦР; пусто — все доступные |