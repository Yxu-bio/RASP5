from dataclasses import dataclass


WEAVE_METHOD = "PhyloWeave State x Event"


@dataclass
class WeaveConfig:
    trait_history_id: str = ""
    bsm_history_id: str = ""
    state_one: str = ""
    pairs: int = 100
    seed: int = 1

    def validate(self):
        if not self.trait_history_id or not self.bsm_history_id or not self.state_one:
            raise ValueError("Select two saved history sets and the focal trait state.")
        for name, low, high in (("pairs", 1, 100000), ("seed", 0, 2147483646)):
            value = getattr(self, name)
            if type(value) is not int or not low <= value <= high:
                raise ValueError("%s must be an integer from %d to %d." % (name, low, high))
