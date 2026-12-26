"""
AGI Engineer Public API
=======================
*Created on 2026-12-22 by Ismail Baris*
*Copyright (C) 2026*
*For COPYING and LICENSE details, please refer to the LICENSE file*

Expose the ML4T feature engineering and preprocessing interfaces alongside
the AGI strategy package. Report the installed versions of both libraries.
"""

from importlib.metadata import PackageNotFoundError as _PackageNotFoundError
from importlib.metadata import version as _dist_version
from pathlib import Path as _Path

from ml4t.engineer import __version__ as __ml4t_version__
from ml4t.engineer import (
    core,
    dataset,
    discovery,
    features,
    get_agent_docs,
    labeling,
    preprocessing,
    relationships,
    store,
)
from ml4t.engineer.api import compute_features
from ml4t.engineer.dataset import (
    DatasetInfo,
    FoldResult,
    MLDatasetBuilder,
    create_dataset_builder,
)
from ml4t.engineer.discovery import FeatureCatalog
from ml4t.engineer.discovery.catalog import features as feature_catalog
from ml4t.engineer.preprocessing import (
    BaseScaler,
    MinMaxScaler,
    NotFittedError,
    PreprocessingPipeline,
    Preprocessor,
    RobustScaler,
    StandardScaler,
    TransformType,
)

from . import strategies
from .version import __version__

__all__ = [
    "BaseScaler",
    "DatasetInfo",
    # Feature Discovery (discoverability API)
    "FeatureCatalog",
    "FoldResult",
    # Dataset builder (leakage-safe train/test preparation)
    "MLDatasetBuilder",
    "MinMaxScaler",
    "NotFittedError",
    "PreprocessingPipeline",
    # Preprocessing (leakage-safe scalers)
    "Preprocessor",
    "RobustScaler",
    "StandardScaler",
    "TransformType",
    # Main API
    "compute_features",
    # Submodules
    "core",
    "create_dataset_builder",
    "dataset",
    "discovery",
    "feature_catalog",
    "features",
    # Agent navigation
    "get_agent_docs",
    "labeling",
    "preprocessing",
    "relationships",
    "store",
]
