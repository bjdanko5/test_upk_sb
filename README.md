# test_upk_sb

Тестовый проект: приём платежей **СБП / УПК (универсальная платёжная ссылка)**
через API платёжного шлюза Сбербанк (тестовая среда).

Документация: <https://ecomtest.sberbank.ru/doc>
(OpenAPI-спецификация: <https://ecomtest.sberbank.ru/yaml/ecom.yaml>)

Итоговый поток для СБ (Сбербанк) — интеграция с `sbp_mq` и 1С:
[docs/sberbank_flow.md](docs/sberbank_flow.md).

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
.venv/bin/python main.py --payment-json payment.json  # платёжные данные ЖКУ
```

Вывод: `orderId`, QR-ссылка и файл `qr_<id>.png`.

## Платёжные данные (--payment-json)

JSON-файл в формате интеграции платёжных данных (как для другого банка):

```json
{
  "requestId": "1081135",
  "retailer": "IVC_47346042",
  "amount": 1900,
  "qrTtl": 129600,
  "persAcctIvc": "853000000008168",
  "persAcctGis": "000000000000000000",
  "period": "112026",
  "paymentPurpose": "112026;853000000008168",
  "payerAddress": "347895, Ростовская обл., ...",
  "serviceCode": "52210230",
  "redirectUrl": "https://rostov-zkh.ru/..."
}
```

Маппинг в API ПШ `register.do`:

| Поле JSON          | Параметр ПШ                                                        |
|--------------------|--------------------------------------------------------------------|
| `amount`           | `amount` (копейки; приоритет у `--amount`)                         |
| `qrTtl` (мин)         | `sessionTimeoutSecs` — срок жизни заказа в секундах (×60; для СБП ≤ 90 дней) |
| `redirectUrl`      | `returnUrl`                                                        |
| `paymentPurpose`   | `description`                                                      |
| `retailer` (точка продаж)                | `merchantLogin` — 1С передаёт логин дочернего мерчанта СБ (`IVC_...`) напрямую; авторизация — под родительским `userName`/паролем (таблица мерчантов: MemPalace room `merchants`) |
| остальные ключи    | `jsonParams` — возвращаются в `merchantOrderParams` статуса заказа  |

## Конфигурация (.env)

| Переменная                 | Назначение                                        |
|----------------------------|---------------------------------------------------|
| `SB_USERNAME` / `SB_PASSWORD` | учётные данные мерчанта                        |
| `SB_MERCHANT_LOGIN`    | логин **дочернего** мерчанта СБ по умолчанию (для стенда) → `merchantLogin`; в бою выбирается по точке продаж (`retailer`); пусто — не передаётся |
| `SB_BASE_URL`              | шлюз: тест `https://ecomtest.sberbank.ru`, боевая среда `https://epay.sberbank.ru` |
| `SB_AMOUNT`                | сумма в копейках (по умолчанию 19900 = 199 ₽)     |
| `SB_RETURN_URL`            | адрес возврата после оплаты                       |
| `SB_PAYMENT_SERVICE_IDS`   | `PS0000000001` — СБП, `PS0000000002` — ЦР; пусто — все доступные |
| `SB_CA_BUNDLE`             | CA-бандл для TLS (по умолчанию `certs/russian_trusted_root_ca.pem` — корень УЦ Минцифры, которым подписан сертификат ПШ) |