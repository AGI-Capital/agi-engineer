"""Package metadata for agi.engineer."""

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
