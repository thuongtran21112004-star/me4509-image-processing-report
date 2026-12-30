"""Independent capabilities of one application. Tracking is the default milestone."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Features:
    tracking: bool = True
    orientation: bool = False
    dimensions: bool = False

    def names(self):
        return [name for name in ("tracking", "orientation", "dimensions") if getattr(self, name)]
