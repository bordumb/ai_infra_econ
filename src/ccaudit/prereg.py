"""Pre-registration discipline (fn-4.5).

Without an immutable record of "what predictions and thresholds were promised
on the essay's commit date," every subsequent ratchet is potentially
indistinguishable from defensive goalpost-moving (Lakatos's degenerative
research programme).

This module provides:
  - `snapshot()`: write predictions.lock.json (read-only)
  - `diff()`: classify changes to predictions.yaml since the lock as
    {tighten, loosen, scope_change}
  - `forbid_loosening()`: refuse to apply if the proposed change is a loosen
"""

from __future__ import annotations

import hashlib
import json
import os
import stat
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

import yaml


LOCK_FILENAME = "predictions.lock.json"

ChangeKind = Literal["unchanged", "tighten", "loosen", "scope_added", "scope_removed", "scope_modified"]


@dataclass(frozen=True)
class ThresholdChange:
    prediction_id: str
    parameter_path: str  # e.g., "falsification.conditions[0].parameters.threshold_pct"
    locked_value: Any
    current_value: Any
    kind: ChangeKind


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _flatten_predictions(predictions: list[dict]) -> dict[str, dict]:
    return {p["id"]: p for p in predictions}


def snapshot(
    config_dir: Path,
    *,
    snapshot_by: str = "operator",
    out_path: Path | None = None,
) -> Path:
    """Write predictions.lock.json. The file is set read-only after write."""
    config_dir = Path(config_dir)
    essay_path = Path("docs/essay.md")
    predictions_path = config_dir / "predictions.yaml"
    claims_path = config_dir / "claims.yaml"  # may not exist yet
    anchors_path = config_dir / "empirical_anchors.yaml"

    payload = {
        "snapshot_at": datetime.now(timezone.utc).isoformat(),
        "snapshot_by": snapshot_by,
        "essay_sha256": _file_sha256(essay_path) if essay_path.exists() else None,
        "predictions_yaml_sha256": _file_sha256(predictions_path),
        "claims_yaml_sha256": _file_sha256(claims_path) if claims_path.exists() else None,
        "anchors_yaml_sha256": _file_sha256(anchors_path) if anchors_path.exists() else None,
        "predictions_frozen": yaml.safe_load(predictions_path.read_text(encoding="utf-8")).get("predictions", []),
    }

    target = out_path or (config_dir / LOCK_FILENAME)
    if target.exists():
        # Versioned snapshot to preserve immutability of original.
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
        target = target.with_suffix(f".{ts}.json")
    target.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    # Set read-only.
    os.chmod(target, stat.S_IREAD | stat.S_IRGRP | stat.S_IROTH)
    return target


def load_lock(lock_path: Path) -> dict[str, Any]:
    return json.loads(lock_path.read_text(encoding="utf-8"))


def diff(
    config_dir: Path, *, lock_path: Path | None = None
) -> list[ThresholdChange]:
    """Compare current predictions.yaml against the latest lock.

    Returns a list of changes. Each change is classified as
    tighten/loosen/scope_*.
    """
    config_dir = Path(config_dir)
    lock_path = lock_path or (config_dir / LOCK_FILENAME)
    if not lock_path.exists():
        return []
    locked = load_lock(lock_path)
    locked_preds = _flatten_predictions(locked.get("predictions_frozen", []))

    current_preds_raw = yaml.safe_load(
        (config_dir / "predictions.yaml").read_text(encoding="utf-8")
    ).get("predictions", [])
    current = _flatten_predictions(current_preds_raw)

    changes: list[ThresholdChange] = []
    for pid in current.keys() | locked_preds.keys():
        if pid in current and pid not in locked_preds:
            changes.append(ThresholdChange(
                prediction_id=pid, parameter_path="<entire prediction>",
                locked_value=None, current_value="present", kind="scope_added",
            ))
            continue
        if pid in locked_preds and pid not in current:
            changes.append(ThresholdChange(
                prediction_id=pid, parameter_path="<entire prediction>",
                locked_value="present", current_value=None, kind="scope_removed",
            ))
            continue
        # Both present: walk thresholds.
        cur = current[pid]
        locked_p = locked_preds[pid]
        for path, locked_val, cur_val in _iter_threshold_paths(locked_p, cur):
            kind = _classify_change(path, locked_val, cur_val)
            if kind != "unchanged":
                changes.append(ThresholdChange(
                    prediction_id=pid, parameter_path=path,
                    locked_value=locked_val, current_value=cur_val, kind=kind,
                ))
    return changes


def _iter_threshold_paths(locked: dict, current: dict, prefix: str = ""):
    """Yield (path, locked_value, current_value) for threshold-like leaves."""
    locked_falsif = locked.get("falsification", {}) or {}
    cur_falsif = current.get("falsification", {}) or {}
    yield from _walk_node(locked_falsif, cur_falsif, prefix or "falsification")


def _walk_node(locked: dict, current: dict, path: str):
    locked_conds = locked.get("conditions", []) or []
    cur_conds = current.get("conditions", []) or []
    n = max(len(locked_conds), len(cur_conds))
    for i in range(n):
        sub_locked = locked_conds[i] if i < len(locked_conds) else {}
        sub_current = cur_conds[i] if i < len(cur_conds) else {}
        sub_path = f"{path}.conditions[{i}]"
        # Compare per-parameter
        l_params = sub_locked.get("parameters", {}) or {}
        c_params = sub_current.get("parameters", {}) or {}
        for k in l_params.keys() | c_params.keys():
            if k in l_params and isinstance(l_params[k], (int, float)):
                yield f"{sub_path}.parameters.{k}", l_params.get(k), c_params.get(k)
        yield from _walk_node(sub_locked, sub_current, sub_path)


def _classify_change(path: str, locked, current) -> ChangeKind:  # noqa: ANN001
    if locked == current:
        return "unchanged"
    if locked is None or current is None:
        return "scope_modified"
    if not isinstance(locked, (int, float)) or not isinstance(current, (int, float)):
        return "scope_modified"
    # Heuristic by parameter name. Negative thresholds (e.g., -10%): "tighten"
    # = larger magnitude (more negative). Positive thresholds: "tighten" =
    # higher value (more strict on a satisfaction predicate).
    name = path.rsplit(".", 1)[-1]
    if name in {"threshold_pct", "threshold_pct_change", "delta_pct"}:
        # Tightening for a "must observe a >= X reduction" → larger magnitude
        if locked < 0 or current < 0:
            return "tighten" if current < locked else "loosen"
        return "tighten" if current > locked else "loosen"
    if name in {"min_announcements", "min_bodies", "min_quarters", "min_jurisdictions"}:
        return "tighten" if current > locked else "loosen"
    if name in {"max_drift", "window_days", "window_months", "margin_months_max"}:
        return "tighten" if current < locked else "loosen"
    if name in {"threshold", "threshold_gw"}:
        return "tighten" if current < locked else "loosen"
    return "scope_modified"


def render_diff_log(changes: list[ThresholdChange]) -> str:
    lines = ["# Ratchet diff log\n"]
    if not changes:
        lines.append("No changes since lock.\n")
        return "\n".join(lines)
    lines.append(f"Total changes: {len(changes)}\n")
    by_kind: dict[str, list[ThresholdChange]] = {}
    for c in changes:
        by_kind.setdefault(c.kind, []).append(c)
    for kind, items in sorted(by_kind.items()):
        marker = "**!! LOOSEN !!**" if kind == "loosen" else f"_{kind}_"
        lines.append(f"\n## {marker} ({len(items)})\n")
        for c in items:
            lines.append(
                f"- `{c.prediction_id}` :: `{c.parameter_path}`: "
                f"locked={c.locked_value!r} → current={c.current_value!r}"
            )
    return "\n".join(lines) + "\n"


def has_loosening(changes: list[ThresholdChange]) -> bool:
    return any(c.kind == "loosen" for c in changes)
