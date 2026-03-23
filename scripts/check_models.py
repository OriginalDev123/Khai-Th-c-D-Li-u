"""
Unit Test: Kiểm tra file .pkl có hợp lệ trước khi khởi chạy app
=================================================================

Cách sử dụng:
    python scripts/check_models.py

Hoặc chạy trực tiếp từ thư mục api:
    cd api && python test_model_loader.py
"""

import os
import sys
import joblib
import pickle
from pathlib import Path
from typing import Tuple, List, Dict, Any

# Thêm thư mục api vào path để import model_loader
PROJECT_ROOT = Path(__file__).parent.parent.resolve()
API_DIR = PROJECT_ROOT / "api"
sys.path.insert(0, str(API_DIR))


# ============================================================================
# 1. VALIDATION FUNCTIONS
# ============================================================================

def validate_pkl_file(file_path: Path) -> Tuple[bool, str, Dict[str, Any]]:
    """
    Kiểm tra toàn diện một file .pkl.
    Trả về (is_valid, message, details_dict).
    """
    details = {
        "path": str(file_path),
        "exists": False,
        "size_bytes": 0,
        "size_kb": 0,
        "is_valid_pickle": False,
        "loaded_type": None,
        "has_predict_method": False,
        "dict_keys": [],
        "n_estimators": None,
        "n_features": None,
        "errors": [],
    }

    # 1. Check existence
    if not file_path.exists():
        details["errors"].append("File does not exist")
        return False, f"❌ File not found: {file_path}", details

    details["exists"] = True

    # 2. Check file stats
    stat = file_path.stat()
    details["size_bytes"] = stat.st_size
    details["size_kb"] = round(stat.st_size / 1024, 2)

    if stat.st_size == 0:
        details["errors"].append("File is empty (0 bytes)")
        return False, "❌ File is empty!", details

    if stat.st_size < 500:
        details["errors"].append(f"File too small ({stat.st_size} bytes)")
        return False, f"⚠️  File suspiciously small ({stat.st_size} bytes)", details

    # 3. Check pickle magic bytes
    try:
        with open(file_path, "rb") as f:
            magic = f.read(2)
        if magic not in (b'\x80\x03', b'\x80\x04', b'\x80\x05'):
            details["errors"].append(f"Unknown pickle magic: {magic.hex()}")
            return False, f"⚠️  Unknown pickle format: {magic.hex()}", details
        details["is_valid_pickle"] = True
    except Exception as e:
        details["errors"].append(f"Cannot read magic bytes: {e}")
        return False, f"❌ Cannot read file: {e}", details

    # 4. Try to load with pickle (low-level, no sklearn needed)
    try:
        with open(file_path, "rb") as f:
            obj = pickle.load(f)
        details["loaded_type"] = type(obj).__name__
    except Exception as e:
        details["errors"].append(f"pickle.load failed: {e}")
        return False, f"❌ pickle.load FAILED: {e}", details

    # 5. Check if it's a valid sklearn model
    if hasattr(obj, 'predict'):
        details["has_predict_method"] = True

    if hasattr(obj, 'n_estimators'):
        details["n_estimators"] = obj.n_estimators

    if hasattr(obj, 'n_features_in_'):
        details["n_features"] = obj.n_features_in_

    # 6. Check if it's a dict with expected keys
    if isinstance(obj, dict):
        details["dict_keys"] = list(obj.keys())
        if "model" in obj and hasattr(obj["model"], "predict"):
            details["has_predict_method"] = True
        if "feature_columns" in obj:
            details["n_features"] = len(obj.get("feature_columns", []))

    # 7. Try joblib.load for full compatibility test
    try:
        obj2 = joblib.load(file_path)
        # Cross-validate with pickle version
        if type(obj2).__name__ != details["loaded_type"]:
            details["errors"].append(
                f"Type mismatch: pickle says '{details['loaded_type']}', "
                f"joblib says '{type(obj2).__name__}'"
            )
    except Exception as e:
        details["errors"].append(f"joblib.load FAILED: {e}")
        return False, f"❌ joblib.load FAILED: {e}", details

    if details["errors"]:
        warning = "⚠️  Loaded with warnings: " + "; ".join(details["errors"])
        return True, f"✅ {warning}", details

    return True, "✅ PASSED", details


def check_all_models() -> List[Dict[str, Any]]:
    """
    Kiểm tra tất cả model files mà app cần.
    """
    models_to_check = [
        ("flight_model.pkl", "Price prediction model", True),
        ("delay_model.pkl", "Delay prediction model", False),
        ("label_encoders.pkl", "Label encoders", False),
    ]

    results = []

    # Tìm kiếm trong nhiều thư mục
    search_dirs = [
        API_DIR,
        API_DIR / "models",
        PROJECT_ROOT / "models",
        PROJECT_ROOT,
    ]

    for filename, description, required in models_to_check:
        print(f"\n{'='*70}")
        print(f"📋 {description}: {filename}")
        print(f"{'='*70}")

        found = False
        for search_dir in search_dirs:
            candidate = search_dir / filename
            if candidate.exists():
                print(f"\n   Found at: {candidate}")
                is_valid, msg, details = validate_pkl_file(candidate)
                print(f"   Result: {msg}")

                if is_valid:
                    print(f"   Type: {details['loaded_type']}")
                    if details['n_estimators']:
                        print(f"   n_estimators: {details['n_estimators']}")
                    if details['n_features']:
                        print(f"   n_features: {details['n_features']}")
                    if details['dict_keys']:
                        print(f"   Dict keys: {details['dict_keys']}")
                    print(f"   Size: {details['size_kb']} KB")
                else:
                    print(f"   💡 Suggestion: Run 'python scripts/train.py' to generate this file")

                results.append({
                    "filename": filename,
                    "description": description,
                    "required": required,
                    "found": True,
                    "valid": is_valid,
                    "path": str(candidate),
                    "details": details,
                })
                found = True
                break

        if not found:
            print(f"\n   ❌ NOT FOUND in any location:")
            for d in search_dirs:
                print(f"      - {d}")
            print(f"   💡 Run: python scripts/train.py")
            results.append({
                "filename": filename,
                "description": description,
                "required": required,
                "found": False,
                "valid": False,
                "path": None,
                "details": {},
            })

    return results


def print_summary(results: List[Dict[str, Any]]):
    """In tổng kết kiểm tra."""
    print(f"\n{'='*70}")
    print("📊 SUMMARY")
    print(f"{'='*70}")

    all_ok = True
    for r in results:
        status_icon = "✅" if r["valid"] else ("⚠️" if r["found"] else "❌")
        required_tag = " [REQUIRED]" if r["required"] else " [OPTIONAL]"

        print(f"  {status_icon} {r['filename']}{required_tag}")
        if r["found"]:
            print(f"      Path: {r['path']}")
            if r["details"].get("size_kb"):
                print(f"      Size: {r['details']['size_kb']} KB")
        else:
            print(f"      💡 Run: python scripts/train.py")

        if r["required"] and not r["valid"]:
            all_ok = False

    print(f"\n{'='*70}")
    if all_ok:
        print("✅ ALL CHECKS PASSED — Ready to start the app!")
    else:
        print("❌ SOME CHECKS FAILED")
        print("   App will start but may use mock predictions.")
        print("   To fix: python scripts/train.py")
    print(f"{'='*70}\n")


# ============================================================================
# 2. MAIN
# ============================================================================

if __name__ == "__main__":
    print("="*70)
    print("FLIGHT MODEL VALIDATION SUITE")
    print(f"   Project root: {PROJECT_ROOT}")
    print(f"   API directory: {API_DIR}")
    print("="*70)

    results = check_all_models()
    print_summary(results)

    # Exit code: 0 if all required models are valid, 1 otherwise
    all_required_valid = all(
        r["valid"] for r in results if r["required"]
    )
    sys.exit(0 if all_required_valid else 1)
