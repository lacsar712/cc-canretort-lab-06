# -*- coding: utf-8 -*-
"""canretort-06 公共夹具：独立临时库（/dev/shm 优先，避开慢 fsync）。"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("CANRETORT_DATA", str(ROOT / ".testdata_cr_f06"))

import pytest  # noqa: E402

import db  # noqa: E402
from seed import seed_data  # noqa: E402
from services import can_svc, cool_svc, curve_svc, fzero_svc, vent_svc  # noqa: E402


@pytest.fixture()
def lab(monkeypatch):
    shm = Path("/dev/shm")
    base = str(shm) if shm.is_dir() else None
    d = Path(tempfile.mkdtemp(prefix="crf06_", dir=base))
    monkeypatch.setattr(db, "DATA", d)
    monkeypatch.setattr(db, "DB_PATH", d / "canretort.sqlite3")
    db.ensure_db()
    seed_data()
    try:
        yield d
    finally:
        shutil.rmtree(d, ignore_errors=True)


@pytest.fixture()
def chain_factory(lab):
    """铺主链到冷却减压：cool_status 决定稳态（降压中=震荡未稳 / 已稳温）。"""

    def make(batch: str, cool_no: str, cool_status: str, f0_min: float = 14.5) -> str:
        tag = batch.split("-")[-1]
        can_svc.create_item({"batch_no": batch, "sku": "景迈山笋", "qty": 500, "status": "齐套"}, "dispatcher")
        vent_svc.create_item({"vent_no": "VT-" + tag, "batch_no": batch, "seal_bar": 1.6, "status": "正式排气"}, "dispatcher")
        curve_svc.create_item({"curve_no": "CV-" + tag, "batch_no": batch, "target_c": 121.0, "status": "已闭档"}, "dispatcher")
        fzero_svc.create_item({"f0_no": "F0-" + tag, "batch_no": batch, "f0_min": f0_min, "status": "已达标"}, "dispatcher")
        cool_svc.create_item({"cool_no": cool_no, "batch_no": batch, "psi_end": 0.4, "status": cool_status}, "dispatcher")
        return batch

    return make
