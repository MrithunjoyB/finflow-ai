"""Offline, deterministic FinFlow research harness.

This package is deliberately isolated from the production application pipeline.
"""

from .dataset import BenchmarkRecord, DatasetManifest, load_dataset_manifest
from .v0 import V0RunResult, execute_v0

__all__ = [
    "BenchmarkRecord",
    "DatasetManifest",
    "V0RunResult",
    "execute_v0",
    "load_dataset_manifest",
]
