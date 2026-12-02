"""Research-only conditional null simulation settings; no hypothesis test."""
from dataclasses import dataclass
import hashlib


@dataclass
class WeaveNullConfig:
    replicates: int = 100
    seed: int = 1
    threads: int = 2
    simulation_root: str = "equal"
    max_attempts: int = 10000

    def validate(self):
        for key, low, high in (("replicates", 1, 10000), ("seed", 0, 2147483646), ("threads", 1, 128),
                               ("max_attempts", 1, 100000)):
            value = getattr(self, key)
            if type(value) is not int or not low <= value <= high:
                raise ValueError("%s must be an integer from %d to %d." % (key, low, high))
        if self.simulation_root not in ("equal", "stationary"):
            raise ValueError("Explicit simulation root distribution must be equal or stationary.")
        if self.max_attempts < self.replicates:
            raise ValueError("Maximum simulation attempts must be at least the target accepted datasets.")


def null_seed(seed, replicate, phase):
    """Stable independent stream labels, unaffected by scheduling or worker count."""
    payload = "rasp5-weave-null-v1:%d:%d:%s" % (seed, replicate, phase)
    return int(hashlib.sha256(payload.encode("ascii")).hexdigest()[:16], 16) % 2147483647
