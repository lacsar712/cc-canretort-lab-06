# -*- coding: utf-8 -*-
"""canretort-06 · 失败测甲：冷却未稳仍登抽样完成且抽样列增长。

切口：冷却未稳禁商检抽样。
验核：抽样完成行零增、拒因写在商检芯片、冷却仍非稳态。
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("CANRETORT_DATA", str(ROOT / ".testdata_cr_f06"))

import pytest  # noqa: E402

from services import cool_svc, insp_svc  # noqa: E402

BATCH = "BATCH-景迈03"
COOL_NO = "COOL-景迈03"


def test_unstable_cooling_sampling_complete_rejected(lab, chain_factory):
    chain_factory(BATCH, COOL_NO, "降压中")
    before = len(insp_svc.list_items())
    with pytest.raises(ValueError, match="冷却未稳禁商检抽样"):
        insp_svc.create_item(
            {"insp_no": "QC-景迈03", "batch_no": BATCH, "sample_n": 8, "status": "已过"},
            "qc_甲",
        )
    # 抽样完成行零增
    assert len(insp_svc.list_items()) == before
    assert [r for r in insp_svc.list_items() if r["batch_no"] == BATCH] == []
    # 冷却仍非稳态：拦阻不得回刷冷却账
    cool = [r for r in cool_svc.list_items() if r["cool_no"] == COOL_NO][0]
    assert cool["status"] == "降压中"


def test_unstable_cooling_sampling_pending_also_rejected(lab, chain_factory):
    chain_factory(BATCH, COOL_NO, "降压中")
    before = len(insp_svc.list_items())
    with pytest.raises(ValueError, match="冷却未稳禁商检抽样"):
        insp_svc.create_item(
            {"insp_no": "QC-景迈03", "batch_no": BATCH, "sample_n": 8, "status": "待抽"},
            "qc_甲",
        )
    assert len(insp_svc.list_items()) == before
    cool = [r for r in cool_svc.list_items() if r["cool_no"] == COOL_NO][0]
    assert cool["status"] == "降压中"
