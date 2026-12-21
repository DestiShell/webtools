import asyncio
import aiohttp
import time
import sys
import random
from datetime import datetime


class AccountRegistrator:
    def __init__(self, acc_per_sec=10):
        self.acc_per_sec = acc_per_sec
        self.success = 0
        self.errors = 0
        self.running = True
        self.start_time = None
        self.tasks = []
        self.counter = random.randint(1000, 9999)  # Начальное значение счетчика

    async def register_account(self, session):
        """Регистрация одного аккаунта"""
        url = "http://de3.netrix.pw:19225/api/auth"

        headers = {
            "Host": "de3.netrix.pw:19225",
            "Proxy-Connection": "keep-alive",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Content-Type": "application/json",
            "Accept": "*/*",
            "Origin": "http://de3.netrix.pw:19225",
            "Referer": "http://de3.netrix.pw:19225/login",
            "Accept-Encoding": "gzip, deflate",
            "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7"
        }

        # Автоинкремент имени
        self.counter += 1
        username = f"JirnyHefner{self.counter}"

        data = {
            "action": "register-init",
            "username": username,
            "password": username
        }

        try:
            async with session.post(url, headers=headers, json=data,
                                    timeout=aiohttp.ClientTimeout(total=5)) as response:
                status = response.status
                text = await response.text()

                if status == 200:
                    self.success += 1
                    if self.success % 10 == 0:
                        print(f"✅ [{self.success}] {username} | Статус: {status}")
                    return True
                else:
                    self.errors += 1
                    if self.errors <= 3:  # Показываем первые 3 ошибки
                        print(f"❌ [{status}] {username}: {text[:100]}")
                    return False

        except Exception as e:
            self.errors += 1
            if self.errors <= 3:
                print(f"❌ Ошибка: {str(e)[:80]}")
            return False

    async def worker(self, session):
        """Рабочий цикл"""
        while self.running:
            try:
                # Отправляем пачку регистраций
                tasks = [self.register_account(session) for _ in range(self.acc_per_sec)]
                await asyncio.gather(*tasks, return_exceptions=True)

                # Ждем 1 секунду для соблюдения скорости
                await asyncio.sleep(1)

            except asyncio.CancelledError:
                break
            except:
                pass

    async def stats_printer(self):
        """Статистика"""
        while self.running:
            await asyncio.sleep(3)
            if self.start_time and self.running:
                elapsed = time.time() - self.start_time
                total = self.success + self.errors
                rate = total / elapsed if elapsed > 0 else 0
                success_rate = (self.success / total * 100) if total > 0 else 0

                print(f"\n{'=' * 50}")
                print(f"📊 [{datetime.now().strftime('%H:%M:%S')}]")
                print(f"⏱ Время: {elapsed:.1f} сек")
                print(f"✅ Успешно: {self.success}")
                print(f"❌ Ошибок: {self.errors}")
                print(f"📈 Скорость: {rate:.1f} акк/сек")
                print(f"📊 Успешность: {success_rate:.0f}%")
                print(f"🔢 Счетчик: JirnyHefner{self.counter}")
                print(f"{'=' * 50}\n")

    async def run(self):
        print(f"👤 РЕГИСТРАТОР АККАУНТОВ")
        print(f"🎯 Скорость: {self.acc_per_sec} акк/сек")
        print(f"📝 Шаблон: JirnyHefner[автоинкремент]")
        print(f"🔢 Стартовый номер: {self.counter}")
        print("Нажмите Ctrl+C для остановки\n")

        self.start_time = time.time()

        # Настройка коннектора с ограничениями
        connector = aiohttp.TCPConnector(
            limit=30,
            limit_per_host=20,
            ttl_dns_cache=300,
            force_close=True
        )

        timeout = aiohttp.ClientTimeout(total=5, connect=2)

        async with aiohttp.ClientSession(
                connector=connector,
                timeout=timeout
        ) as session:
            self.tasks = []

            # Запускаем 2 воркера
            for i in range(2):
                task = asyncio.create_task(self.worker(session))
                self.tasks.append(task)

            # Статистика
            stats_task = asyncio.create_task(self.stats_printer())
            self.tasks.append(stats_task)

            try:
                await asyncio.gather(*self.tasks)
            except KeyboardInterrupt:
                pass
            finally:
                await self.shutdown()

    async def shutdown(self):
        """Завершение"""
        print("\n⏹ Остановка...")
        self.running = False

        for task in self.tasks:
            task.cancel()

        try:
            await asyncio.wait_for(
                asyncio.gather(*self.tasks, return_exceptions=True),
                timeout=2
            )
        except:
            pass

        if self.start_time:
            elapsed = time.time() - self.start_time
            total = self.success + self.errors
            print(f"\n{'=' * 50}")
            print(f"🎯 РЕЗУЛЬТАТ:")
            print(f"⏱ Время: {elapsed:.1f} сек")
            print(f"✅ Зарегистрировано: {self.success}")
            print(f"❌ Ошибок: {self.errors}")
            if elapsed > 0:
                print(f"📈 Скорость: {total / elapsed:.1f} акк/сек")
            print(f"🔢 Последний: JirnyHefner{self.counter}")
            print(f"{'=' * 50}")


def main():
    try:
        import aiohttp
    except ImportError:
        print("❌ Установите aiohttp: pip install aiohttp")
        sys.exit(1)

    # 10 аккаунтов в секунду
    bot = AccountRegistrator(acc_per_sec=1)

    try:
        asyncio.run(bot.run())
    except KeyboardInterrupt:
        print("\nПрограмма остановлена")


if __name__ == "__main__":
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

    main()