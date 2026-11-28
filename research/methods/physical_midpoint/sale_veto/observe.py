"""Capture sale-only volumes with the verified two-sided gate observer and server clock."""
import sys
from pathlib import Path
import importlib.util

HERE = Path(__file__).resolve().parent
SOURCES = HERE.parent / "position_veto"


def observer():
    """Configure the original read-only observer for this separately registered cohort."""
    spec = importlib.util.spec_from_file_location("september_observer", SOURCES / "observe.py")
    engine = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(engine)
    engine.HERE = HERE
    engine.DEST = engine.DATA / "sale-veto"
    save = engine.save

    def store(file, obj):
        if "decisions" in obj:
            for item in obj["decisions"]:
                sale = item["active"] and item["predicted_signed_mwh"] < 0
                buy = item["active"] and item["predicted_signed_mwh"] > 0
                item["sale_only"] = [6, 3 if sale else 6]
                item["buy_only"] = [3 if buy else 6, 6]
                item["sale_balanced"] = [4.5, 4.5] if sale else [6, 6]
                item["sale_inverted"] = [3, 6] if sale else [6, 6]
        save(file, obj)

    engine.save = store
    return engine


if __name__ == "__main__":
    observer().run()
