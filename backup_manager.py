# utils/backup_manager.py
from __future__ import annotations

import json
import shutil
import sqlite3
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Optional, Tuple

try:
    from config import SETTINGS, DB_PATH as CONFIG_DB_PATH, BASE_DIR as CONFIG_BASE_DIR, save_settings
    BASE_DIR = Path(CONFIG_BASE_DIR)
    DB_PATH = Path(CONFIG_DB_PATH)
except Exception:
    BASE_DIR = Path(__file__).resolve().parent.parent
    DB_PATH = BASE_DIR / "database" / "saraf.db"
    SETTINGS = {}
    save_settings = None


def _timestamp() -> str:
    return datetime.now().strftime("%Y-%m-%d_%H-%M-%S")


def _default_backup_dir() -> Path:
    return BASE_DIR / "backups"


def _safe_mkdir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def _copy_database_safely(dest_db: Path) -> None:
    _safe_mkdir(dest_db.parent)
    src = dst = None
    try:
        src = sqlite3.connect(str(DB_PATH), timeout=30)
        src.execute("PRAGMA busy_timeout = 30000")
        try:
            src.execute("PRAGMA wal_checkpoint(PASSIVE)")
        except Exception:
            pass
        dst = sqlite3.connect(str(dest_db), timeout=30)
        with dst:
            src.backup(dst)
        check = dst.execute("PRAGMA integrity_check").fetchone()
        if not check or str(check[0]).lower() != "ok":
            raise ValueError("بکاپ ساخته شد اما بررسی سلامت آن موفق نبود.")
    finally:
        if dst is not None:
            dst.close()
        if src is not None:
            src.close()


def _validate_sqlite_database(path: Path) -> None:
    if not path.is_file() or path.stat().st_size == 0:
        raise ValueError("فایل دیتابیس بکاپ خالی یا موجود نیست.")
    connection = sqlite3.connect(str(path), timeout=10)
    try:
        result = connection.execute("PRAGMA integrity_check").fetchone()
        if not result or str(result[0]).lower() != "ok":
            raise ValueError(f"دیتابیس بکاپ سالم نیست: {result[0] if result else 'unknown'}")
    finally:
        connection.close()


def _safe_extract_zip(zf: zipfile.ZipFile, destination: Path) -> None:
    destination = destination.resolve()
    for member in zf.infolist():
        target = (destination / member.filename).resolve()
        if target != destination and destination not in target.parents:
            raise ValueError("فایل بکاپ دارای مسیر غیرمجاز است.")
    zf.extractall(destination)


def _add_if_exists(zf: zipfile.ZipFile, source: Path, arcname: str) -> None:
    if source.exists():
        if source.is_file():
            zf.write(source, arcname)
        elif source.is_dir():
            for p in source.rglob("*"):
                if p.is_file():
                    zf.write(p, str(Path(arcname) / p.relative_to(source)))


def cleanup_old_backups(backup_dir: Path, keep_last: int = 10) -> None:
    try:
        keep_last = int(keep_last or 10)
        files = sorted(backup_dir.glob("SEDIQI_Backup_*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)
        for old in files[keep_last:]:
            try:
                old.unlink()
            except Exception:
                pass
    except Exception:
        pass


def create_local_backup(backup_dir: Optional[str] = None, keep_last: int = 10) -> Tuple[bool, str]:
    try:
        target_dir = Path(backup_dir or SETTINGS.get("backup_path") or SETTINGS.get("backup_local_path") or _default_backup_dir())
        _safe_mkdir(target_dir)

        backup_file = target_dir / f"SEDIQI_Backup_{_timestamp()}.zip"
        temp_dir = target_dir / f"_temp_backup_{_timestamp()}"
        _safe_mkdir(temp_dir)

        temp_db = temp_dir / "database.db"
        if DB_PATH.exists():
            _copy_database_safely(temp_db)

        manifest = {
            "app": "SEDIQI Finance Pro",
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "type": "local",
            "future_ready": {"network": True, "cloud": True},
        }
        manifest_path = temp_dir / "manifest.json"
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

        if not temp_db.exists():
            raise FileNotFoundError("دیتابیس برای بکاپ پیدا نشد.")
        _validate_sqlite_database(temp_db)

        with zipfile.ZipFile(backup_file, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            _add_if_exists(zf, temp_db, "database.db")
            _add_if_exists(zf, manifest_path, "manifest.json")
            _add_if_exists(zf, BASE_DIR / "config.json", "config.json")
            _add_if_exists(zf, BASE_DIR / "settings.json", "settings.json")
            _add_if_exists(zf, BASE_DIR / "assets", "assets")

        shutil.rmtree(temp_dir, ignore_errors=True)
        cleanup_old_backups(target_dir, keep_last)
        return True, str(backup_file)
    except Exception as e:
        return False, f"خطا در ساخت بکاپ: {e}"


def restore_backup(backup_file: str, make_pre_restore_backup: bool = True) -> Tuple[bool, str]:
    try:
        backup_path = Path(backup_file)
        if not backup_path.exists():
            return False, "فایل بکاپ پیدا نشد."

        restore_base = Path(SETTINGS.get("backup_path") or SETTINGS.get("backup_local_path") or _default_backup_dir())
        if make_pre_restore_backup:
            create_local_backup(str(restore_base / "before_restore"), keep_last=5)

        temp_dir = restore_base / f"_restore_{_timestamp()}"
        _safe_mkdir(temp_dir)

        if not zipfile.is_zipfile(backup_path):
            return False, "فایل انتخاب‌شده بکاپ ZIP معتبر نیست."

        with zipfile.ZipFile(backup_path, "r") as zf:
            _safe_extract_zip(zf, temp_dir)

        db_file = temp_dir / "database.db"
        if not db_file.exists():
            raise ValueError("فایل database.db داخل بکاپ وجود ندارد.")
        _validate_sqlite_database(db_file)

        _safe_mkdir(DB_PATH.parent)
        staged_db = DB_PATH.with_suffix(DB_PATH.suffix + ".restore")
        shutil.copy2(db_file, staged_db)
        _validate_sqlite_database(staged_db)
        staged_db.replace(DB_PATH)

        for fname in ["config.json", "settings.json"]:
            f = temp_dir / fname
            if f.exists():
                shutil.copy2(f, BASE_DIR / fname)

        assets = temp_dir / "assets"
        if assets.exists():
            dest = BASE_DIR / "assets"
            if dest.exists():
                shutil.rmtree(dest, ignore_errors=True)
            shutil.copytree(assets, dest)

        shutil.rmtree(temp_dir, ignore_errors=True)
        return True, "بکاپ بازیابی شد. برنامه را ببند و دوباره باز کن."
    except Exception as e:
        return False, f"خطا در بازیابی بکاپ: {e}"


def is_auto_backup_due() -> bool:
    try:
        if not SETTINGS.get("auto_backup_enabled", False):
            return False
        last = SETTINGS.get("auto_backup_last", "")
        freq = SETTINGS.get("auto_backup_frequency", "daily")
        if not last:
            return True
        diff = datetime.now() - datetime.fromisoformat(last)
        return (freq == "daily" and diff.days >= 1) or (freq == "weekly" and diff.days >= 7) or (freq == "monthly" and diff.days >= 30)
    except Exception:
        return True


def run_auto_backup_if_due() -> Tuple[bool, str]:
    if not is_auto_backup_due():
        return False, "زمان بکاپ خودکار نرسیده است."
    ok, msg = create_local_backup(SETTINGS.get("backup_path") or SETTINGS.get("backup_local_path"), int(SETTINGS.get("backup_keep_last", 10) or 10))
    if ok:
        try:
            SETTINGS["auto_backup_last"] = datetime.now().isoformat(timespec="seconds")
            if save_settings:
                save_settings(SETTINGS)
        except Exception:
            pass
    return ok, msg


def create_network_backup() -> Tuple[bool, str]:
    return False, "بکاپ شبکه فعلاً غیرفعال است؛ ساختار آماده است."


def create_cloud_backup() -> Tuple[bool, str]:
    return False, "بکاپ آنلاین فعلاً غیرفعال است؛ ساختار آماده است."
