"""Конфигурация клиента платёжного шлюза Сбербанк (тестовая среда ecomtest)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

# Корень УЦ Минцифры России (Russian Trusted Root CA), которым подписан
# сертификат ecomtest.sberbank.ru. В системном сторе Linux его нет, а
# requests использует бандл certifi — поэтому bundlim сертификат в репозиторий.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CA_BUNDLE = PROJECT_ROOT / "certs" / "russian_trusted_root_ca.pem"


@dataclass
class Settings:
    username: str
    password: str
    base_url: str = "https://ecomtest.sberbank.ru"
    amount: int = 19900  # копейки
    return_url: str = "https://testmerchant.ru/return"
    payment_service_ids: list[str] = field(default_factory=list)
    merchant_login: str = ""  # логин дочернего мерчанта СБ по умолчанию (для стенда) → merchantLogin
    ca_bundle: str | None = None
    # SOAP 1С (WebLK) — эмуляция callback_sb → ProcessPayload (регистр СБПЗапрос)
    soap_wsdl: str = ""  # шаблон WSDL с {base}: http://host/{base}/ws/WebLK?wsdl
    soap_base: str = ""  # имя базы 1С (напр. zkh_azov)
    soap_username: str = ""
    soap_password: str = ""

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
        merchant_login = os.getenv("SB_MERCHANT_LOGIN", "").strip()
        ca_raw = os.getenv("SB_CA_BUNDLE", "").strip()
        if ca_raw:
            ca_path = Path(ca_raw)
            if not ca_path.is_absolute():
                ca_path = PROJECT_ROOT / ca_path
            ca_bundle = str(ca_path) if ca_path.exists() else None
        elif DEFAULT_CA_BUNDLE.exists():
            ca_bundle = str(DEFAULT_CA_BUNDLE)
        else:
            ca_bundle = None
        return cls(
            username=username,
            password=password,
            base_url=os.getenv("SB_BASE_URL", "https://ecomtest.sberbank.ru").rstrip("/"),
            amount=int(os.getenv("SB_AMOUNT", "19900")),
            return_url=os.getenv("SB_RETURN_URL", "https://testmerchant.ru/return"),
            payment_service_ids=ids,
            merchant_login=merchant_login,
            ca_bundle=ca_bundle,
            soap_wsdl=os.getenv("SOAP_WSDL_URL", "").strip(),
            soap_base=os.getenv("SOAP_BASE", "").strip(),
            soap_username=os.getenv("SOAP_USERNAME", "").strip(),
            soap_password=os.getenv("SOAP_PASSWORD", ""),
        )