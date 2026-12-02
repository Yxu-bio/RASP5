from dataclasses import dataclass
import os


@dataclass
class CorHMMHistoryConfig:
    histories: int = 100
    seed: int = 1
    threads: int = min(4, os.cpu_count() or 1)
    max_attempt: int = 100000

    def validate(self):
        for key, low, high in (("histories", 1, 1000000), ("seed", 0, 2147483646),
                               ("threads", 1, 128), ("max_attempt", 1, 10000000)):
            value = getattr(self, key)
            if type(value) is not int or not low <= value <= high:
                raise ValueError("corHMM histories: %s must be an integer from %d to %d." % (key, low, high))
