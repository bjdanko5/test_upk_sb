"""Конфигурация клиента платёжного шлюза Сбербанк (тестовая среда ecomtest)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field

from dotenv import load_dotenv


@dataclass
class Settings:
    username: str
    password: str
    base_url: str = "https://ecomtest.sberbank.ru"
    amount: int = 19900  # копейки
    return_url: str = "https://testmerchant.ru/return"
    payment_service_ids: list[str] = field(default_factory=list)

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv()  # подхватывает .env из каталога проекта, если есть
        username = os.getenv("SB_USERNAME", "")
        password = os.getenv("SB_PASSWORD", "")
        if not username or not password:
            raise SystemExit(
                "Задайте SB_USERNAME и SB_PASSWORD (переменные окружения или файл .env, см. .env.example)"
            )
        ids_raw = os.getenv("SB_PAYMENT_SERVICE_IDS", "").strip()
        ids = [i.strip() for i in ids_raw.split(",") if i.strip()] if ids_raw else []
        return cls(
            username=username,
            password=password,
            base_url=os.getenv("SB_BASE_URL", "https://ecomtest.sberbank.ru").rstrip("/"),
            amount=int(os.getenv("SB_AMOUNT", "19900")),
            return_url=os.getenv("SB_RETURN_URL", "https://testmerchant.ru/return"),
            payment_service_ids=ids,
        )