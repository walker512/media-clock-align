"""Align annotated media timestamps to one relative timeline without guessing clocks."""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys

STAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,3})?(Z|[+-][0-9]{2}:[0-9]{2})")
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,59}")
EPOCH = datetime(1970,1,1,tzinfo=timezone.utc)
LIMIT_BYTES=3_000_000
LIMIT_ROWS=10000


def require(flag, loc, what):
    if not flag:
        raise ValueError(f"{loc}: {what}")


def fields(obj, names, label):
    require(type(obj) is dict and set(obj)==set(names),label,"unexpected or missing fields")


def key(value, name):
    require(type(value) is str and ID.fullmatch(value),name,"invalid opaque identifier")
    return value


def listing(raw, name):
    require(type(raw) is list and len(raw)<=LIMIT_ROWS,name,"invalid list size")
    return raw


def millis(stamp, name):
    match = STAMP.fullmatch(stamp) if type(stamp) is str else None
    require(match is not None,name,"explicit ISO time offset or Z required; max millisecond precision")
    zone=match.group(1)
    if zone!="Z":
        hours,minutes=int(zone[1:3]),int(zone[4:6])
        require(zone!="-00:00" and hours<=14 and minutes<60 and (hours<14 or minutes==0),name,"unknown or invalid UTC offset")
    dt=datetime.fromisoformat(stamp[:-1]+"+00:00" if zone=="Z" else stamp)
    delta=dt-EPOCH
    return (delta.days*86400+delta.seconds)*1000+delta.microseconds//1000


def align(doc):
    fields(doc,{"reference_start","sources","clips"},"$")
    zero=millis(doc["reference_start"],"reference_start")
    sources={}
    for i,row in enumerate(listing(doc["sources"],"sources")):
        loc=f"sources[{i}]"
        fields(row,{"id","mode","anchors"},loc)
        sid=key(row["id"],loc+".id")
        require(sid not in sources,loc,"duplicate source")
        mode=row["mode"]
        require(type(mode) is str and mode in {"timestamp-only","calibrated"},loc,"invalid source mode")
        anchors=listing(row["anchors"],loc+".anchors")
        require(len(anchors)<=32 and (mode=="calibrated" or not anchors),loc,"invalid anchors for declared mode")
        differences=set()
        seen=set()
        for j,a in enumerate(anchors):
            where=f"{loc}.anchors[{j}]"
            fields(a,{"observed","reference"},where)
            observed=millis(a["observed"],where+".observed")
            reference=millis(a["reference"],where+".reference")
            require(observed not in seen,where,"duplicate anchor time")
            seen.add(observed)
            differences.add(reference-observed)
        if mode=="timestamp-only":
            sources[sid]=(0,"explicit_timestamp_only")
        elif not differences:
            sources[sid]=(None,"missing_calibration")
        elif len(differences)!=1:
            sources[sid]=(None,"inconsistent_calibration")
        else:
            sources[sid]=(next(iter(differences)),"constant_calibration")
    result=[]
    ids=set()
    clips=listing(doc["clips"],"clips")
    require(bool(clips),"clips","require at least one clip")
    for i,clip in enumerate(clips):
        path=f"clips[{i}]"
        fields(clip,{"id","source","start","end"},path)
        cid=key(clip["id"],path+".id")
        sid=key(clip["source"],path+".source")
        require(cid not in ids and sid in sources,path,"duplicate clip or unknown source")
        ids.add(cid)
        start,end=[millis(clip[k],path+"."+k) if clip[k] is not None else None for k in ("start","end")]
        if start is not None and end is not None:
            require(start<end,path,"clip must have positive duration")
        correction,reason=sources[sid]
        if None in (start,end):
            reason="missing_clip_timestamp"
        elif correction is not None and start+correction<zero:
            reason="before_reference_start"
        elif correction is not None:
            result.append({"id":cid,"status":"ALIGNED","reason":reason,
                           "start_ms":start+correction-zero,"end_ms":end+correction-zero})
            continue
        result.append({"id":cid,"status":"REVIEW","reason":reason})
    return {"status":"ALIGNED" if all(row["status"]=="ALIGNED" for row in result) else "REVIEW","clips":result}


def pairs(items):
    out={}
    for k,v in items:
        require(k not in out,"$","duplicate JSON field")
        out[k]=v
    return out


def constant(name):
    raise ValueError(f"unexpected JSON constant {name}")


def main(argv=None):
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input",help="timestamp JSON or - for stdin")
    ap.add_argument("--strict",action="store_true")
    args=ap.parse_args(argv)
    try:
        if args.input=="-":
            data=sys.stdin.buffer.read(LIMIT_BYTES+1)
        else:
            with Path(args.input).open("rb") as f:
                data=f.read(LIMIT_BYTES+1)
        require(len(data)<=LIMIT_BYTES,"$","input too large")
        report=align(json.loads(data.decode("utf-8"),object_pairs_hook=pairs,parse_constant=constant))
    except (OSError,ValueError,OverflowError,RecursionError) as error:
        print(f"media-clock-align: {error}",file=sys.stderr)
        return 2
    print(json.dumps(report,sort_keys=True,indent=2))
    return int(args.strict and report["status"]!="ALIGNED")


if __name__=="__main__":
    raise SystemExit(main())
