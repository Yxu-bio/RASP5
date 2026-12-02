from dataclasses import dataclass


STATE_STATE_METHOD = "PhyloWeave State x State"


@dataclass
class WeaveStateStateConfig:
    trait_history_id: str = ""
    bsm_history_id: str = ""
    pairs: int = 100
    seed: int = 1

    def validate(self):
        if not self.trait_history_id or not self.bsm_history_id:
            raise ValueError("Select saved trait and geographic history sets.")
        for name, low, high in (("pairs", 1, 100000), ("seed", 0, 2147483646)):
            value = getattr(self, name)
            if type(value) is not int or not low <= value <= high:
                raise ValueError("%s must be an integer from %d to %d." % (name, low, high))
