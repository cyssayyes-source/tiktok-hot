import random
from typing import Optional


class ProxyManager:
    def __init__(self, proxy_file: Optional[str] = None):
        self.proxies = []
        if proxy_file:
            self._load_proxies(proxy_file)

    def _load_proxies(self, filepath: str):
        try:
            with open(filepath) as f:
                self.proxies = [line.strip() for line in f if line.strip()]
        except FileNotFoundError:
            pass

    def get_random(self) -> Optional[str]:
        return random.choice(self.proxies) if self.proxies else None
