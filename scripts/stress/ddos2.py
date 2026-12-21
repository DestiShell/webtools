import requests
import time
import sys
import random
import json
from datetime import datetime


class SmartRegSender:
    def __init__(self):
        self.message_count = 0
        self.reg_count = 0
        self.running = True
        self.current_sid = "3090235bea228b870ded890ef3cb7475101163c611f292748fd8c76898dba497"
        self.current_username = "default"
        self.counter = random.randint(10000, 99999)

        # Разные варианты текста
        self.messages = [
            "okak", "ok", "привет", "как дела?", "норм", "ясно", "хорошо",
            "okay", "okey", "ахах", "ого", "да", "нет", "пон", "понял",
            "ладно", "бывает", "пойдет", "сойдет", "нормально"
        ]

        # Разные User-Agent'ы
        self.user_agents = [
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0",
        ]

    def register_account(self):
        """Регистрирует новый аккаунт"""
        url = "http://de3.netrix.pw:19225/api/auth"

        self.counter += 1
        username = f"JirnyHefner{self.counter}"

        headers = {
            "Host": "de3.netrix.pw:19225",
            "Proxy-Connection": "keep-alive",
            "User-Agent": random.choice(self.user_agents),
            "Content-Type": "application/json",
            "Accept": "*/*",
            "Origin": "http://de3.netrix.pw:19225",
            "Referer": "http://de3.netrix.pw:19225/login",
            "Accept-Encoding": "gzip, deflate",
            "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7"
        }

        # Шаг 1: register-init
        data_init = {
            "action": "register-init",
            "username": username,
            "password": username
        }

        try:
            # Создаем сессию чтобы сохранить куки
            session = requests.Session()

            # Отправляем register-init
            response = session.post(url, headers=headers, json=data_init, timeout=5)
            print(f"📝 [{datetime.now().strftime('%H:%M:%S')}] Register-init: {response.status_code}")

            if response.status_code == 200:
                # Шаг 2: register-confirm (если нужно)
                data_confirm = {
                    "action": "register-confirm",
                    "username": username,
                    "password": username
                }

                # Небольшая задержка
                time.sleep(0.5)

                response2 = session.post(url, headers=headers, json=data_confirm, timeout=5)
                print(f"✅ [{datetime.now().strftime('%H:%M:%S')}] Register-confirm: {response2.status_code}")

                # Пробуем получить SID из кук
                sid = None
                for cookie in session.cookies:
                    if cookie.name == 'sid':
                        sid = cookie.value
                        break

                if sid:
                    self.current_sid = sid
                    self.current_username = username
                    self.reg_count += 1
                    print(f"👤 Зарегистрирован: {username}")
                    return True
                else:
                    # Если нет SID - пробуем логин
                    print(f"🔑 Логин после регистрации...")
                    return self.login_account(username, username)
            else:
                print(f"❌ Ошибка регистрации: {response.status_code}")
                return False

        except Exception as e:
            print(f"❌ Ошибка: {str(e)[:60]}")
            return False

    def login_account(self, username, password):
        """Логинится для получения SID"""
        url = "http://de3.netrix.pw:19225/api/auth"

        headers = {
            "Host": "de3.netrix.pw:19225",
            "User-Agent": random.choice(self.user_agents),
            "Content-Type": "application/json",
            "Accept": "*/*",
            "Origin": "http://de3.netrix.pw:19225",
            "Referer": "http://de3.netrix.pw:19225/login"
        }

        data = {
            "action": "login",
            "username": username,
            "password": password
        }

        try:
            session = requests.Session()
            response = session.post(url, headers=headers, json=data, timeout=5)

            if response.status_code == 200:
                # Ищем SID в куках
                for cookie in session.cookies:
                    if cookie.name == 'sid':
                        self.current_sid = cookie.value
                        self.current_username = username
                        self.reg_count += 1
                        print(f"✅ Залогинен: {username}")
                        return True

                # Ищем SID в Set-Cookie заголовке
                set_cookie = response.headers.get('Set-Cookie', '')
                if 'sid=' in set_cookie:
                    sid = set_cookie.split('sid=')[1].split(';')[0]
                    self.current_sid = sid
                    self.current_username = username
                    self.reg_count += 1
                    print(f"✅ SID из заголовка: {username}")
                    return True

                print(f"⚠️ Не найден SID для {username}")
                print(f"   Response: {response.text[:100]}")
                return False
            else:
                print(f"❌ Логин ошибка: {response.status_code}")
                return False

        except Exception as e:
            print(f"❌ Ошибка логина: {str(e)[:60]}")
            return False

    def send_message(self):
        """Отправляет сообщение"""
        url = "http://de3.netrix.pw:19225/api/suggestions/submit"

        headers = {
            "Host": "de3.netrix.pw:19225",
            "Proxy-Connection": "keep-alive",
            "User-Agent": random.choice(self.user_agents),
            "Accept": "*/*",
            "Origin": "http://de3.netrix.pw:19225",
            "Referer": "http://de3.netrix.pw:19225/ideas",
            "Accept-Encoding": "gzip, deflate",
            "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
            "Cookie": f"sid={self.current_sid}"
        }

        message = random.choice(self.messages)

        data = {
            "text": message
        }

        try:
            response = requests.post(url, headers=headers, data=data, timeout=5)
            self.message_count += 1
            current_time = datetime.now().strftime('%H:%M:%S')

            if response.status_code == 200:
                print(f"[{current_time}] ✅ #{self.message_count} | "
                      f"{self.current_username} | '{message}'")
            else:
                print(f"[{current_time}] ⚠️ #{self.message_count} | "
                      f"Статус: {response.status_code} | '{message}'")

            return True
        except Exception as e:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] ❌ #{self.message_count} | {str(e)[:60]}")
            return False

    def run(self):
        print("🤖 БОТ С АВТОРЕГИСТРАЦИЕЙ (ИСПРАВЛЕННЫЙ)")
        print("🎯 Каждые 3 сообщения → новый аккаунт")
        print("📝 Регистрация: init + confirm")
        print("Нажмите Ctrl+C для остановки\n")

        base_delay = 2

        try:
            while self.running:
                # Отправляем сообщение
                self.send_message()

                # Каждое 3-е сообщение - регистрируем новый аккаунт
                if self.message_count % 3 == 0:
                    print(f"\n🔄 Регистрация нового аккаунта...")
                    time.sleep(random.uniform(1, 2))
                    self.register_account()

                # Рандомная задержка
                delay = base_delay * random.uniform(0.7, 1.3)
                time.sleep(delay)

        except KeyboardInterrupt:
            print(f"\n\n{'=' * 50}")
            print(f"⏹ ОСТАНОВЛЕНО")
            print(f"📨 Сообщений: {self.message_count}")
            print(f"👤 Аккаунтов: {self.reg_count}")
            print(f"🔢 Последний: {self.current_username}")
            print(f"{'=' * 50}")
            sys.exit(0)


if __name__ == "__main__":
    try:
        import requests
    except ImportError:
        print("❌ Установите requests: pip install requests")
        sys.exit(1)

    bot = SmartRegSender()
    bot.run()