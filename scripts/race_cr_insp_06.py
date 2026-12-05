#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""canretort-06 · race_cr_insp_06：双路并发抢抽样 + 未稳偷抽样复现脚本。

起一台真服（独立临时数据目录），两路并发 POST /api/inspections 抢同一装罐批，
再对 COOL-景迈03（釜温震荡未稳）偷登抽样完成。

验核：
  1. 冷却未稳偷抽样 → 400，拒因含「冷却未稳禁商检抽样」，抽样完成行零增，冷却仍降压中；
  2. 双路并发抢抽样 → 恰一成一拒（同窗抽样不双落），台账只落一行。

退出码：全过 0；任一假绿 1。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PORT = int(os.environ.get("RACE_CR_INSP_PORT") or "13906")
BASE = f"http://127.0.0.1:{PORT}"

FAILURES: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    mark = "PASS" if ok else "FAIL"
    print(f"[{mark}] {name}" + (f" — {detail}" if detail else ""))
    if not ok:
        FAILURES.append(name)


def http(method: str, path: str, body: dict | None = None, token: str = "") -> tuple[int, dict]:
    req = urllib.request.Request(BASE + path, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("X-Canretort-Token", token)
    data = json.dumps(body).encode("utf-8") if body is not None else None
    try:
        with urllib.request.urlopen(req, data=data, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode("utf-8"))
        except Exception:
            return e.code, {}


def wait_up(deadline: float = 30.0) -> bool:
    t0 = time.time()
    while time.time() - t0 < deadline:
        try:
            with urllib.request.urlopen(BASE + "/login", timeout=3) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(0.4)
    return False


def main() -> int:
    shm = "/dev/shm" if os.path.isdir("/dev/shm") else None
    data_dir = tempfile.mkdtemp(prefix="race_cr_insp_06_", dir=shm)
    env = dict(os.environ)
    env.update(
        {
            "CANRETORT_DATA": data_dir,
            "CANRETORT_PORT": str(PORT),
            "PYTHONPATH": str(ROOT / "backend"),
            "CANRETORT_FRONTEND": str(ROOT / "frontend"),
        }
    )
    proc = subprocess.Popen(
        [sys.executable, str(ROOT / "backend" / "main.py")],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        if not wait_up():
            check("服务拉起", False, f"端口 {PORT} 未就绪")
            return 1
        code, body = http("POST", "/api/login", {"username": "dispatcher", "password": "canretort"})
        token = body.get("token") or ""
        check("登录 dispatcher", code == 200 and bool(token))

        # ---- 场景一：COOL-景迈03 釜温震荡未稳，偷登抽样完成 ----
        batch_u = "BATCH-景迈03"
        http("POST", "/api/cans", {"batch_no": batch_u, "sku": "景迈山笋", "qty": 500, "status": "齐套"}, token)
        http("POST", "/api/vents", {"vent_no": "VT-景迈03", "batch_no": batch_u, "seal_bar": 1.6, "status": "正式排气"}, token)
        http("POST", "/api/curves", {"curve_no": "CV-景迈03", "batch_no": batch_u, "target_c": 121.0, "status": "已闭档"}, token)
        http("POST", "/api/fzeros", {"f0_no": "F0-景迈03", "batch_no": batch_u, "f0_min": 14.5, "status": "已达标"}, token)
        http("POST", "/api/cools", {"cool_no": "COOL-景迈03", "batch_no": batch_u, "psi_end": 0.4, "status": "降压中", "note": "釜温震荡未稳"}, token)

        _, before = http("GET", "/api/inspections", token=token)
        n_before = len(before.get("items", []))
        code, resp = http(
            "POST", "/api/inspections",
            {"insp_no": "QC-景迈03", "batch_no": batch_u, "sample_n": 8, "status": "已过"},
            token,
        )
        check("未稳偷抽样被拦（400）", code == 400, f"HTTP {code} {resp}")
        check("拒因写在商检芯片", "冷却未稳禁商检抽样" in str(resp.get("error") or ""), str(resp))
        _, after = http("GET", "/api/inspections", token=token)
        items_after = after.get("items", [])
        check("抽样完成行零增", len(items_after) == n_before, f"{n_before} -> {len(items_after)}")
        check(
            "景迈03 台账无行",
            not [r for r in items_after if r.get("batch_no") == batch_u],
        )
        _, cools = http("GET", "/api/cools", token=token)
        cool_row = [r for r in cools.get("items", []) if r.get("cool_no") == "COOL-景迈03"]
        check("冷却仍非稳态", bool(cool_row) and cool_row[0].get("status") == "降压中", str(cool_row[:1]))

        # ---- 场景二：冷却已稳温，两名质检员同窗并发抢抽样 ----
        batch_r = "BATCH-争用06"
        http("POST", "/api/cans", {"batch_no": batch_r, "sku": "争用测试笋", "qty": 300, "status": "齐套"}, token)
        http("POST", "/api/vents", {"vent_no": "VT-争用06", "batch_no": batch_r, "seal_bar": 1.5, "status": "正式排气"}, token)
        http("POST", "/api/curves", {"curve_no": "CV-争用06", "batch_no": batch_r, "target_c": 121.0, "status": "已闭档"}, token)
        http("POST", "/api/fzeros", {"f0_no": "F0-争用06", "batch_no": batch_r, "f0_min": 13.9, "status": "已达标"}, token)
        http("POST", "/api/cools", {"cool_no": "COOL-争用06", "batch_no": batch_r, "psi_end": 0.1, "status": "已稳温"}, token)

        barrier = threading.Barrier(2)
        outcomes: list[tuple[str, int, dict]] = []
        olock = threading.Lock()

        def grab(inspector: str, insp_no: str) -> None:
            barrier.wait(timeout=10)
            code, resp = http(
                "POST", "/api/inspections",
                {"insp_no": insp_no, "batch_no": batch_r, "sample_n": 6, "status": "待抽", "note": inspector},
                token,
            )
            with olock:
                outcomes.append((inspector, code, resp))

        ts = [
            threading.Thread(target=grab, args=("质检员甲", "QC-争用06-A")),
            threading.Thread(target=grab, args=("质检员乙", "QC-争用06-B")),
        ]
        for t in ts:
            t.start()
        for t in ts:
            t.join(20)

        oks = [o for o in outcomes if o[1] == 200]
        rejects = [o for o in outcomes if o[1] == 400]
        check("双路并发恰一成", len(oks) == 1, f"outcomes={[(o[0], o[1]) for o in outcomes]}")
        check("双路并发恰一拒", len(rejects) == 1, f"outcomes={[(o[0], o[1]) for o in outcomes]}")
        if rejects:
            check("拒因=同窗抽样不双落", "同窗抽样不双落" in str(rejects[0][2].get("error") or ""), str(rejects[0][2]))
        _, final = http("GET", "/api/inspections", token=token)
        rows = [r for r in final.get("items", []) if r.get("batch_no") == batch_r]
        check("争用批台账只落一行", len(rows) == 1, f"rows={len(rows)}")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.kill()

    print()
    if FAILURES:
        print(f"race_cr_insp_06：{len(FAILURES)} 项见红 -> {FAILURES}")
        return 1
    print("race_cr_insp_06：全绿（未稳禁抽 + 同窗不双落）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
