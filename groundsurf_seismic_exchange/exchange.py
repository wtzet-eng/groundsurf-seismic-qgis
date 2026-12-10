# SPDX-License-Identifier: GPL-3.0-or-later
"""Reusable, local file interchange. No network, subprocess or archive extraction."""
import csv,math,re,io,json,hashlib,zipfile
from pathlib import Path
COLS="evidence_sha256 trace_index field_record channel role shotpoint receiver sx sy gx gy source_elev receiver_elev unit source".split()
COORDS=("sx","sy","gx","gy","source_elev","receiver_elev")
def need(ok,msg):
    if not ok:raise ValueError(msg)
def num(x):
    v=float(x);need(math.isfinite(v),"Nonfinite coordinate");return v
def rows(text):
    reader=csv.DictReader(io.StringIO(text))
    need(reader.fieldnames and set(reader.fieldnames)==set(COLS) and len(reader.fieldnames)==len(COLS),"Expected GroundSurf geometry CSV columns")
    seen=set();out=[]
    for row in reader:
        need(len(out)<50000 and None not in row and all(v is not None for v in row.values()),"Geometry row limit or invalid row")
        need(re.fullmatch(r"[a-f0-9]{64}",row["evidence_sha256"]) is not None,"Invalid evidence identity")
        for k in ("trace_index","field_record","channel"):
            row[k]=int(row[k])
        need(row["trace_index"]>=1,"Trace index must be one-based")
        key=(row["evidence_sha256"],row["trace_index"]);need(key not in seen,"Duplicate trace identity");seen.add(key)
        need(row["role"] in ("live","auxiliary","dead","unknown","test"),"Invalid trace role")
        need(row["unit"] in ("m","ft"),"Expected m or ft")
        f=1 if row["unit"]=="m" else .3048
        for k in COORDS:row[k]=num(row[k])*f if row[k].strip() else None
        row["unit"]="m"
        if row["role"]=="live":need(all(row[k] is not None for k in COORDS[:4]) and row["source"].strip(),"Live geometry requires XY and provenance")
        out.append(row)
    need(out,"Empty geometry");return out
def csv_text(records):
    buf=io.StringIO(newline="");w=csv.DictWriter(buf,fieldnames=COLS);w.writeheader();w.writerows(records)
    return buf.getvalue()
def read_geometry(path):
    p=Path(path);need(p.stat().st_size<=32*1024*1024,"Geometry CSV exceeds 32 MiB");return rows(p.read_text(encoding="utf-8-sig"))
def read_section(path):
    p=Path(path);need(p.stat().st_size<=128*1024*1024,"Archive too large")
    with zipfile.ZipFile(p) as z:
        infos=z.infolist();names=[i.filename for i in infos]
        need(len(names)<=32 and len(names)==len(set(names)) and all(re.fullmatch(r"[A-Za-z0-9_.-]+",n) and n not in (".","..") for n in names),"Unsafe archive members")
        need(sum(i.file_size for i in infos)<=128*1024*1024 and all(not i.flag_bits&1 for i in infos),"Archive exceeds expanded limit or encrypted")
        manifest=z.read("SHA256SUMS").decode();hashes={}
        for line in manifest.splitlines():
            h,n=line.split(maxsplit=1);need(n not in hashes and re.fullmatch(r"[a-f0-9]{64}",h),"Invalid checksum list");hashes[n]=h
        need(set(hashes)==set(names)-{"SHA256SUMS"},"Incomplete checksum manifest")
        for n,h in hashes.items():need(hashlib.sha256(z.read(n)).hexdigest()==h,"Archive checksum mismatch: "+n)
        m=json.loads(z.read("transfer.json"))
        need(m.get("schema")=="groundsurf.seismic.studio-transfer" and m.get("version")==1 and m.get("vertical_domain")=="two-way time" and m.get("coordinate_unit")=="m","Unsupported section exchange")
        need(m["file"] in hashes and hashes[m["file"]]==m["studio_segy_sha256"],"SEG-Y identity mismatch")
        pts=m["coordinates"];need(2<=len(pts)<=50000 and len(pts)==m["traces"],"Invalid trace navigation count")
        last=None
        for i,row in enumerate(pts):
            need(row["trace"]==i+1 and type(row["cmp"]) is int and (last is None or row["cmp"]>last),"Invalid trace order")
            for k in ("x_m","y_m","nominal_chainage_m"):num(row[k])
            last=row["cmp"]
        return m
