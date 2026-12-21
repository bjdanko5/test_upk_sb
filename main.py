#!/usr/bin/env python3
"""Регистрация платежа СБП/УПК и получение QR-ссылки (тестовая среда Сбербанк).

Примеры:
    python main.py                          # зарегистрировать заказ, вывести ссылку и QR
    python main.py --amount 50000           # сумма в копейках
    python main.py --no-qr                  # только ссылка, без картинки QR
    python main.py --poll 30                # опрос статуса заказа каждые 30 c (для теста)
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import qrcode

from sber_qr.client import SberClient, SberGatewayError
from sber_qr.config import Settings


def make_qr_image(link: str, out_path: Path) -> Path:
    qr = qrcode.QRCode(border=2, box_size=8)
    qr.add_data(link)
    qr.make(fit=True)
    with out_path.open("wb") as fh:
        qr.make_image(fill_color="black", back_color="white").save(fh)
    return out_path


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
    args = parser.parse_args()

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
        return 1

    order_id = response.get("orderId")
    link = SberClient.extract_qr_link(response)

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