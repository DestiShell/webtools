import requests
import time
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime


class FastRequestSender:
    def __init__(self, num_workers=20):
        self.num_workers = num_workers
        self.running = True
        self.success_count = 0
        self.error_count = 0
        self.lock = threading.Lock()

    def send_request(self, worker_id):
        url = "http://de3.netrix.pw:19225/api/suggestions/submit"

        headers = {
            "Host": "de3.netrix.pw:19225",
            "Proxy-Connection": "keep-alive",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "*/*",
            "Origin": "http://de3.netrix.pw:19225",
            "Referer": "http://de3.netrix.pw:19225/ideas",
            "Accept-Encoding": "gzip, deflate",
            "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
            "Cookie": "sid=6c505bd38f76c7dd616a070d7c10bacc16ecc3b8f330fd9ebc5531d565a3c3d6"
        }

        files = {
            "text": (None, "Добавте пж авто штуку чтоб в рот мне давало пж оч надо отчим не кормит!")
}

        try:
            response = requests.post(url, headers=headers, files=files, timeout=10)
            with self.lock:
                self.success_count += 1
                if self.success_count % 10 == 0:  # Показываем каждый 10-й успешный запрос
                    current_time = datetime.now().strftime('%H:%M:%S')
                    print(f"[{current_time}] ✅ Успешно: {self.success_count} | Ошибок: {self.error_count}")
            return True
        except Exception as e:
            with self.lock:
                self.error_count += 1
                if self.error_count % 5 == 0:  # Показываем каждую 5-ю ошибку
                    current_time = datetime.now().strftime('%H:%M:%S')
                    print(f"[{current_time}] ❌ Ошибка #{self.error_count}: {str(e)[:100]}")
            return False

    def worker_loop(self, worker_id):
        """Бесконечный цикл отправки запросов для одного воркера"""
        while self.running:
            self.send_request(worker_id)
            time.sleep(0.25)

    def start(self):
        print(f"🚀 Запуск высокопроизводительного скрипта")
        print(f"📊 Количество параллельных потоков: {self.num_workers}")
        print(f"⏱ Каждый поток отправляет запрос каждые 250мс")
        print(f"📈 Теоретическая скорость: {self.num_workers * 4} запросов/сек")
        print("Нажмите Ctrl+C для остановки\n")

        start_time = time.time()

        try:
            with ThreadPoolExecutor(max_workers=self.num_workers) as executor:
                # Запускаем все воркеры
                futures = []
                for i in range(self.num_workers):
                    future = executor.submit(self.worker_loop, i + 1)
                    futures.append(future)

                print(f"🔥 Запущено {self.num_workers} потоков\n")

                # Ждем пока программа работает
                while self.running:
                    time.sleep(0.1)

        except KeyboardInterrupt:
            print("\n\n⏹ Получен сигнал остановки...")
            self.running = False

            elapsed_time = time.time() - start_time
            total_requests = self.success_count + self.error_count

            print(f"\n{'=' * 60}")
            print(f"📊 ИТОГОВАЯ СТАТИСТИКА:")
            print(f"⏱ Время работы: {elapsed_time:.1f} сек")
            print(f"✅ Успешных запросов: {self.success_count}")
            print(f"❌ Ошибочных запросов: {self.error_count}")
            print(f"📤 Всего запросов: {total_requests}")
            if elapsed_time > 0:
                print(f"🚀 Средняя скорость: {total_requests / elapsed_time:.1f} запросов/сек")
            print(f"{'=' * 60}")

            # Принудительное завершение
            sys.exit(0)


def main():
    # Настройка количества потоков
    NUM_WORKERS = 20  # Можно изменить: 5, 10, 20, 50, 100...

    try:
        import requests
    except ImportError:
        print("❌ Ошибка: библиотека 'requests' не установлена")
        print("Установите её командой: pip install requests")
        sys.exit(1)

    sender = FastRequestSender(num_workers=NUM_WORKERS)
    sender.start()


if __name__ == "__main__":
    main()