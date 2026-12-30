#!/usr/bin/env python3
"""
RA64 地图仓库一键发布工具 (publish.py)
用法：
  1) 把准备好的地图文件夹 <slug>/ 直接放进 ./maps/ 下
  2) 运行：python3 publish.py
  3) 提交推送：git add . && git commit -m "maps: update" && git push

说明：
  - 每个地图目录至少需要：
      <slug>_blueprint.json
      <slug>_light_and_height_map.tga
      <slug>_collision_map.tga
      <slug>_minimap.png
      <slug>_tilemap.xTiledMap（推荐，含真实地表瓦片与翻转标记）
  - 仅允许白名单后缀：.json / .tga / .png / .xTiledMap
  - 自动跳过以 '_' 或 '.' 开头的临时目录（如 _studio_preview）
  - 输出 ./manifest.json（包含逐文件 sha256 与 sizeBytes，供四端客户端增量拉取与校验）
"""

import argparse
import datetime
import hashlib
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

ALLOWED_EXTS = (".json", ".tga", ".png", ".xTiledMap")
SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
MAX_FILE_BYTES = 20 * 1024 * 1024  # 20 MB safety guard


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def validate_map_dir(map_dir: str, slug: str) -> dict:
    if not SLUG_RE.match(slug):
        raise ValueError(f"非法地图目录名 '{slug}'（仅允许字母/数字/下划线/短横线，最长 64）")

    entries = sorted(os.listdir(map_dir))
    files_meta = []
    bp_name = None
    has_height = False
    has_col = False
    minimap_rel = ""

    for fn in entries:
        if fn.startswith("."):
            continue
        full = os.path.join(map_dir, fn)
        if os.path.isdir(full):
            continue
        if not any(fn.endswith(ext) for ext in ALLOWED_EXTS):
            print(f"  [跳过] 不支持的后缀: {slug}/{fn}")
            continue
        sz = os.path.getsize(full)
        if sz <= 0 or sz > MAX_FILE_BYTES:
            raise ValueError(f"文件大小异常: {slug}/{fn} ({sz} bytes)")

        if fn.endswith("_blueprint.json"):
            bp_name = fn
        elif fn.endswith("_light_and_height_map.tga"):
            has_height = True
            with open(full, "rb") as f:
                hdr = f.read(18)
            if len(hdr) < 18 or hdr[16] != 32:
                raise ValueError(f"高度光照图必须为 32-bit TGA: {slug}/{fn}")
        elif fn.endswith("_collision_map.tga"):
            has_col = True
            with open(full, "rb") as f:
                hdr = f.read(18)
            if len(hdr) < 18 or hdr[16] != 8:
                raise ValueError(f"碰撞图必须为 8-bit 调色板 TGA: {slug}/{fn}")
        elif fn.endswith("_minimap.png"):
            with open(full, "rb") as f:
                if f.read(8) != b"\x89PNG\r\n\x1a\n":
                    raise ValueError(f"小地图 PNG 文件头损坏: {slug}/{fn}")
            minimap_rel = f"maps/{slug}/{fn}"
        elif fn.endswith(".xTiledMap"):
            ET.parse(full)

        files_meta.append({
            "path": f"maps/{slug}/{fn}",
            "name": fn,
            "sizeBytes": sz,
            "sha256": sha256_file(full),
        })

    if not bp_name:
        raise ValueError(f"缺少 *_blueprint.json: {slug}/")
    if not has_height:
        raise ValueError(f"缺少 *_light_and_height_map.tga: {slug}/")
    if not has_col:
        raise ValueError(f"缺少 *_collision_map.tga: {slug}/")

    with open(os.path.join(map_dir, bp_name), "r", encoding="utf-8") as f:
        bp = json.load(f)

    gs = bp.get("gridSize", [64, 64])
    if isinstance(gs, list) and len(gs) >= 2:
        grid_w, grid_h = int(gs[0]), int(gs[1])
    elif isinstance(gs, dict):
        grid_w, grid_h = int(gs.get("width", gs.get("w", 64))), int(gs.get("height", gs.get("h", 64)))
    else:
        grid_w = grid_h = 64

    # Combined mapHash across all included files (deterministic regardless of timestamps)
    mh = hashlib.sha256()
    for fm in files_meta:
        mh.update(fm["name"].encode("utf-8"))
        mh.update(fm["sha256"].encode("ascii"))
    map_hash = mh.hexdigest()[:12]

    spawns = bp.get("spawns", [])
    max_p = int(bp.get("maxPlayers", max(2, len(spawns))))
    max_p = max(2, min(8, max_p))
    total_bytes = sum(fm["sizeBytes"] for fm in files_meta)

    return {
        "id": slug,
        "displayName": str(bp.get("displayName", slug)),
        "theme": str(bp.get("theme", "summer")),
        "maxPlayers": max_p,
        "gridSize": [grid_w, grid_h],
        "mapHash": map_hash,
        "totalBytes": total_bytes,
        "minimapPath": minimap_rel,
        "status": "active",
        "files": files_meta,
    }


def main():
    ap = argparse.ArgumentParser(description="Validate maps/ and generate manifest.json for RA64")
    ap.add_argument("--root", default=os.path.dirname(os.path.abspath(__file__)))
    ap.add_argument("--min-version", default="0.98-24", help="最低兼容客户端版本号 (LanSession::kGameVersion)")
    ap.add_argument("--dry-run", action="store_true", help="仅校验，不写入 manifest.json")
    args = ap.parse_args()

    maps_dir = os.path.join(args.root, "maps")
    if not os.path.isdir(maps_dir):
        print(f"[错误] 找不到目录：{maps_dir}", file=sys.stderr)
        sys.exit(1)

    result_maps = []
    errors = []
    for name in sorted(os.listdir(maps_dir)):
        if name.startswith(".") or name.startswith("_"):
            continue
        sub = os.path.join(maps_dir, name)
        if not os.path.isdir(sub):
            continue
        print(f"[*] 校验地图: {name} ...")
        try:
            info = validate_map_dir(sub, name)
            info["minGameVersion"] = args.min_version
            result_maps.append(info)
            print(f"    OK · {info['displayName']} · {info['gridSize'][0]}x{info['gridSize'][1]} · {info['maxPlayers']}P · {info['totalBytes']/1024:.1f} KB · hash={info['mapHash']}")
        except Exception as exc:
            errors.append(f"{name}: {exc}")
            print(f"    FAIL · {exc}", file=sys.stderr)

    if errors:
        print(f"\n[失败] 共 {len(errors)} 张地图校验未通过，未更新 manifest.json。", file=sys.stderr)
        sys.exit(1)

    manifest = {
        "schemaVersion": 1,
        "updatedAt": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "maps": result_maps,
    }
    out_path = os.path.join(args.root, "manifest.json")
    if args.dry_run:
        print(f"\n[Dry-Run] 校验通过，共 {len(result_maps)} 张地图（未写入）。")
    else:
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(manifest, f, ensure_ascii=False, indent=2)
            f.write("\n")
        print(f"\n[完成] 已生成 {out_path}（共 {len(result_maps)} 张地图）。")
        print("下一步：git add . && git commit -m \"maps: publish\" && git push")


if __name__ == "__main__":
    main()
