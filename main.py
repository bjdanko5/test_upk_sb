#!/usr/bin/env python3
"""Регистрация платежа СБП/УПК и получение QR-ссылки (тестовая среда Сбербанк).

Примеры:
    python main.py                          # зарегистрировать заказ, вывести ссылку и QR
    python main.py --amount 50000           # сумма в копейках
    python main.py --no-qr                  # только ссылка, без картинки QR
    python main.py --poll 30                # опрос статуса заказа каждые 30 c (для теста)
    python main.py --callback-reset         # очистить накопленный список callback_sb (новый пакет)
    python main.py --send-callback          # отправить накопленный пакет в 1С (SOAP ProcessPayload)
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import uuid
from pathlib import Path

import qrcode

from sber_qr import soap_client
from sber_qr.client import SberClient, SberGatewayError
from sber_qr.config import Settings


CALLBACK_PAYLOAD_PATH = Path("callback_sb_payload.json")


def build_callback_sb_item(
    request_id: str,
    order_id: str | None,
    qr_link: str | None,
    error_message: str | None,
) -> dict:
    """Один результат вызова register.do в структуре вызова callback_sb (sbp_mq).

    Формат элемента — PayloadItem (routes/callback_sb.py, models/schemas.py):
    requestId (обяз.), qrPayload, errorMessage; обогащён orderId — для записи
    в регистр «СбпЗапрос» в 1С (docs/sberbank_flow.md, шаг 4). При
    errorMessage != null sbp_mq дёргает SOAP ProcessPayload в 1С.
    """
    return {
        "requestId": request_id,
        "qrPayload": qr_link,
        "errorMessage": error_message,
        "orderId": order_id,
    }


def append_callback_payload(
    item: dict, out_path: Path = CALLBACK_PAYLOAD_PATH
) -> int:
    """Накапливает результат в списке под пакетный вызов callback_sb.

    Файл — JSON-список PayloadItem[] (тело POST /callback_sb, ≤10 000):
    результаты копятся до обработки всего пакета, затем список уходит как
    тело пакетного вызова. Пакет = файл задания, обрабатываемый worker'ом
    (sbp_mq): в каждый файл сейчас пишется до 100 записей, может быть меньше
    (Борис, 21.12.2026). Элемент с тем же requestId заменяется на месте
    (повторная регистрация/ретрай). Возвращает размер списка после записи.
    """
    items: list[dict] = []
    if out_path.exists():
        try:
            loaded = json.loads(out_path.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                items = [x for x in loaded if isinstance(x, dict)]
            else:
                print(f"{out_path}: ожидался JSON-список — начинаю новый",
                      file=sys.stderr)
        except (OSError, json.JSONDecodeError) as exc:
            print(f"Не удалось прочитать {out_path}: {exc} — начинаю новый список",
                  file=sys.stderr)
    for i, existing in enumerate(items):
        if existing.get("requestId") == item["requestId"]:
            items[i] = item
            break
    else:
        items.append(item)
    with out_path.open("w", encoding="utf-8") as fh:
        json.dump(items, fh, ensure_ascii=False, indent=2)
    return len(items)


def make_qr_image(link: str, out_path: Path) -> Path:
    qr = qrcode.QRCode(border=2, box_size=8)
    qr.add_data(link)
    qr.make(fit=True)
    with out_path.open("wb") as fh:
        qr.make_image(fill_color="black", back_color="white").save(fh)
    return out_path


def build_soap_payload(items: list[dict]) -> str:
    """PayloadItem[] → JSON-строка для SOAP ProcessPayload(Payload) в 1С.

    Ключи приводятся к ожиданию 1С (ProcessPayload, код Бориса 24.12.2026):
    orderID проверяется через Стр.Свойство("orderID") — в файле пакета ключ
    называется orderId, поэтому переименовываем; qrPayload читается как
    Стр.qrpayload; requestId обязан быть числом (Число(Стр.requestId)),
    иначе 1С отклоняет элемент. Поле jobId в тестовом пакете не должно быть:
    для 1С это сигнал остановки задания печати (ранний возврат).
    """
    soap_items: list[dict] = []
    for item in items:
        entry: dict = {
            "requestId": item.get("requestId"),
            "qrPayload": item.get("qrPayload"),
            "errorMessage": item.get("errorMessage"),
        }
        if item.get("orderId"):
            entry["orderID"] = item["orderId"]
        soap_items.append(entry)
    return json.dumps(soap_items, ensure_ascii=False)


def send_callback_package() -> int:
    """--send-callback: эмуляция вызова callback_sb — накопленный пакет
    callback_sb_payload.json уходит в 1С через SOAP ProcessPayload(Payload)
    (как в sbp_mq: routes/callback_sb.py → callback_base → common_soap).
    В 1С пакетная обработка записывает qrPayload/orderID в регистр СБПЗапрос
    по ключу ЗапросИД = requestId; ответ — строка вида «<База> ОК +id [ ERR …]».
    """
    if not CALLBACK_PAYLOAD_PATH.exists():
        print(f"Нет пакета: {CALLBACK_PAYLOAD_PATH.resolve()} — "
              f"сначала зарегистрируйте заказ", file=sys.stderr)
        return 2
    try:
        items = json.loads(CALLBACK_PAYLOAD_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Не удалось прочитать {CALLBACK_PAYLOAD_PATH}: {exc}", file=sys.stderr)
        return 2
    if not isinstance(items, list) or not items:
        print("Пакет пуст или не JSON-список — отправлять нечего", file=sys.stderr)
        return 2

    settings = Settings.from_env()
    if not (settings.soap_wsdl and settings.soap_username and settings.soap_base):
        print("Не заданы параметры SOAP в .env (SOAP_WSDL_URL, SOAP_BASE, "
              "SOAP_USERNAME, SOAP_PASSWORD)", file=sys.stderr)
        return 2
    url = settings.soap_wsdl.format(base=settings.soap_base)

    for item in items:
        rid = str(item.get("requestId", ""))
        if not rid.isdigit():
            print(f"Внимание: requestId={rid!r} не числовой — 1С отклонит "
                  f"такой элемент (Число(requestId))", file=sys.stderr)

    payload = build_soap_payload(items)
    print(f"Отправка пакета ({len(items)} эл.) в ProcessPayload, база {settings.soap_base}")
    response, error = soap_client.send_payload(
        url, settings.soap_username, settings.soap_password, payload)
    if error:
        print(f"Ошибка SOAP: {error}", file=sys.stderr)
        return 1
    print(f"Ответ 1С: {response}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="QR СБП/УПК через шлюз Сбербанк (ecomtest)")
    parser.add_argument("--amount", type=int, default=None, help="сумма в копейках")
    parser.add_argument("--order-number", help="номер заказа в системе партнёра (по умолчанию — requestId из --payment-json)")
    parser.add_argument("--description", default="Оплата заказа")
    parser.add_argument("--no-qr", action="store_true", help="не сохранять PNG QR-кода")
    parser.add_argument("--poll", type=int, default=0, metavar="СЕК",
                        help="опрашивать статус заказа каждые N секунд")
    parser.add_argument("--payment-json", metavar="ФАЙЛ",
                        help="JSON с платёжными данными формата интеграции ЖКУ "
                             "(requestId, retailer, amount, qrTtl, persAcctIvc, persAcctGis, "
                             "period, paymentPurpose, payerAddress, serviceCode, redirectUrl)")
    parser.add_argument("--callback-reset", action="store_true",
                        help="очистить накопленный callback_sb_payload.json "
                             "(начать новый пакет)")
    parser.add_argument("--send-callback", action="store_true",
                        help="отправить накопленный callback_sb_payload.json в 1С "
                             "(SOAP ProcessPayload, эмуляция callback_sb) и завершиться")
    args = parser.parse_args()

    if args.send_callback:
        return send_callback_package()

    if args.callback_reset and CALLBACK_PAYLOAD_PATH.exists():
        CALLBACK_PAYLOAD_PATH.unlink()
        print("Список callback_sb_payload.json очищен — начинается новый пакет")

    settings = Settings.from_env()
    client = SberClient(settings.base_url, settings.username, settings.password,
                        ca_bundle=settings.ca_bundle)

    # Платёжные данные (формат интеграции другого банка) -> параметры register.do:
    #   amount -> amount; qrTtl -> sessionTimeoutSecs; redirectUrl -> returnUrl;
    #   paymentPurpose -> description; retailer -> merchantLogin (логин дочернего
    #   мерчанта СБ, точка продаж); остальные ключи -> jsonParams
    #   (возвращаются в merchantOrderParams статуса заказа).
    payment: dict = {}
    if args.payment_json:
        try:
            with open(args.payment_json, encoding="utf-8") as fh:
                payment = json.load(fh)
        except (OSError, json.JSONDecodeError) as exc:
            print(f"Не удалось прочитать --payment-json: {exc}", file=sys.stderr)
            return 2
        if not isinstance(payment, dict):
            print("--payment-json: ожидался JSON-объект", file=sys.stderr)
            return 2

    amount = args.amount
    if amount is None and payment.get("amount") is not None:
        amount = int(payment["amount"])
    if amount is None:
        amount = settings.amount
    return_url = str(payment.get("redirectUrl") or settings.return_url)
    description = str(payment.get("paymentPurpose") or args.description)
    # requestId -> orderNumber (номер заказа в системе Партнёра; сопоставление с
    # регистром «СбпЗапрос»/выпиской). Приоритет у --order-number; если не задан —
    # клиент сгенерирует uuid
    order_number = args.order_number or (
        str(payment["requestId"]) if payment.get("requestId") else None
    )
    # requestId для структуры callback_sb = orderNumber register.do; если не задан —
    # генерируем uuid здесь же (SberClient при None делает то же самое)
    if not order_number:
        order_number = uuid.uuid4().hex
    # qrTtl — время жизни QR в минутах; sessionTimeoutSecs ПШ — в секундах (×60).
    # 129600 мин = 90 дней = 7 776 000 сек — максимум для СБП
    session_timeout = int(payment["qrTtl"]) * 60 if payment.get("qrTtl") is not None else None
    # retailer (точка продаж) содержит логин дочернего мерчанта СБ (IVC_...) —
    # уходит в merchantLogin напрямую; фолбэк — SB_MERCHANT_LOGIN из настроек
    merchant_login = str(payment.get("retailer") or settings.merchant_login or "")
    extra_params = {
        key: str(value)
        for key, value in payment.items()
        if key not in ("amount", "qrTtl", "redirectUrl", "paymentPurpose", "retailer")
    }

    try:
        response = client.register_sbp_qr(
            amount=amount,
            return_url=return_url,
            order_number=order_number,
            description=description,
            payment_service_ids=settings.payment_service_ids or None,
            extra_json_params=extra_params or None,
            session_timeout_secs=session_timeout,
            merchant_login=merchant_login or None,
        )
    except SberGatewayError as exc:
        print(f"Ошибка регистрации заказа: {exc}", file=sys.stderr)
        print(f"Полный ответ: {exc.response}", file=sys.stderr)
        # Результат в формате вызова callback_sb: ошибка запроса (errorMessage != null)
        count = append_callback_payload(build_callback_sb_item(
            order_number, None, None, f"errorCode={exc.error_code}: {exc.message}"))
        print(f"Результат для callback_sb: {CALLBACK_PAYLOAD_PATH.resolve()} "
              f"(накоплено в пакете: {count})")
        return 1

    order_id = response.get("orderId")
    link = SberClient.extract_qr_link(response)

    # Результат register.do для вызова callback_sb (sbp_mq): элемент PayloadItem
    # (requestId, qrPayload, errorMessage) + orderId, накапливается в списке
    # callback_sb_payload.json до обработки всего пакета; затем список уходит
    # как тело пакетного вызова callback_sb → SOAP в 1С (docs/sberbank_flow.md, шаг 4).
    callback_error = None
    if not order_id:
        callback_error = "в ответе шлюза нет orderId"
    elif not link:
        callback_error = ("externalParams.sbpPayload не вернулся — "
                          "проверьте разрешения мерчанта на СБП/УПК")
    count = append_callback_payload(build_callback_sb_item(
        order_number, order_id, link, callback_error))
    print(f"Результат для callback_sb: {CALLBACK_PAYLOAD_PATH.resolve()} "
          f"(накоплено в пакете: {count})")

    print(f"orderId:   {order_id}")
    if not order_id:
        print("Внимание: в ответе шлюза нет orderId.", file=sys.stderr)
        return 2
    if not link:
        print("Внимание: externalParams.sbpPayload не вернулся — "
              "проверьте разрешения мерчанта на СБП/УПК.", file=sys.stderr)
        return 2

    print(f"QR-ссылка: {link}")

    if not args.no_qr:
        out = Path(f"qr_{order_id[:8]}.png")
        make_qr_image(link, out)
        print(f"QR-код:    {out.resolve()}")

    if args.poll > 0 and order_id:
        print(f"Опрос статуса каждые {args.poll} c (Ctrl+C для выхода)...")
        try:
            while True:
                time.sleep(args.poll)
                status = client.get_order_status(order_id)
                code = status.get("errorCode")
                action = status.get("actionCode")
                print(f"  [{time.strftime('%H:%M:%S')}] errorCode={code} "
                      f"actionCode={action} {status.get('actionCodeDescription', '')}")
                if action not in (None, "0", 0):
                    break
        except KeyboardInterrupt:
            pass

    return 0


if __name__ == "__main__":
    sys.exit(main())