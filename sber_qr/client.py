"""Клиент API платёжного шлюза Сбербанк: register.do / getOrderStatusExtended.do.

Документация: https://ecomtest.sberbank.ru/doc (OpenAPI: /yaml/ecom.yaml)
Сценарий УПК/СБП: register.do с jsonParams {"qrType": "DYNAMIC_QR_SBP",
"sbp.scenario": "C2B"} — в ответе externalParams.sbpPayload содержит
универсальную платёжную ссылку НСПК (https://qr.nspk.ru/...).
"""
from __future__ import annotations

import uuid

import requests

REGISTER_PATH = "/ecomm/gw/partner/api/v1/register.do"
STATUS_PATH = "/ecomm/gw/partner/api/v1/getOrderStatusExtended.do"
OK_CODE = "0"  # errorCode успешной обработки


class SberGatewayError(RuntimeError):
    def __init__(self, error_code: str, message: str, response: dict):
        super().__init__(f"errorCode={error_code}: {message}")
        self.error_code = error_code
        self.message = message
        self.response = response


class SberClient:
    def __init__(self, base_url: str, username: str, password: str, timeout: int = 30,
                 ca_bundle: str | None = None):
        self.base_url = base_url.rstrip("/")
        self.username = username
        self.password = password
        self.timeout = timeout
        self.session = requests.Session()
        # CA-бандл для проверки TLS (корень УЦ Минцифры для ecomtest)
        self.session.verify = ca_bundle if ca_bundle else True

    def _post(self, path: str, payload: dict) -> dict:
        resp = self.session.post(
            self.base_url + path,
            json=payload,
            headers={"Content-Type": "application/json"},
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return resp.json()

    def register_sbp_qr(
        self,
        amount: int,
        return_url: str,
        order_number: str | None = None,
        description: str = "Оплата заказа",
        payment_service_ids: list[str] | None = None,
        extra_json_params: dict | None = None,
        session_timeout_secs: int | None = None,
        merchant_login: str | None = None,
    ) -> dict:
        """Регистрирует заказ на оплату по СБП/УПК. Возвращает ответ шлюза.

        Успешный ответ содержит orderId и externalParams.sbpPayload —
        универсальную платёжную ссылку для формирования QR-кода.

        extra_json_params — произвольные дополнительные параметры (лицевой счёт,
        период, адрес и т.п.): они уходят в jsonParams и возвращаются в ответе
        статуса заказа в merchantOrderParams.
        session_timeout_secs — срок жизни заказа в секундах (для СБП ≤ 90 дней).
        """
        json_params: dict = {
            "qrType": "DYNAMIC_QR_SBP",
            "sbp.scenario": "C2B",
        }
        if payment_service_ids:
            json_params["nspk.paymentServiceIdList"] = payment_service_ids
        if extra_json_params:
            json_params.update(extra_json_params)

        payload = {
            "userName": self.username,
            "password": self.password,
            "orderNumber": order_number or uuid.uuid4().hex,
            "amount": amount,
            "currency": "643",  # ISO-4217 цифровой код RUB (pattern ^\d{3}$)
            "returnUrl": return_url,
            "description": description,
            "jsonParams": json_params,
        }
        if session_timeout_secs is not None:
            payload["sessionTimeoutSecs"] = session_timeout_secs
        if merchant_login:
            # Логин дочернего мерчанта СБ (точка продаж): авторизация под родительским
            # userName/паролем; merchantLogin указывает дочернего мерчанта. Спека:
            # «Логин дочернего Партнёра (если используется)», ^[A-Za-z0-9-_.-]+$, <=30 симв.
            payload["merchantLogin"] = merchant_login
        data = self._post(REGISTER_PATH, payload)
        error_code = str(data.get("errorCode", ""))
        if error_code != OK_CODE:
            raise SberGatewayError(
                error_code,
                data.get("errorMessage") or data.get("error") or "неизвестная ошибка",
                data,
            )
        return data

    @staticmethod
    def extract_qr_link(register_response: dict) -> str | None:
        """Достаёт УПК-ссылку (sbpPayload) из ответа register.do."""
        return (register_response.get("externalParams") or {}).get("sbpPayload")

    def get_order_status(self, order_id: str) -> dict:
        """Статус заказа: getOrderStatusExtended.do."""
        payload = {
            "userName": self.username,
            "password": self.password,
            "orderId": order_id,
        }
        return self._post(STATUS_PATH, payload)