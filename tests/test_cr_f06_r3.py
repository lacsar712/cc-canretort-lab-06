# -*- coding: utf-8 -*-
"""canretort-06 · 争用失败测：同一装罐批两名质检员同时抽样双成。

验核：同窗抽样不双落 —— 双路并发抢抽样，只允许一单一据。
"""
import os
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("CANRETORT_DATA", str(ROOT / ".testdata_cr_f06"))

import pytest  # noqa: E402

from services import insp_svc  # noqa: E402

BATCH = "BATCH-争用07"


def test_concurrent_sampling_not_double_landed(lab, chain_factory):
    # 冷却已稳温：唯一拦阻应是「同窗抽样不双落」
    chain_factory(BATCH, "COOL-争用07", "已稳温", f0_min=13.9)
    barrier = threading.Barrier(2)
    results: list[tuple[str, str]] = []
    lock = threading.Lock()

    def sample(inspector: str, insp_no: str) -> None:
        barrier.wait(timeout=10)
        try:
            insp_svc.create_item(
                {"insp_no": insp_no, "batch_no": BATCH, "sample_n": 6, "status": "待抽"},
                inspector,
            )
            outcome = "ok"
        except ValueError as exc:
            outcome = "reject:" + str(exc)
        with lock:
            results.append((inspector, outcome))

    t1 = threading.Thread(target=sample, args=("qc_甲", "QC-争用07-A"))
    t2 = threading.Thread(target=sample, args=("qc_乙", "QC-争用07-B"))
    t1.start()
    t2.start()
    t1.join(15)
    t2.join(15)

    oks = [r for r in results if r[1] == "ok"]
    rejects = [r for r in results if r[1].startswith("reject:")]
    # 双质检同窗抽样不得叠双份：恰一单一据
    assert len(results) == 2
    assert len(oks) == 1, f"双成即失败：{results}"
    assert len(rejects) == 1
    assert "同窗抽样不双落" in rejects[0][1]
    rows = [r for r in insp_svc.list_items() if r["batch_no"] == BATCH]
    assert len(rows) == 1


def test_sequential_resample_same_batch_rejected(lab, chain_factory):
    chain_factory(BATCH, "COOL-争用07", "已稳温", f0_min=13.9)
    insp_svc.create_item({"insp_no": "QC-争用07-A", "batch_no": BATCH, "sample_n": 6, "status": "待抽"}, "qc_甲")
    with pytest.raises(ValueError, match="同窗抽样不双落"):
        insp_svc.create_item({"insp_no": "QC-争用07-B", "batch_no": BATCH, "sample_n": 6, "status": "待抽"}, "qc_乙")
    rows = [r for r in insp_svc.list_items() if r["batch_no"] == BATCH]
    assert len(rows) == 1
