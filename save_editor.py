#!/usr/bin/env python3
"""
Guildrun Demo 存檔編輯工具

直接讀寫 MessagePack 格式的存檔,繞過運行時反射。
- Profile 存檔:跨 Run 進度(等級、XP、BonusTokens 等)
- Run 存檔:當前 Run 資料(章節、HP、金幣等)
"""
import argparse
import json
import shutil
import struct
import sys
from pathlib import Path
from typing import Any

try:
    import msgpack
except ImportError:
    print("請先: pip install msgpack")
    sys.exit(1)

try:
    from rich.console import Console
    from rich.table import Table
    from rich import print as rprint
    HAS_RICH = True
except ImportError:
    HAS_RICH = False
    print("(未安裝 rich,使用簡單輸出)")

console = Console() if HAS_RICH else None

# 預設存檔路徑
DEFAULT_SAVE_DIR = Path.home() / "AppData/LocalLow/Leyline/Guildrun/Saves/steam-76561198841833073"


def find_save_dir() -> Path | None:
    """自動找存檔目錄"""
    base = Path.home() / "AppData/LocalLow/Leyline/Guildrun/Saves"
    if not base.exists():
        return None
    # 找 steam-XXXX 子目錄
    for sub in base.iterdir():
        if sub.is_dir() and sub.name.startswith("steam-"):
            return sub
    return None


def backup(file: Path) -> Path:
    """備份檔案"""
    bak = file.with_suffix(file.suffix + ".bak")
    shutil.copy2(file, bak)
    return bak


def read_msgpack(file: Path) -> Any:
    """讀取 MessagePack 檔案(自動解碼 Payload 內層)"""
    with file.open("rb") as f:
        data = msgpack.unpack(f, raw=False, strict_map_key=False)
    # 自動解碼 Run 檔案的 Payload 內層
    if isinstance(data, dict) and "Payload" in data and isinstance(data["Payload"], bytes):
        try:
            inner = msgpack.unpackb(data["Payload"], raw=False, strict_map_key=False)
            if isinstance(inner, dict):
                data["Payload (decoded)"] = inner
        except Exception as e:
            print(f"⚠ 無法解碼 Payload: {e}")
    return data


def write_msgpack(file: Path, data: Any) -> None:
    """寫入 MessagePack 檔案(自動重新編碼 Payload)"""
    # 如果有解碼過的 Payload,重新編碼
    if isinstance(data, dict) and "Payload (decoded)" in data:
        decoded = data.pop("Payload (decoded)")
        if isinstance(decoded, dict):
            data["Payload"] = msgpack.packb(decoded, use_bin_type=True)
    with file.open("wb") as f:
        msgpack.pack(data, f, use_bin_type=True)


def show_profile(data: dict) -> None:
    """顯示 Profile 內容"""
    if not HAS_RICH:
        print(json.dumps(data, indent=2, default=str, ensure_ascii=False))
        return

    table = Table(title="📋 Profile 存檔(跨 Run 進度)")
    table.add_column("欄位", style="cyan")
    table.add_column("值", style="green")
    table.add_column("說明", style="dim")

    field_names = {
        "Progression": "進度資料",
        "CurrentStreakLeaderboardVersion": "天梯版本",
        "CurrentDemoStreakLeaderboardVersion": "試玩天梯版本",
        "MetaProgressionVersion": "Meta 進度版本",
        "TotalStartedRuns": "開始 Run 數",
        "TotalRunsBeaten": "通關 Run 數",
        "HighestDifficultyBeaten": "最高通關難度",
        "BonusTokens": "Bonus 代幣",
        "CurrentXP": "目前 XP",
        "CurrentLevel": "目前等級",
    }

    if "Progression" in data:
        prog = data["Progression"]
        for k, v in prog.items():
            if isinstance(v, (dict, list)):
                v = f"{type(v).__name__}({len(v)})"
            table.add_row(k, str(v)[:60], field_names.get(k, ""))
    else:
        for k, v in data.items():
            if isinstance(v, (dict, list)):
                v = f"{type(v).__name__}({len(v)})"
            table.add_row(k, str(v)[:60], "")

    console.print(table)


def show_run(data: dict) -> None:
    """顯示 Run 內容(摘要)"""
    if not HAS_RICH:
        print(json.dumps(data, indent=2, default=str, ensure_ascii=False))
        return

    table = Table(title="📋 Run 存檔(當前 Run 資料)")
    table.add_column("欄位", style="cyan")
    table.add_column("值", style="green")

    for k, v in data.items():
        if isinstance(v, dict):
            v = f"{{...}}({len(v)} keys)"
        elif isinstance(v, list):
            v = f"[...] ({len(v)} items)"
        elif isinstance(v, bytes):
            v = f"<bytes {len(v)}>"
        table.add_row(k, str(v)[:80])

    console.print(table)


def find_in_dict(data: Any, key: str) -> tuple[bool, Any]:
    """遞迴找 key"""
    if isinstance(data, dict):
        if key in data:
            return True, data[key]
        for v in data.values():
            found, val = find_in_dict(v, key)
            if found:
                return True, val
    elif isinstance(data, list):
        for v in data:
            found, val = find_in_dict(v, key)
            if found:
                return True, val
    return False, None


def set_in_dict(data: Any, key: str, value: Any) -> bool:
    """遞迴設定 key"""
    if isinstance(data, dict):
        if key in data:
            data[key] = value
            return True
        for v in data.values():
            if set_in_dict(v, key, value):
                return True
    elif isinstance(data, list):
        for v in data:
            if set_in_dict(v, key, value):
                return True
    return False


def cmd_show(args):
    """顯示存檔內容"""
    save_dir = Path(args.save_dir) if args.save_dir else find_save_dir()
    if not save_dir or not save_dir.exists():
        print(f"❌ 找不到存檔目錄: {save_dir}")
        sys.exit(1)

    print(f"📁 存檔目錄: {save_dir}\n")

    if args.file in ("profile", "both"):
        profile = save_dir / "Profile"
        if profile.exists():
            data = read_msgpack(profile)
            print(f"═══ Profile ({len(str(read_msgpack(profile)))}) ═══")
            show_profile(data)

    if args.file in ("run", "both"):
        run = save_dir / "Run"
        if run.exists():
            data = read_msgpack(run)
            print(f"\n═══ Run ({len(str(data))}) ═══")
            show_run(data)


def cmd_set(args):
    """設定存檔值"""
    save_dir = Path(args.save_dir) if args.save_dir else find_save_dir()
    if not save_dir:
        print(f"❌ 找不到存檔目錄: {save_dir}")
        sys.exit(1)

    file_path = save_dir / args.file
    if not file_path.exists():
        print(f"❌ 找不到檔案: {file_path}")
        sys.exit(1)

    # 自動備份
    bak = backup(file_path)
    print(f"✓ 已備份到: {bak}")

    data = read_msgpack(file_path)

    # 解析值
    try:
        if args.type == "int":
            value = int(args.value)
        elif args.type == "float":
            value = float(args.value)
        elif args.type == "bool":
            value = args.value.lower() in ("true", "1", "yes")
        else:
            value = args.value
    except ValueError as e:
        print(f"❌ 值解析失敗: {e}")
        sys.exit(1)

    # 設定值
    if set_in_dict(data, args.key, value):
        write_msgpack(file_path, data)
        print(f"✓ 已將 {args.key} 設定為 {value}")
    else:
        print(f"❌ 找不到 key: {args.key}")
        # 列出所有 keys
        print("\n可用的 key:")
        def list_keys(d, prefix=""):
            if isinstance(d, dict):
                for k, v in d.items():
                    full = f"{prefix}.{k}" if prefix else k
                    print(f"  {full}")
                    if isinstance(v, dict) and len(str(v)) < 500:
                        list_keys(v, full)
        list_keys(data)


def cmd_gold(args):
    """一鍵設定金幣"""
    save_dir = Path(args.save_dir) if args.save_dir else find_save_dir()
    if not save_dir:
        print(f"❌ 找不到存檔目錄: {save_dir}")
        sys.exit(1)

    run_file = save_dir / "Run"
    if not run_file.exists():
        print(f"❌ 找不到 Run 存檔")
        sys.exit(1)

    # 備份
    bak = backup(run_file)
    print(f"✓ 已備份到: {bak}")

    data = read_msgpack(run_file)

    # 找金幣(通常在 Payload > RunSessionDto > PlayerDataSaveDto > CurrentGold)
    # 但我們的 find_in_dict 會自動找
    found, gold = find_in_dict(data, "CurrentGold")
    if not found:
        # 試 Shards
        found, gold = find_in_dict(data, "CurrentShards")
        if found:
            print(f"✓ 找到 CurrentShards: {gold}")
        else:
            print("❌ 找不到 CurrentGold 或 CurrentShards")
            return

    # 設定
    set_in_dict(data, "CurrentGold" if "CurrentGold" in str(data) else "CurrentShards", args.amount)
    write_msgpack(run_file, data)
    print(f"✓ 金幣已設定為 {args.amount}")


def cmd_max_all(args):
    """一鍵全滿"""
    save_dir = Path(args.save_dir) if args.save_dir else find_save_dir()
    if not save_dir:
        print(f"❌ 找不到存檔目錄: {save_dir}")
        sys.exit(1)

    # 備份
    for f in ["Profile", "Run"]:
        fpath = save_dir / f
        if fpath.exists():
            backup(fpath)

    # Profile
    profile_file = save_dir / "Profile"
    if profile_file.exists():
        data = read_msgpack(profile_file)
        prog = data.get("Progression", {})
        if prog:
            prog["CurrentXP"] = 9999999
            prog["CurrentLevel"] = 99
            prog["BonusTokens"] = 999
            prog["TotalRunsBeaten"] = 999
            prog["TotalStartedRuns"] = 999
            prog["HighestDifficultyBeaten"] = 8
            data["Progression"] = prog
            write_msgpack(profile_file, data)
            print(f"✓ Profile 已全滿")

    # Run
    run_file = save_dir / "Run"
    if run_file.exists():
        data = read_msgpack(run_file)
        if set_in_dict(data, "CurrentGold", 99999):
            print(f"✓ CurrentGold = 99999")
        if set_in_dict(data, "CurrentShards", 99999):
            print(f"✓ CurrentShards = 99999")
        # 設難度
        if set_in_dict(data, "DifficultyIndex", 8):
            print(f"✓ Difficulty = 8")
        write_msgpack(run_file, data)


def main():
    parser = argparse.ArgumentParser(description="Guildrun Demo 存檔編輯器")
    parser.add_argument("--save-dir", help="存檔目錄(預設自動找)")

    sub = parser.add_subparsers(dest="cmd", required=True)

    # show
    p = sub.add_parser("show", help="顯示存檔內容")
    p.add_argument("file", choices=["profile", "run", "both"], default="both", nargs="?")

    # set
    p = sub.add_parser("set", help="設定某個 key 的值")
    p.add_argument("file", choices=["profile", "run"])
    p.add_argument("key", help="要設定的 key(支援巢狀)")
    p.add_argument("value", help="新值")
    p.add_argument("--type", default="int", choices=["int", "float", "string", "bool"])

    # gold
    p = sub.add_parser("gold", help="一鍵設定金幣(只在 Run)")
    p.add_argument("amount", type=int, help="金幣數量")

    # maxall
    p = sub.add_parser("maxall", help="一鍵全滿 Profile + Run")

    args = parser.parse_args()

    if args.cmd == "show":
        cmd_show(args)
    elif args.cmd == "set":
        cmd_set(args)
    elif args.cmd == "gold":
        cmd_gold(args)
    elif args.cmd == "maxall":
        cmd_max_all(args)


if __name__ == "__main__":
    main()
