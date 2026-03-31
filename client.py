# worker.py
import requests
import time
import random
import sys
import argparse
from datetime import datetime

CENTRAL_URL = "https://your-server.com/submit"  # Адрес центрального сервера


class WorkerCollector:
    def __init__(self, api_key: str, worker_id: str):
        self.api_key = api_key
        self.worker_id = worker_id
        self.base_url = "https://api.stratz.com/graphql"
        self.headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "STRATZ_API"
        }
        self.last_request_time = 0
        self.buffer = []
        self.BUFFER_SIZE = 50

    def _make_request(self, query):
        elapsed = time.time() - self.last_request_time
        if elapsed < 6:
            time.sleep(6 - elapsed)

        response = requests.post(
            self.base_url,
            json={"query": query},
            headers=self.headers,
            timeout=30
        )
        self.last_request_time = time.time()
        return response.json()

    def fetch_player_matches(self, player_id, take=10):
        query = f"""
        query {{
          player(steamAccountId: {player_id}) {{
            matches(request: {{take: {take}, lobbyTypeIds: [7]}}) {{
              id
              players {{
                steamAccount {{ id, isAnonymous }}
                isRadiant
              }}
            }}
          }}
        }}
        """
        result = self._make_request(query)
        if not result or "data" not in result:
            return []
        return result["data"]["player"]["matches"]

    def send_to_central(self):
        if not self.buffer:
            return

        try:
            response = requests.post(
                CENTRAL_URL,
                json={
                    "worker_id": self.worker_id,
                    "anon_matches": self.buffer
                },
                timeout=30
            )
            if response.status_code == 200:
                print(f"[{self.worker_id}] Отправлено {len(self.buffer)} связей")
                self.buffer = []
            else:
                print(f"[{self.worker_id}] Ошибка отправки: {response.status_code}")
        except Exception as e:
            print(f"[{self.worker_id}] Ошибка: {e}")

    def process_player(self, player_id):
        matches = self.fetch_player_matches(player_id)
        if not matches:
            return [], [], 0

        enemies = []
        teammates = []
        anon_count = 0

        for match in matches:
            match_id = match["id"]
            current_team = None

            for p in match["players"]:
                if p["steamAccount"]["id"] == player_id:
                    current_team = p["isRadiant"]
                    break

            for p in match["players"]:
                pid = p["steamAccount"]["id"]
                is_anon = p["steamAccount"]["isAnonymous"]

                if is_anon:
                    self.buffer.append((pid, match_id))
                    anon_count += 1

                    if len(self.buffer) >= self.BUFFER_SIZE:
                        self.send_to_central()
                else:
                    if pid != player_id:
                        if p["isRadiant"] != current_team:
                            enemies.append(pid)
                        else:
                            teammates.append(pid)

        return enemies, teammates, anon_count

    def run(self, start_player_id: int):
        current_player = start_player_id

        print(f"[{self.worker_id}] Старт с игрока {start_player_id}")

        while True:
            try:
                enemies, teammates, anon_count = self.process_player(current_player)
                print(f"[{self.worker_id}] Игрок {current_player}: +{anon_count} анонимов")

                if enemies:
                    current_player = random.choice(enemies)
                elif teammates:
                    current_player = random.choice(teammates)
                else:
                    current_player = start_player_id

                time.sleep(6)

            except KeyboardInterrupt:
                self.send_to_central()
                break
            except Exception as e:
                print(f"[{self.worker_id}] Ошибка: {e}")
                time.sleep(30)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='StratZ Collector Worker')
    parser.add_argument('--start-id', type=int, required=True,
                        help='ID начального игрока')
    parser.add_argument('--api-key', type=str, required=True,
                        help='API ключ STRATZ')

    args = parser.parse_args()

    # Генерируем worker_id
    import random

    worker_id = f"worker_{random.randint(10000, 99999)}"

    print(f"Запуск воркера: {worker_id}")
    print(f"Стартовый игрок: {args.start_id}")

    worker = WorkerCollector(args.api_key, worker_id)
    worker.run(start_player_id=args.start_id)