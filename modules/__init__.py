from .lighting import LightingModule
from .lighting_zerodce import LightingZeroDCE, LightingZeroDCEKeepColour, LightingZeroDCEStable
from .sharpness import SharpnessModule
from .noise import NoiseModule
from .exposure import ExposureModule
from .haze import HazeModule
from .haze_clahe import HazeClaheModule
from .haze_stretch import HazeStretchModule
from .overexposure import OverexposureModule
from .overexposure_gamma import OverexposureGammaModule
from .overexposure_reinhard import OverexposureReinhardModule

# To add a module: create the file, import it here, add it to this dict,
# then point a row in routing.yaml to its name. Nothing else changes.
REGISTRY = {
    "lighting": LightingModule(),
    "lighting_zerodce": LightingZeroDCE(),     # loads torch only when first used
    "lighting_zerodce_color": LightingZeroDCEKeepColour(),   # same, original colours kept
    "lighting_zerodce_stable": LightingZeroDCEStable(),      # smoothed over time: use this for video
    "sharpness": SharpnessModule(),
    "noise": NoiseModule(),
    "exposure": ExposureModule(),       # backlight diagnosis (used as warn_only in routing.yaml)
    "haze": HazeModule(),               # fog / haze (dark channel prior dehazing)
    "haze_clahe": HazeClaheModule(),    # rival haze fix: CLAHE on L, smoothed over time
    "haze_stretch": HazeStretchModule(),  # rival haze fix: plain contrast stretch, smoothed
    "overexposure": OverexposureModule(),                      # too much light: undo stops in linear light, clipped pixels pulled down
    "overexposure_pull": OverexposureModule(clip_mode="pull"), # same as "overexposure" since pull became the default
    "overexposure_gamma": OverexposureGammaModule(),           # rival: gamma toward mean 110
    "overexposure_reinhard": OverexposureReinhardModule(),     # rival: Reinhard highlight compression on L
}
