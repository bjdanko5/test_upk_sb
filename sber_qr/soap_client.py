"""SOAP-клиент 1С (WebLK) — эмуляция вызова callback_sb → ProcessPayload.

Минимальный порт sbp_mq/modules/common_soap.py (zeep + UTF-8 Basic Auth) для
стенда test_upk_sb: стенд не превращается в полноценный сервис (без MQ/Redis),
поэтому вызывается только метод ProcessPayload(Payload) — в 1С он записывает
qrPayload/orderID в регистр РегистрСведений.СБПЗапрос по ключу
ЗапросИД = Число(requestId). Параметры подключения — из .env (SOAP_*).
"""
from __future__ import annotations

import base64
import time
from typing import Any, Optional, Tuple

import requests
from requests import Session
from requests.auth import AuthBase
from zeep import Client, Settings
from zeep.cache import InMemoryCache
from zeep.transports import Transport


class UTF8BasicAuth(AuthBase):
    """Basic Auth с поддержкой UTF-8 для username и password (в 1С — «Администратор»)."""

    def __init__(self, username: str, password: str):
        self.username = username
        self.password = password

    def __call__(self, r):
        credentials = f"{self.username}:{self.password}"
        encoded = base64.b64encode(credentials.encode("utf-8")).decode("ascii")
        r.headers["Authorization"] = f"Basic {encoded}"
        return r


def get_soap_service(
    url: str,
    username: str,
    password: str,
    timeout: int = 60,
    operation_timeout: int = 30,
) -> Tuple[Any, Optional[str]]:
    """Создаёт SOAP-клиент по WSDL. Возвращает (client.service, ошибка)."""
    try:
        session = Session()
        session.encoding = "utf-8"  # type: ignore
        session.auth = UTF8BasicAuth(username, password)

        settings = Settings(strict=True)  # type: ignore
        transport = Transport(
            session=session,
            timeout=timeout,
            operation_timeout=operation_timeout,
            cache=InMemoryCache(timeout=timeout),
        )
        client = Client(url, settings=settings, transport=transport)
        return client.service, None
    except Exception as exc:  # zeep бросает разные ошибки на этапе загрузки WSDL
        return None, str(exc)


def send_payload(
    wsdl_url: str,
    username: str,
    password: str,
    payload_json: str,
    timeout: int = 60,
    operation_timeout: int = 30,
    max_retries: int = 3,
    retry_delay: int = 1,
) -> Tuple[Any, Optional[str]]:
    """Вызывает ProcessPayload(Payload=payload_json) в 1С с повторными попытками.

    Payload — JSON-строка PayloadItem[] (как в sbp_mq/modules/callback_base.py).
    Возвращает (ответ_1С, ошибка_строка): ответ 1С — строка вида
    «<База> ОК +<requestId> [ ERR <n>:-<requestId> ...]».
    """
    service, error = get_soap_service(
        wsdl_url, username, password,
        timeout=timeout, operation_timeout=operation_timeout,
    )
    if error:
        return None, f"Ошибка получения SOAP-сервиса: {error}"

    last_error: Optional[str] = None
    for attempt in range(1, max_retries + 1):
        try:
            return service.ProcessPayload(Payload=payload_json), None
        except requests.exceptions.RequestException as exc:
            last_error = f"{exc} (попытка {attempt}/{max_retries})"
            if attempt < max_retries:
                time.sleep(retry_delay)
        except Exception as exc:
            # Ошибки WSDL/парсинга ответа повторять бессмысленно
            return None, f"SOAP ProcessPayload: {exc}"
    return None, f"SOAP ProcessPayload не выполнен: {last_error}"