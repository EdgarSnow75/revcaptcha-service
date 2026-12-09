import threading


class MemoryStore:
    def __init__(self):
        self.users = {}
        self.challenges = {}
        self._lock = threading.Lock()
