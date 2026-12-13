#!/usr/bin/env python3
"""版本快照工具（见《项目公约》第一章）。

规则：整个项目最多只存在两份代码版本——「当前版本」和「上一次快照」。
  python3 scripts/snapshot.py save "这次要改什么"   改动之前先存快照；旧快照会被删除
  python3 scripts/snapshot.py status               查看当前快照与占用空间
  python3 scripts/snapshot.py restore              回退：当前版本与快照互换（再执行一次就换回来，不会丢）

快照只包含代码与文档；数据（data/）、导出（exports/）、日志、密钥（.env）不进快照。
"""
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VDIR = ROOT / ".versions"
PREV = VDIR / "previous"
NEXT = VDIR / "_incoming"
EXCLUDE = {".versions", "data", "exports", "logs", ".env", ".git", ".DS_Store", "__pycache__", ".claude"}


def tracked():
    return sorted(p for p in ROOT.iterdir() if p.name not in EXCLUDE)


def _ignore(_dir, names):
    return [n for n in names if n in EXCLUDE or n.endswith(".pyc")]


def _inside_versions(p):
    p = p.resolve()
    return VDIR.resolve() in p.parents or p == VDIR.resolve()


def _rm(p):
    """只允许删除 .versions 里面的东西，防止误删项目本体。"""
    if not p.exists():
        return
    if not _inside_versions(p):
        raise SystemExit(f"拒绝删除 .versions 之外的路径：{p}")
    shutil.rmtree(p)


def _copy_current(dst, note):
    dst.mkdir(parents=True)
    n = 0
    for p in tracked():
        if p.is_dir():
            shutil.copytree(p, dst / p.name, ignore=_ignore)
        else:
            shutil.copy2(p, dst / p.name)
    for f in dst.rglob("*"):
        n += f.is_file()
    meta = {"saved_at": datetime.now().isoformat(timespec="seconds"), "note": note, "files": n}
    (dst / "META.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), "utf-8")
    return meta


def size_of(p):
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) if p.exists() else 0


def cmd_save(note):
    VDIR.mkdir(exist_ok=True)
    _rm(NEXT)
    _copy_current(NEXT, note)          # 先成功存好新快照
    _rm(PREV)                           # 再删旧快照，任何一步失败都不会留下空窗
    NEXT.rename(PREV)
    cmd_status()


def cmd_status():
    if not PREV.exists():
        print("还没有快照。改动之前请先执行：python3 scripts/snapshot.py save \"说明\"")
        return
    m = json.loads((PREV / "META.json").read_text("utf-8"))
    print(f"上一次快照：{m['saved_at']} · {m['files']} 个文件 · {size_of(PREV) / 1024:.0f} KB")
    print(f"说明：{m['note']}")
    versions = [p.name for p in VDIR.iterdir() if p.is_dir()]
    print(f"现存版本数：当前版本 + {len(versions)} 份快照 = {1 + len(versions)}（上限 2）")


def cmd_restore():
    if not PREV.exists():
        raise SystemExit("没有可回退的快照。")
    _rm(NEXT)
    _copy_current(NEXT, "回退前的版本（可再次执行 restore 换回来）")   # 当前版本先存好，回退才有保险
    for p in tracked():                                                  # 清掉当前代码与文档
        shutil.rmtree(p) if p.is_dir() else p.unlink()
    for p in PREV.iterdir():                                             # 快照放回项目
        if p.name == "META.json":
            continue
        shutil.copytree(p, ROOT / p.name) if p.is_dir() else shutil.copy2(p, ROOT / p.name)
    _rm(PREV)
    NEXT.rename(PREV)
    print("已回退：当前版本与快照互换。再执行一次 restore 可以换回来。")
    cmd_status()


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "save":
        cmd_save(" ".join(sys.argv[2:]) or "（未填写说明）")
    elif cmd == "restore":
        cmd_restore()
    else:
        cmd_status()
