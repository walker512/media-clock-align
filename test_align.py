from copy import deepcopy
from datetime import datetime
import json
from pathlib import Path
import random
import subprocess
import sys
import unittest

from align import align, millis

HERE=Path(__file__).resolve().parent
FIX=json.loads((HERE/"example.json").read_text())


class ClockTest(unittest.TestCase):
    def test_literal_clock_face_baseline_collides_but_actual_times_differ(self):
        s,t=[x["start"] for x in FIX["clips"][:2]]
        self.assertEqual(datetime.fromisoformat(s).replace(tzinfo=None),datetime.fromisoformat(t).replace(tzinfo=None))
        a,b,c=align(FIX)["clips"]
        self.assertEqual((a["start_ms"],b["start_ms"],c["start_ms"]),(0,3600000,1000))

    def test_anchor_adjustment_preserves_duration(self):
        c=align(FIX)["clips"][-1]
        self.assertEqual(c["end_ms"]-c["start_ms"],1000)
        self.assertEqual(c["reason"],"constant_calibration")

    def test_inconsistent_or_missing_calibration_withholds_time(self):
        t=deepcopy(FIX)
        t["sources"][1]["anchors"][-1]["reference"]="2026-11-01T05:30:10.001Z"
        r=align(t)["clips"][-1]
        self.assertEqual(r,{"id":"b-corrected","status":"REVIEW","reason":"inconsistent_calibration"})
        t["sources"][1]["anchors"]=[]
        self.assertEqual(align(t)["clips"][-1]["reason"],"missing_calibration")

    def test_missing_and_before_start_do_not_clamp(self):
        t=deepcopy(FIX)
        t["clips"][0]["start"]=None
        self.assertEqual(align(t)["clips"][0]["reason"],"missing_clip_timestamp")
        t["clips"][0]["start"]="2026-11-01T05:29:59.999Z"
        self.assertEqual(align(t)["clips"][0]["reason"],"before_reference_start")

    def test_exact_epoch_negative_and_ms(self):
        self.assertEqual(millis("1969-12-31T23:59:59.999Z","a"),-1)
        self.assertEqual(millis("1970-01-01T14:00:00.01+14:00","a"),10)
        self.assertEqual(millis("1970-01-01T00:00:00.1Z","a"),100)

    def test_anchor_order_independent_with_seed(self):
        t=deepcopy(FIX)
        r=random.Random(122)
        for _ in range(30):
            for s in t["sources"]:
                r.shuffle(s["anchors"])
            r.shuffle(t["sources"])
            self.assertEqual(align(t),align(FIX))

    def test_unsupported_timestamps_fail_closed(self):
        for bad in ("2026-11-01T01:30:00","2026-11-01T01:30:00-00:00","2026-11-01T01:30:00+14:01",
                    "2026-11-01T01:30:00+04:60","2026-02-29T01:30:00Z","2026-11-01T01:30:00.0001Z",
                    "2026-11-01T01:30:60Z",1):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                millis(bad,"test")

    def test_duration_and_duplicate_ids(self):
        p=deepcopy(FIX)
        p["clips"][0]["end"]=p["clips"][0]["start"]
        with self.assertRaises(ValueError):
            align(p)
        p=deepcopy(FIX)
        p["clips"].append(p["clips"][0])
        with self.assertRaises(ValueError):
            align(p)

    def test_cli_real_exit_modes(self):
        cmd=[sys.executable,str(HERE/"align.py")]
        a=subprocess.run(cmd+[str(HERE/"example.json"),"--strict"],capture_output=True)
        self.assertEqual(a.returncode,0)
        p=deepcopy(FIX)
        p["clips"][0]["start"]=None
        b=subprocess.run(cmd+["-","--strict"],input=json.dumps(p).encode(),capture_output=True)
        self.assertEqual((b.returncode,json.loads(b.stdout)["status"]),(1,"REVIEW"))
        c=subprocess.run(cmd+["-"],input=b'{"a":null,"a":1}',capture_output=True)
        self.assertEqual((c.returncode,c.stdout),(2,b""))
