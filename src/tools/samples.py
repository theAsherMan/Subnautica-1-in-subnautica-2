#!/usr/bin/env python3
"""SN1 vs SN2 comparison samples in the repo's samples/ folder (procedure: samples/README.md).

  python -I src/tools/samples.py list
  python -I src/tools/samples.py plan    [--biome B] [--shot a,b] [--no-env] [--sun [--no-sunrot]] [--ppx EV_ARGS]  -> src/mods/SN2AutoTest/plans/samples.json
  python -I src/tools/samples.py import  <autotest run dir> [--move] [--biome B] [--shot a,b]
  python -I src/tools/samples.py analyze [--biome B] [--shot a,b]                -> <shot>/compare.png + <shot>/metrics.json, table on stdout

plan options: none of --sun / --ppx = the plain game as a player sees it (use this for the shipped-settings samples). --sun freezes SN2 time of day at the clock whose sun
elevation matches the SN1 shot (+ `sunrot` when SN1's sun is higher than SN2's arc peak; --no-sunrot skips that); --ppx "ev=0.8" (repeatable) sends an in-memory `ppx` fixed-exposure verb before each shot.

Layout: samples/<biome>/<shot>/SN1/{shot.png, info.json}, samples/<biome>/<shot>/SN2/{shot.png, info.json, plan.json}.
SN1 side: written by `sn1_live.py capture <shot>` (never by this tool). SN2 side: `plan` -> autotest run -> `import`.
`plan` takes every selected shot's SN2/plan.json waypoint (views "fixed"; with envprobe after each view unless --no-env) into one plan named "samples",
and adds "probeAfter": "sn1" (terrain check right after each shot: our SN1Terrain tiles + a 40 m trace down from the camera).
`import` copies the run's shots by waypoint name into <shot>/SN2/ (shot.png; shot_k<k>.png if a waypoint has several), writes info.json
(capture time UTC + local, target and measured pose, pitch from the UE4SS.log STATE line, world, game build, run id,
terrain_check: loaded = the trace hit an SN1 tile, tile counts, HUD shader text) and keeps
info.json "notes" if the same run/image is re-imported. --move deletes the copied PNGs from the run folder.
`analyze` needs SN1/shot.png and SN2/shot.png; it writes compare.png (SN1 left, SN2 right, gitignored) and metrics.json and prints the table.
"""
import datetime, json, os, re, shutil, struct, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
SAMPLES = os.path.join(REPO, "samples")
PLAN_OUT = os.path.join(REPO, "src", "mods", "SN2AutoTest", "plans", "samples.json")


def cfg():
    d = {}
    for line in open(os.path.join(REPO, "local.config"), encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            d[k] = v.strip().strip('"')
    return d


def jload(p):
    return json.load(open(p, encoding="utf-8"))


def jsave(p, obj):
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, indent=1)
        f.write("\n")


def shots(biome=None, only=None):
    """[(biome, shot, dir)] sorted."""
    out = []
    if not os.path.isdir(SAMPLES):
        return out
    for b in sorted(os.listdir(SAMPLES)):
        bd = os.path.join(SAMPLES, b)
        if not os.path.isdir(bd) or (biome and b != biome):
            continue
        for s in sorted(os.listdir(bd)):
            sd = os.path.join(bd, s)
            if os.path.isdir(sd) and (os.path.isdir(os.path.join(sd, "SN1")) or os.path.isdir(os.path.join(sd, "SN2"))):
                if not only or s in only:
                    out.append((b, s, sd))
    return out


def times(unix):
    t = datetime.datetime.fromtimestamp(unix, datetime.timezone.utc)
    return t.isoformat().replace("+00:00", "Z"), t.astimezone().isoformat()


def png_size(p):
    with open(p, "rb") as f:
        h = f.read(24)
    return list(struct.unpack(">II", h[16:24])) if h[:8] == b"\x89PNG\r\n\x1a\n" else None


def game_build(c):
    try:
        raw = open(os.path.join(c.get("SN2_GAME_DIR", ""), "version.txt"), "rb").read()
        return (raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8", "replace")).strip()
    except OSError:
        return None


# ------------------------------------------------------------------ list
def cmd_list(args):
    rows = []
    for b, s, d in shots(args.get("biome"), args.get("shot")):
        def t(game):
            p = os.path.join(d, game, "info.json")
            if not os.path.isfile(p):
                return "-"
            i = jload(p)
            return (i.get("capture_time_utc") or i.get("utc") or "?")[:19]
        rows.append((b, s, t("SN1"), t("SN2"), "yes" if os.path.isfile(os.path.join(d, "metrics.json")) else "-",
                     "yes" if os.path.isfile(os.path.join(d, "analysis.md")) else "-"))
    print("%-14s %-16s %-20s %-20s %-8s %s" % ("biome", "shot", "SN1 utc", "SN2 utc", "metrics", "analysis.md"))
    for r in rows:
        print("%-14s %-16s %-20s %-20s %-8s %s" % r)
    return 0


# ------------------------------------------------------------------ plan
SUN_TABLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sn2_sun_table.json")


def sn1_sun(day_scalar):
    """SN1 sun elevation (deg) from camera.dayScalar: timeline hour T = 6 + 16*(d - 0.125) (sunRise 0.125, sunSet 0.875),
    elevation = 90 - |15*T - 180| (peak 90 at T=12; azimuth is fixed in SN1). Source: research/sn1/lighting.md (static analysis, UNTESTED)."""
    t = 6.0 + 16.0 * (day_scalar - 0.125)
    return t, 90.0 - abs(15.0 * t - 180.0)


def sun_for(shot):
    """{'dayScalar','sn1_hour','sn1_elev','hhmm','sn2_hour'} for a samples shot: the SN2 clock whose sun elevation (src/tools/sn2_sun_table.json,
    measured with the sunread verb: points [[hour, elev_deg], ...] on one side of noon, hour ascending) matches SN1's. None if no dayScalar/table."""
    for _, s, d in shots(None, {shot}):
        ip = os.path.join(d, "SN1", "info.json")
        ds = (jload(ip).get("camera") or {}).get("dayScalar") if os.path.isfile(ip) else None
        if ds is None or not os.path.isfile(SUN_TABLE):
            return None
        t1, e1 = sn1_sun(float(ds))
        pts = sorted(jload(SUN_TABLE)["points"])
        best = None
        for (h0, e0), (h1, e1b) in zip(pts, pts[1:]):   # linear interpolation inside the segment that brackets the target elevation
            if min(e0, e1b) <= e1 <= max(e0, e1b) and e0 != e1b:
                best = h0 + (h1 - h0) * (e1 - e0) / (e1b - e0); break
        if best is None:   # outside the measured range: clamp to the nearest point
            best = min(pts, key=lambda p: abs(p[1] - e1))[0]
        hh = int(best); mm = int(round((best - hh) * 60))
        if mm == 60: hh, mm = hh + 1, 0
        return {"dayScalar": float(ds), "sn1_hour": round(t1, 3), "sn1_elev": round(e1, 2), "sn2_max_elev": max(p[1] for p in pts), "hhmm": "%02d:%02d" % (hh, mm), "sn2_hour": round(best, 3)}
    return None


def cmd_plan(args):
    wps, missing = [], []
    for b, s, d in shots(args.get("biome"), args.get("shot")):
        p = os.path.join(d, "SN2", "plan.json")
        if not os.path.isfile(p):
            missing.append(s); continue
        for w in jload(p).get("waypoints", []):
            w = dict(w)
            if not args.get("no_env"):
                w["cmdAfter"], w["cmdWait"] = "envprobe", 3
            w["probeAfter"] = "sn1"   # terrain check (sn1probe) right after the shot; read back by `import` into info.json terrain_check
            if args.get("sun"):   # 2026-11-28: freeze SN2 time of day at the clock whose sun elevation matches the SN1 shot's (research/sn1/lighting.md)
                sun = sun_for(s)
                if sun:
                    w["pre"] = ["tod " + sun["hhmm"]] + list(w.get("pre", [])); w["sunlog"] = True; w["preWait"] = 4
                    if sun["sn1_elev"] > sun["sn2_max_elev"] + 0.5 and not args.get("no_sunrot"):   # SN2's arc peaks at ~51 deg: rotate the sun itself
                        w["pre"].insert(1, "sunrot %.2f" % sun["sn1_elev"])
                    w["_sun"] = sun
            for x in args.get("ppx") or []:   # --ppx "ev=0.8" (all waypoints) : in-memory fixed-exposure override sent before the shot
                w["pre"] = list(w.get("pre", [])) + ["ppx " + x]
            wps.append(w)
    if not wps:
        print("no shots with SN2/plan.json selected"); return 1
    if not args.get("no_warmup"):   # 2026-11-30: the first shot after a load is dark while shaders compile ("Loading Shaders..." in the HUD): shoot the first view once as a throw-away
        wu = dict(wps[0]); wu["name"] = "warmup"; wu.pop("probeAfter", None); wu.pop("cmdAfter", None); wu.pop("cmdWait", None)
        wps.insert(0, wu)
    plan = {"name": "samples", "worldLevel": None, "start": "new", "waypoints": wps, "settleSeconds": 15,
            "_note": "GENERATED by src/tools/samples.py plan (%s); do not edit, regenerate. See samples/README.md." % time.strftime("%Y-%m-%d %H:%M")}
    jsave(PLAN_OUT, plan)
    timeout = max(600, 300 + 30 * len(wps))
    print("OK %d waypoints -> %s%s" % (len(wps), os.path.relpath(PLAN_OUT, REPO), ("; no SN2/plan.json: " + ",".join(missing)) if missing else ""))
    print("run:  bash src/tools/autotest.sh samples --input engine --timeout %d" % timeout)
    return 0


# ------------------------------------------------------------------ import
STATE = re.compile(r"^\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)(?:\.\d+)?\] .*\bSTATE world=(\S+) pawn=\(([-\d.]+),([-\d.]+),([-\d.]+)\) "
                   r"cam=\(([-\d.]+),([-\d.]+),([-\d.]+)\) yaw=([-\d.]+) pitch=([-\d.]+)")


def states(run):
    out = []
    p = os.path.join(run, "UE4SS.log")
    if os.path.isfile(p):
        for line in open(p, encoding="utf-8", errors="replace"):
            m = STATE.match(line)
            if m:
                t = time.mktime(time.strptime(m.group(1), "%Y-%m-%d %H:%M:%S"))   # UE4SS.log stamps are local time
                out.append((t, m.group(2), [float(m.group(i)) for i in range(3, 6)], float(m.group(10))))
    return out


TILE = re.compile(r"\bTILE (\S+) .*\bmesh=StaticMesh (\S+) .*\bisVisible=(\S+)")
COUNT = re.compile(r"\bCOUNT staticMeshActors=(\d+) tagged_or_named=(\d+)")
TRACE = re.compile(r"\bTRACE cam=\(([^)]*)\) (?:HIT owner=(\S+) comp=(.*?) impact=\(([^)]*)\) dist=(\S+)|NOHIT)")


def terrain_check(run, wp, when="after"):
    """Parse the last 'SN1PROBE <wp>_sn1_<when>' block of the run's UE4SS.log (driver waypoint field probeAfter, verb sn1probe).
    loaded = the 40 m downward trace from the camera hit one of our SN1Terrain tile actors."""
    p = os.path.join(run, "UE4SS.log")
    if not os.path.isfile(p):
        return None
    tag = "SN1PROBE %s_sn1_%s " % (wp, when)
    blk = None
    for line in open(p, encoding="utf-8", errors="replace"):
        i = line.find(tag)
        if i < 0:
            continue
        body = line[i + len(tag):].rstrip("\n")
        if body.startswith("SHADERTEXT"):   # first line of a probe block: start a new block (a retried waypoint logs twice)
            blk = {"shader_text": body[len("SHADERTEXT "):], "tiles": [], "count": None, "trace": None}
        if blk is None:
            continue
        m = TILE.search(body)
        if m:
            blk["tiles"].append((m.group(1), m.group(2).rsplit("/", 1)[-1].split(".")[0], m.group(3) == "true"))
        m = COUNT.search(body)
        if m:
            blk["count"] = int(m.group(2))
        m = TRACE.search(body)
        if m:
            blk["trace"] = ({"hit": True, "owner": m.group(2), "component": m.group(3), "impact": m.group(4), "dist_cm": float(m.group(5))}
                            if m.group(2) else {"hit": False})
    if blk is None:
        return {"loaded": None, "why": "no SN1PROBE %s_sn1_after lines in UE4SS.log (plan without probeAfter?)" % wp}
    owners = {t[0]: t[1] for t in blk["tiles"]}
    tr = blk["trace"] or {"hit": False}
    on_tile = bool(tr.get("hit")) and tr.get("owner") in owners
    out = {"loaded": on_tile,
           "tiles": blk["count"], "tiles_visible": sum(1 for t in blk["tiles"] if t[2]),
           "trace_down_40m": tr, "trace_tile": owners.get(tr.get("owner")) if on_tile else None,
           "shader_text": blk["shader_text"]}
    if not on_tile:
        out["why"] = ("downward trace hit %s, not an SN1 tile" % tr.get("owner")) if tr.get("hit") else \
            "no hit within 40 m below the camera (seabed farther away, or terrain not loaded)"
    return out


def sunread(run, wp):
    """Last 'SUNREAD <wp> k=v ...' line of the run's UE4SS.log as a dict of floats (verb sunread, driver waypoint field sunlog)."""
    p = os.path.join(run, "UE4SS.log")
    if not os.path.isfile(p):
        return None
    tag = "SUNREAD %s " % wp
    out = None
    for line in open(p, encoding="utf-8", errors="replace"):
        i = line.find(tag)
        if i >= 0:
            kv = {}
            for m in re.finditer(r"(\w+)=(-?[\d.]+(?:e-?\d+)?)", line[i + len(tag):]):
                kv[m.group(1)] = float(m.group(2))
            out = kv
    return out


def cmd_import(args):
    run = os.path.abspath(args["pos"][0])
    c = cfg()
    plan = jload(os.path.join(run, "plan.json"))
    wps = {w["name"]: w for w in plan.get("waypoints", [])}
    rows = []
    with open(os.path.join(run, "manifest.tsv"), encoding="utf-8") as f:
        hdr = f.readline().rstrip("\n").split("\t")
        rows = [dict(zip(hdr, l.rstrip("\n").split("\t"))) for l in f if l.strip()]
    if args.get("shot"):
        rows = [r for r in rows if r["waypoint"] in args["shot"]]
    count = {}
    for r in rows:
        count[r["waypoint"]] = count.get(r["waypoint"], 0) + 1
    known = {s: d for _, s, d in shots()}
    sts, build = states(run), game_build(c)
    ws = c.get("SN2_WORKSPACE")
    rel_run = ("<Workspace>/" + os.path.relpath(run, ws).replace("\\", "/")) if ws else os.path.basename(run)
    rc = 0
    for r in rows:
        wp = r["waypoint"]
        d = os.path.join(SAMPLES, args["biome"], wp) if args.get("biome") else known.get(wp)
        if d is None:
            print("SKIP %s: no samples/*/%s folder (pass --biome to create one)" % (wp, wp)); rc = 1; continue
        src = os.path.join(run, "shots", r["file"])
        if not os.path.isfile(src):
            print("SKIP %s: %s missing" % (wp, src)); rc = 1; continue
        out = os.path.join(d, "SN2")
        os.makedirs(out, exist_ok=True)
        name = "shot.png" if count[wp] == 1 else "shot_k%s.png" % r["k"]
        shutil.copy2(src, os.path.join(out, name))
        unix = float(r["unixTime"])
        utc, local = times(unix)
        px, py = float(r["pawnX"]), float(r["pawnY"])
        st = [s for s in sts if abs(s[2][0] - px) < 1 and abs(s[2][1] - py) < 1 and s[0] <= unix + 1]
        st = st[-1] if st else None
        target = dict(wps[wp]) if wp in wps else None
        if target:
            for k in ("cmdAfter", "cmdWait", "probeAfter", "pre", "preWait", "sunlog", "_sun"):
                target.pop(k, None)
        tc = terrain_check(run, wp)
        diag = {}   # 2026-11-28: diagnostic pre-shot verbs of the run's plan (frozen time of day, in-memory exposure) + the measured sun
        w0 = wps.get(wp) or {}
        if w0.get("pre"): diag["pre"] = w0["pre"]
        if w0.get("_sun"): diag["sn1_sun_target"] = w0["_sun"]
        sr = sunread(run, wp)
        if sr: diag["sn2_sun_measured"] = sr
        info = {
            "game": "SN2", "shot": wp, "biome": os.path.basename(os.path.dirname(d)), "image": name,
            "capture_time_utc": utc, "capture_time_local": local,
            "world": st[1] if st else None, "game_build": build, "run": rel_run, "plan": plan.get("name"),
            "target": target,
            "measured": {"pawn": [px, py, float(r["pawnZ"])], "camera": [float(r["camX"]), float(r["camY"]), float(r["camZ"])],
                         "yaw": float(r["yaw"]), "pitch": st[3] if st else None},
            "image_size": png_size(src),
            "terrain_check": tc,
            "notes": "",
        }
        if diag: info["diag"] = diag
        ip = os.path.join(out, "info.json")
        if os.path.isfile(ip):
            try:
                old = jload(ip)
                if old.get("image") == name and old.get("run") == rel_run:
                    info["notes"] = old.get("notes", "")
            except ValueError:
                pass
        jsave(ip, info)
        pp = os.path.join(out, "plan.json")
        if not os.path.isfile(pp) and target:
            jsave(pp, {"name": "sn1cmp_" + wp, "worldLevel": None, "start": "new", "waypoints": [target], "settleSeconds": 15})
        if args.get("move"):
            os.remove(src)
        print("OK %s -> %s (%s)" % (r["file"], os.path.relpath(os.path.join(out, name), REPO).replace("\\", "/"), utc))
        if tc and tc.get("loaded"):
            print("   terrain: loaded (trace hit %s at %.0f cm; %s/%s tiles visible; %s)" % (
                tc["trace_tile"], tc["trace_down_40m"]["dist_cm"], tc["tiles_visible"], tc["tiles"], tc["shader_text"]))
        else:
            print("   terrain: NOT CONFIRMED - %s" % (tc or {}).get("why", "no UE4SS.log"))
    return rc


# ------------------------------------------------------------------ analyze
def stats(img):
    import numpy as np
    a = np.asarray(img.convert("RGB").resize((480, 270)), dtype=np.float64) / 255.0
    lum = 0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]
    m = a.reshape(-1, 3).mean(0)
    thirds = [a[i * 90:(i + 1) * 90].reshape(-1, 3).mean(0) for i in range(3)]
    return {
        "mean_rgb": [round(float(x) * 255, 1) for x in m],
        "lum_mean": round(float(lum.mean()) * 255, 1),
        "lum_std": round(float(lum.std()) * 255, 1),
        "blue_over_red": round(float(m[2] / max(m[0], 1e-6)), 3),
        "top_mid_bottom_rgb": [[round(float(x) * 255, 1) for x in t] for t in thirds],
    }


def cmd_analyze(args):
    from PIL import Image, ImageDraw
    rc, table = 0, []
    for b, s, d in shots(args.get("biome"), args.get("shot")):
        p1, p2 = os.path.join(d, "SN1", "shot.png"), os.path.join(d, "SN2", "shot.png")
        if not (os.path.isfile(p1) and os.path.isfile(p2)):
            print("SKIP %s/%s: needs SN1/shot.png and SN2/shot.png" % (b, s)); rc = 1; continue
        i1, i2 = Image.open(p1), Image.open(p2)
        s1, s2 = stats(i1), stats(i2)
        n1 = jload(os.path.join(d, "SN1", "info.json")) if os.path.isfile(os.path.join(d, "SN1", "info.json")) else {}
        n2 = jload(os.path.join(d, "SN2", "info.json")) if os.path.isfile(os.path.join(d, "SN2", "info.json")) else {}
        dm = [round(s2["mean_rgb"][k] - s1["mean_rgb"][k], 1) for k in range(3)]
        met = {"biome": b, "shot": s, "analyzed_utc": times(time.time())[0],
               "sn1_capture_utc": n1.get("capture_time_utc") or n1.get("utc"), "sn2_capture_utc": n2.get("capture_time_utc"),
               "sn2_run": n2.get("run"), "SN1": s1, "SN2": s2, "delta_mean_rgb_sn2_minus_sn1": dm,
               "mean_colour_distance": round(sum(x * x for x in dm) ** 0.5, 1),
               "sn2_terrain_loaded": (n2.get("terrain_check") or {}).get("loaded")}
        jsave(os.path.join(d, "metrics.json"), met)
        W, H, CAP = 960, 540, 22
        sheet = Image.new("RGB", (2 * W, H + CAP), (20, 20, 20))
        g = ImageDraw.Draw(sheet)
        sheet.paste(i1.convert("RGB").resize((W, H)), (0, CAP))
        sheet.paste(i2.convert("RGB").resize((W, H)), (W, CAP))
        g.text((6, 5), "SN1  %s/%s  %s" % (b, s, (met["sn1_capture_utc"] or "")[:19]), fill=(255, 255, 255))
        g.text((W + 6, 5), "SN2  %s  %s" % ((met["sn2_capture_utc"] or "")[:19], met["sn2_run"] or ""), fill=(255, 255, 255))
        sheet.save(os.path.join(d, "compare.png"))
        table.append(met)
    if table:
        print("%-28s %-22s %-22s %8s %8s %8s %8s  %s" % ("shot", "SN1 mean rgb", "SN2 mean rgb", "B/R sn1", "B/R sn2", "lum1/2", "colDist", "SN2 terrain"))
        for m in table:
            tl = {True: "loaded", False: "NOT CONFIRMED", None: "unknown (no probe)"}[m["sn2_terrain_loaded"]]
            print("%-28s %-22s %-22s %8.2f %8.2f %8s %8.1f  %s" % (
                m["biome"] + "/" + m["shot"], "(%.0f,%.0f,%.0f)" % tuple(m["SN1"]["mean_rgb"]), "(%.0f,%.0f,%.0f)" % tuple(m["SN2"]["mean_rgb"]),
                m["SN1"]["blue_over_red"], m["SN2"]["blue_over_red"], "%.0f/%.0f" % (m["SN1"]["lum_mean"], m["SN2"]["lum_mean"]),
                m["mean_colour_distance"], tl))
        print("compare.png + metrics.json written in each shot folder; next: view each compare.png and write analysis.md (samples/README.md)")
    return rc


def main():
    a = sys.argv[1:]
    if not a or a[0] not in ("list", "plan", "import", "analyze"):
        print(__doc__); return 2
    verb, rest, args = a[0], a[1:], {"pos": []}
    i = 0
    while i < len(rest):
        x = rest[i]
        if x in ("--biome",):
            args["biome"] = rest[i + 1]; i += 2
        elif x == "--shot":
            args["shot"] = set(rest[i + 1].split(",")); i += 2
        elif x == "--move":
            args["move"] = True; i += 1
        elif x == "--no-env":
            args["no_env"] = True; i += 1
        elif x == "--no-warmup":
            args["no_warmup"] = True; i += 1
        elif x == "--no-sunrot":
            args["no_sunrot"] = True; i += 1
        elif x == "--sun":
            args["sun"] = True; i += 1
        elif x == "--ppx":
            args.setdefault("ppx", []).append(rest[i + 1]); i += 2
        else:
            args["pos"].append(x); i += 1
    if verb == "import" and len(args["pos"]) != 1:
        print(__doc__); return 2
    return {"list": cmd_list, "plan": cmd_plan, "import": cmd_import, "analyze": cmd_analyze}[verb](args)


if __name__ == "__main__":
    sys.exit(main())
