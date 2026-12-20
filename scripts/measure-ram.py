"""Misst den echten RAM-Verbrauch von ZENEX AGENT und prueft das 8-GB-Ziel."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from zenex.ram_guard import apply_low_ram_defaults, can_load_local_model, measure_memory  # noqa: E402
from zenex.windows_env import detect_windows_tools  # noqa: E402


def main() -> int:
    apply_low_ram_defaults()
    report = measure_memory(force=True)
    ok_2b, reason_2b = can_load_local_model(2200)
    ok_8b, reason_8b = can_load_local_model(6000)

    payload = {
        "ram_report": report.__dict__,
        "model_checks": {
            "local_2b_q4 (~2.2 GB)": {"allowed": ok_2b, "reason": reason_2b},
            "local_8b_q4 (~6.0 GB)": {"allowed": ok_8b, "reason": reason_8b},
        },
        "windows_tools_summary": {
            k: v.get("available") if isinstance(v, dict) else v
            for k, v in detect_windows_tools().items()
        },
    }
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0 if report.total_process_rss_mb <= report.budget_mb else 1


if __name__ == "__main__":
    raise SystemExit(main())
