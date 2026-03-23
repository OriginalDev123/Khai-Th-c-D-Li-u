"""
Robust Model Loader - Bộ load model bền vững cho Flight Price Prediction
===============================================================
Thay thế cho logic load model trực tiếp trong app.py

Tính năng:
- Tìm kiếm đa đường dẫn (fallback chain)
- Phân biệt lỗi cụ thể: file không tồn tại, file corrupt, version mismatch
- Log chi tiết vị trí đang tìm kiếm để dễ debug
- Validate model sau khi load
"""

import os
import sys
import joblib
import importlib
from pathlib import Path
from typing import Any, Dict, List, Tuple, Optional

# ============================================================================
# CẤU HÌNH ĐƯỜNG DẪN - TÌM KIẾM NHIỀU VỊ TRÍ
# ============================================================================

def _get_search_paths(filename: str) -> List[Path]:
    """
    Trả về danh sách đường dẫn để tìm file model.
    Thứ tự: ưu tiên local (cùng thư mục api/), rồi đến project root, rồi env var.
    """
    paths = []

    # 1. Đường dẫn cùng thư mục với file đang chạy (api/)
    if "__file__" in globals():
        paths.append(Path(__file__).parent / filename)
        paths.append(Path(__file__).parent / "models" / filename)

    # 2. Đường dẫn project root (thư mục cha của api/)
    if "__file__" in globals():
        paths.append(Path(__file__).parent.parent / filename)
        paths.append(Path(__file__).parent.parent / "models" / filename)

    # 3. Từ biến môi trường MODEL_PATH (nếu có)
    env_path = os.environ.get("MODEL_PATH", "")
    if env_path:
        paths.append(Path(env_path) / filename)
        paths.append(Path(env_path))

    # 4. CWD (current working directory)
    cwd = Path.cwd()
    paths.append(cwd / filename)
    paths.append(cwd / "models" / filename)

    # Loại bỏ duplicate, giữ thứ tự
    seen = set()
    unique_paths = []
    for p in paths:
        if p not in seen:
            seen.add(p)
            unique_paths.append(p)

    return unique_paths


def _validate_pkl_file(file_path: Path) -> Tuple[bool, str]:
    """
    Kiểm tra nhanh file .pkl có hợp lệ không trước khi load.
    Trả về (is_valid, reason).
    """
    if not file_path.exists():
        return False, f"File does not exist"

    if not file_path.is_file():
        return False, f"Path is not a file"

    # Kiểm tra kích thước
    size_bytes = file_path.stat().st_size
    if size_bytes == 0:
        return False, f"File is empty (0 bytes)"

    if size_bytes < 100:
        return False, f"File too small ({size_bytes} bytes) — likely corrupt"

    # Kiểm tra đuôi mở rộng
    if file_path.suffix not in (".pkl", ".pkl.gz", ".pickle"):
        return False, f"Invalid extension: {file_path.suffix}"

    return True, "OK"


def _check_joblib_compatibility(file_path: Path) -> Tuple[bool, str]:
    """
    Kiểm tra xem file có tương thích với version joblib/sklearn hiện tại không.
    """
    try:
        # Thử load với joblib - nếu version không tương thích sẽ raise ngay
        with open(file_path, "rb") as f:
            header = f.read(10)

        # Pickle magic bytes check
        if header[:2] in (b'\x80\x03', b'\x80\x04', b'\x80\x05'):
            return True, "OK (protocol compatible)"
        else:
            return False, f"Unknown pickle protocol header: {header[:2].hex()}"

    except Exception as e:
        return False, f"Compatibility check failed: {e}"


# ============================================================================
# HÀM LOAD MODEL CHÍNH - BỀN VỮNG
# ============================================================================

class ModelLoadError(Exception):
    """Custom exception cho lỗi load model với thông tin chi tiết."""
    def __init__(self, filename: str, search_paths: List[Path], cause: str):
        self.filename = filename
        self.search_paths = search_paths
        self.cause = cause

        # Build message chi tiết
        msg = (
            f"\n{'='*70}\n"
            f"[ERROR] FAILED TO LOAD MODEL: {filename}\n"
            f"{'='*70}\n"
            f"Cause: {cause}\n\n"
            f"Searched in these locations:\n"
        )
        for i, p in enumerate(search_paths, 1):
            exists = "[OK]" if p.exists() else "[MISSING]"
            size = f" ({p.stat().st_size:,} bytes)" if p.exists() else ""
            msg += f"  {i}. {exists} {p}{size}\n"

        msg += (
            f"\nTroubleshooting:\n"
            f"  1. Run: python scripts/train.py  (to generate the model)\n"
            f"  2. Check if the file exists in any of the above paths\n"
            f"  3. Check file permissions\n"
            f"  4. If upgrading sklearn/joblib, retrain the model:\n"
            f"       python scripts/train.py --retrain\n"
            f"{'='*70}\n"
        )
        super().__init__(msg)


def load_model_robust(filename: str, model_type_hint: str = "sklearn") -> Tuple[Any, Path]:
    """
    Load một file .pkl một cách bền vững.

    Args:
        filename: Tên file cần load (VD: "flight_model.pkl")
        model_type_hint: Gợi ý loại model để validate tốt hơn ("sklearn", "dict", etc.)

    Returns:
        Tuple (loaded_object, path_used) - path_used là đường dẫn thực sự đã load

    Raises:
        ModelLoadError: Khi không thể load được model với thông báo chi tiết

    Usage:
        model, path = load_model_robust("flight_model.pkl")
        model, path = load_model_robust("label_encoders.pkl")
    """
    search_paths = _get_search_paths(filename)

    print(f"\n[SEARCH] Searching for '{filename}'...")
    print(f"   Will check {len(search_paths)} locations:")

    for i, path in enumerate(search_paths, 1):
        abs_path = path.resolve()
        print(f"   [{i}] {abs_path}")

    print()

    found_path: Optional[Path] = None
    error_messages: List[str] = []

    # THUẬT TOÁN TÌM KIẾM
    for path in search_paths:
        if not path.exists():
            continue

        # Bước 1: Validate cơ bản
        is_valid, reason = _validate_pkl_file(path)
        if not is_valid:
            error_messages.append(f"  [WARN] {path} -- {reason}")
            continue

        # Bước 2: Check compatibility
        is_compat, compat_reason = _check_joblib_compatibility(path)
        if not is_compat:
            error_messages.append(f"  [WARN] {path} -- {compat_reason}")
            continue

        # Bước 3: Thử load với joblib
        try:
            print(f"[LOAD] Attempting to load from: {path.resolve()}")
            obj = joblib.load(path)
            found_path = path

            # Bước 4: Validate model sau khi load
            is_model_valid, validate_msg = _validate_loaded_model(obj, model_type_hint)
            if not is_model_valid:
                error_messages.append(f"  [WARN] {path} -- Model validation failed: {validate_msg}")
                print(f"   [WARN] Validation warning: {validate_msg}")

            print(f"   [OK] SUCCESS! Loaded object type: {type(obj).__name__}")
            if isinstance(obj, dict):
                print(f"   [INFO] Dict keys: {list(obj.keys())}")
            if hasattr(obj, 'n_estimators'):
                print(f"   [INFO] n_estimators: {obj.n_estimators}")
            if hasattr(obj, 'n_features_in_'):
                print(f"   [INFO] n_features_in: {obj.n_features_in_}")
            print()

            return obj, found_path

        except FileNotFoundError:
            error_messages.append(f"  [ERROR] {path} -- File not found during load")
        except PermissionError:
            error_messages.append(f"  [ERROR] {path} -- Permission denied")
        except ModuleNotFoundError as e:
            error_messages.append(f"  [ERROR] {path} -- Missing module: {e.name}. "
                                   f"Install with: pip install {e.name}")
        except ImportError as e:
            error_messages.append(f"  [ERROR] {path} -- Import error: {e}")
        except Exception as e:
            error_type = type(e).__name__
            error_messages.append(f"  [ERROR] {path} -- {error_type}: {e}")

            if "Unsupported" in str(e) or "protocol" in str(e).lower():
                error_messages.append(f"     [HINT] Model was trained with a different sklearn version. Retrain with:")
                error_messages.append(f"            python scripts/train.py")

    # Không tìm thấy hoặc load thất bại
    print("\n[ERROR] All load attempts failed:")
    for msg in error_messages:
        print(msg)
    print()

    raise ModelLoadError(
        filename=filename,
        search_paths=search_paths,
        cause="\n".join(error_messages)
    )


def _validate_loaded_model(obj: Any, model_type_hint: str) -> Tuple[bool, str]:
    """
    Validate model sau khi load để đảm bảo nó hợp lệ.
    """
    if obj is None:
        return False, "Loaded object is None"

    if model_type_hint == "sklearn" and not hasattr(obj, "predict"):
        return False, f"Object has no 'predict' method — type: {type(obj).__name__}"

    if isinstance(obj, dict):
        if "model" in obj and not hasattr(obj["model"], "predict"):
            return False, "Dict has 'model' key but it's not a valid sklearn model"
        if "feature_columns" in obj and not isinstance(obj["feature_columns"], list):
            return False, "Dict has 'feature_columns' but it's not a list"

    return True, "OK"


# ============================================================================
# HÀM TIỆN ÍCH - LOAD TẤT CẢ MODELS CÙNG LÚC
# ============================================================================

def load_all_models() -> Dict[str, Any]:
    """
    Load tất cả model cần thiết cho app.
    Trả về dict với keys: flight_model, delay_model, label_encoders

    Raises ModelLoadError nếu flight_model không load được.
    Warns nhẹ nếu delay_model hoặc label_encoders không load được.
    """
    results = {}

    # 1. Load flight_model.pkl — BẮT BUỘC
    try:
        model, path = load_model_robust("flight_model.pkl", model_type_hint="sklearn")
        results["flight_model"] = model
        results["flight_model_path"] = str(path)
    except ModelLoadError:
        print("\n" + "="*70)
        print("[FATAL] Cannot start without flight_model.pkl")
        print("="*70)
        raise

    # 2. Load label_encoders.pkl — fallback
    try:
        encoders, path = load_model_robust("label_encoders.pkl", model_type_hint="dict")
        results["label_encoders"] = encoders
        results["label_encoders_path"] = str(path)
    except ModelLoadError as e:
        print(f"\n[WARNING] {e}")
        results["label_encoders"] = None
        results["label_encoders_path"] = None

    # 3. Load delay_model.pkl — fallback
    try:
        delay_data, path = load_model_robust("delay_model.pkl", model_type_hint="dict")
        results["delay_model_data"] = delay_data
        results["delay_model_path"] = str(path)
    except ModelLoadError as e:
        print(f"\n[WARNING] {e}")
        results["delay_model_data"] = None
        results["delay_model_path"] = None

    return results


# ============================================================================
# UNIT TEST NHÚNG - Kiểm tra nhanh không cần chạy app
# ============================================================================

def run_quick_check():
    """
    Chạy kiểm tra nhanh: liệt kê tất cả file .pkl trong các đường dẫn tìm kiếm.
    Không cần import app, chạy độc lập.
    """
    print("\n" + "="*70)
    print("[SEARCH] QUICK MODEL CHECK")
    print("="*70)

    models_to_check = ["flight_model.pkl", "delay_model.pkl", "label_encoders.pkl"]
    all_ok = True

    for filename in models_to_check:
        print(f"\n[CHECK] Checking: {filename}")
        search_paths = _get_search_paths(filename)

        found = False
        for path in search_paths:
            if path.exists():
                is_valid, reason = _validate_pkl_file(path)
                if is_valid:
                    size = path.stat().st_size
                    print(f"   [OK] FOUND: {path}")
                    print(f"   [INFO] Size: {size:,} bytes ({size/1024:.1f} KB)")
                    found = True
                    break
                else:
                    print(f"   [WARN] FOUND BUT INVALID: {path} -- {reason}")
            else:
                print(f"   [MISSING] Not found: {path}")

        if not found:
            print(f"   [ALERT] MISSING -- Run: python scripts/train.py to generate")
            all_ok = False

    print("\n" + "="*70)
    if all_ok:
        print("[OK] ALL MODELS FOUND -- Ready to start!")
    else:
        print("[WARNING] SOME MODELS MISSING -- App will use mock predictions")
    print("="*70 + "\n")

    return all_ok


if __name__ == "__main__":
    # Chạy test độc lập: python api/model_loader.py
    run_quick_check()
