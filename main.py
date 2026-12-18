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
    parser.add_argument("--order-number", help="номер заказа в системе партнёра")
    parser.add_argument("--description", default="Оплата заказа")
    parser.add_argument("--no-qr", action="store_true", help="не сохранять PNG QR-кода")
    parser.add_argument("--poll", type=int, default=0, metavar="СЕК",
                        help="опрашивать статус заказа каждые N секунд")
    args = parser.parse_args()

    settings = Settings.from_env()
    client = SberClient(settings.base_url, settings.username, settings.password,
                        ca_bundle=settings.ca_bundle)

    try:
        response = client.register_sbp_qr(
            amount=args.amount if args.amount is not None else settings.amount,
            return_url=settings.return_url,
            order_number=args.order_number,
            description=args.description,
            payment_service_ids=settings.payment_service_ids or None,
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