# -*- coding: utf-8 -*-
"""canretort-06 · 失败测乙：商检齐套灯把震荡态涂成可抽绿。

假绿分属 insp_svc、cool_svc、batch_gate，三色不得一处救齐：
- cool_svc.stability_stamp：冷却详情稳态印章，震荡须盖「未稳」；
- batch_gate.sample_gate：联读闸口，未稳须落锁不放行；
- insp_svc.sampling_light：商检席齐套灯/商检芯片，未稳须亮「禁抽」。
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("CANRETORT_DATA", str(ROOT / ".testdata_cr_f06"))

from services import batch_gate, cool_svc, insp_svc  # noqa: E402

BATCH = "BATCH-景迈03"
COOL_NO = "COOL-景迈03"


def test_lights_red_when_cooling_oscillating(lab, chain_factory):
    chain_factory(BATCH, COOL_NO, "降压中")

    # cool_svc：冷却详情稳态印章，震荡不得盖「已稳」
    stamp = cool_svc.stability_stamp(BATCH)
    assert stamp["batch_no"] == BATCH
    assert stamp["stable"] is False
    assert "未稳" in stamp["stamp"]

    # batch_gate：联读闸口，未稳不得放行
    gate = batch_gate.sample_gate(BATCH)
    assert gate["ok"] is False
    assert gate["stable"] is False
    assert "冷却未稳禁商检抽样" in gate["reason"]

    # insp_svc：商检齐套灯（商检芯片），震荡态不得涂成可抽绿
    light = insp_svc.sampling_light(BATCH)
    assert light["ok"] is False
    assert light["chip"] == "禁抽"
    assert "冷却未稳" in light["reason"]


def test_lights_green_when_cooling_stable(lab, chain_factory):
    chain_factory("BATCH-稳定09", "COOL-稳定09", "已稳温")

    stamp = cool_svc.stability_stamp("BATCH-稳定09")
    assert stamp["stable"] is True
    assert "已稳温" in stamp["stamp"]

    gate = batch_gate.sample_gate("BATCH-稳定09")
    assert gate["ok"] is True
    assert gate["reason"] == ""

    light = insp_svc.sampling_light("BATCH-稳定09")
    assert light["ok"] is True
    assert light["chip"] == "可抽"


def test_snapshot_exposes_sample_gate(lab, chain_factory):
    chain_factory(BATCH, COOL_NO, "降压中")
    snap = batch_gate.snapshot(BATCH)
    assert snap["sample_gate"]["ok"] is False
    assert "冷却未稳禁商检抽样" in snap["sample_gate"]["reason"]
    # 冷却详情在联读快照里仍是非稳态，不得被商检侧改写
    assert snap["cool"]["status"] == "降压中"
