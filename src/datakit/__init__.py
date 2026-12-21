"""Business Data Automation Toolkit (datakit)."""

from datakit.config import Settings, load_settings
from datakit.pipeline import PipelineResult, run_pipeline

__all__ = [
    "__version__",
    "PipelineResult",
    "Settings",
    "load_settings",
    "run_pipeline",
]

__version__ = "1.0.0"
