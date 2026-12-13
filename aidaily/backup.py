"""数据备份：data/ 是平台最重要的资产（日报、需求、生产流、验证记录、跟踪历史），但不进版本快照，所以单独整体备份。

- 备份内容：data/ 下的全部文件；**不含 .env**（里面是密钥，不能被打包、拷贝或上传）；
- 位置：默认 ~/AIDailyBackups/（在项目目录之外，删除项目不会连备份一起丢），可用环境变量 AIDAILY_BACKUP_DIR 改；
- 保留：最近 14 份，更早的自动清理；每天 8 点抓取后自动备一份（同一天只留最新一份）。
"""
import os
import zipfile
from datetime import datetime
from pathlib import Path

from . import config

KEEP = 14


def backup_dir():
    d = Path(os.environ.get("AIDAILY_BACKUP_DIR") or Path.home() / "AIDailyBackups").expanduser()
    d.mkdir(parents=True, exist_ok=True)
    return d


def make():
    data = config.DATA_DIR.parent
    now = datetime.now()
    out = backup_dir() / f"aidaily-data-{now:%Y-%m-%d}.zip"       # 同一天覆盖，不堆积
    tmp = out.with_suffix(".zip.tmp")
    n = 0
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(data.rglob("*")):
            if p.is_file() and not p.name.startswith(".env") and p.name != ".DS_Store":
                z.write(p, p.relative_to(data.parent).as_posix())
                n += 1
    tmp.replace(out)
    for old in sorted(backup_dir().glob("aidaily-data-*.zip"))[:-KEEP]:
        old.unlink()
    return {"file": out.name, "dir": str(out.parent), "files": n, "kb": round(out.stat().st_size / 1024), "at": now.isoformat(timespec="seconds")}


def listing():
    items = []
    for p in sorted(backup_dir().glob("aidaily-data-*.zip"), reverse=True):
        st = p.stat()
        items.append({"file": p.name, "kb": round(st.st_size / 1024), "at": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="minutes")})
    return {"dir": str(backup_dir()), "keep": KEEP, "backups": items}
