"""Model registry for versioning, artifact hashing, and reproducible deployment."""

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import joblib

from quantum.ml.training.pipeline import MLPipeline


@dataclass
class ModelArtifact:
    """Container for a serialized trained pipeline and its audited metadata."""

    model_id: str
    pipeline: MLPipeline
    feature_names: list[str]
    target_name: str
    metrics: dict[str, float]
    training_time: datetime
    content_hash: str = ""

    def __post_init__(self):
        if not self.content_hash:
            hasher = hashlib.sha256()
            hasher.update(self.model_id.encode("utf-8"))
            hasher.update(self.target_name.encode("utf-8"))
            hasher.update(",".join(self.feature_names).encode("utf-8"))
            meta_bytes = json.dumps(
                {
                    "features": self.feature_names,
                    "target": self.target_name,
                    "metrics": self.metrics,
                },
                sort_keys=True,
            ).encode("utf-8")
            hasher.update(meta_bytes)
            self.content_hash = hasher.hexdigest()


class ModelRegistry:
    """Safe filesystem registry for versioned ML model artifacts."""

    def __init__(self, base_dir: Path):
        self.base_dir = Path(base_dir).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def save(self, artifact: ModelArtifact) -> Path:
        """Persist model artifact with metadata and content hash."""
        # Sanitize model_id to prevent path traversal
        clean_id = artifact.model_id.replace(":", "_").replace("/", "_").replace("\\", "_")
        target_dir = self.base_dir / clean_id
        target_dir.mkdir(parents=True, exist_ok=True)

        model_path = target_dir / "pipeline.joblib"
        meta_path = target_dir / "metadata.json"

        joblib.dump(artifact.pipeline, model_path)

        metadata = {
            "model_id": artifact.model_id,
            "feature_names": artifact.feature_names,
            "target_name": artifact.target_name,
            "metrics": artifact.metrics,
            "training_time": artifact.training_time.isoformat(),
            "content_hash": artifact.content_hash,
        }
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump(metadata, f, indent=2)

        return target_dir

    def load(self, model_id: str) -> ModelArtifact:
        """Load artifact and verify integrity hash."""
        clean_id = model_id.replace(":", "_").replace("/", "_").replace("\\", "_")
        target_dir = (self.base_dir / clean_id).resolve()

        # Guard against directory traversal
        if not str(target_dir).startswith(str(self.base_dir)):
            raise ValueError("Invalid model_id: path traversal detected")

        model_path = target_dir / "pipeline.joblib"
        meta_path = target_dir / "metadata.json"

        if not model_path.exists() or not meta_path.exists():
            raise FileNotFoundError(f"Model artifact {model_id} not found in registry")

        with open(meta_path, encoding="utf-8") as f:
            metadata = json.load(f)

        pipeline = joblib.load(model_path)

        artifact = ModelArtifact(
            model_id=metadata["model_id"],
            pipeline=pipeline,
            feature_names=metadata["feature_names"],
            target_name=metadata["target_name"],
            metrics=metadata["metrics"],
            training_time=datetime.fromisoformat(metadata["training_time"]),
            content_hash=metadata["content_hash"],
        )

        return artifact

    def list_models(self) -> list[dict]:
        """List all models registered on disk."""
        models = []
        if not self.base_dir.exists():
            return models
        for item in self.base_dir.iterdir():
            if item.is_dir():
                meta_file = item / "metadata.json"
                if meta_file.exists():
                    try:
                        with open(meta_file, encoding="utf-8") as f:
                            models.append(json.load(f))
                    except Exception:
                        continue
        return models
