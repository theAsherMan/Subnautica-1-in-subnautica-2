#!/usr/bin/env bash
# Pass/fail check of an in-game area verification run (plan sn1area_<area>, made by sn1_area_plan.py).
#   bash src/tools/sn1_import_check_run.sh <run folder> <set> [<set> ...]
# Pass = for every set a line "SN1PROBE <set>_cell TRACE ... HIT" in UE4SS.log (terrain loaded under that cell's waypoint, camera line trace down hit a
# StaticMeshComponent), and the last "BPROBE SN1TERRAIN actors=N comps=N groundSurface=N" has N>0 and groundSurface == comps; and no crash folder content.
RUN="$1"; shift
L="$RUN/UE4SS.log"; bad=0
[ -f "$L" ] || { echo "CHECK FAIL: no $L"; exit 1; }
for s in "$@"; do
  hit="$(grep -a "SN1PROBE ${s}_cell TRACE" "$L" | tail -1)"
  case "$hit" in
    *" HIT "*)
      echo "CHECK ${s}: trace HIT -> $(echo "$hit" | sed 's/.*TRACE//' | cut -c1-200)"
      # the camera must be inside this cell's XY bounds (plan waypoint cellBounds, UE cm), else the teleport was missed/not awaited
      cam="$(echo "$hit" | sed -n 's/.*TRACE cam=(\([-0-9]*\),\([-0-9]*\),\([-0-9]*\)).*/\1 \2/p')"
      if [ -f "$RUN/plan.json" ] && [ -n "$cam" ]; then
        inb="$(python -I "$(dirname "$0")/sn1_cell_bounds_check.py" "$RUN/plan.json" "$s" $cam | tr -d '\r')"
        case "$inb" in
          OK*) echo "CHECK ${s}: camera inside cell bounds ($inb)";;
          *) echo "CHECK ${s}: FAIL camera outside cell bounds ($inb)"; bad=1;;
        esac
      fi;;
    "") echo "CHECK ${s}: FAIL no SN1PROBE TRACE line (waypoint not reached?)"; bad=1;;
    *) echo "CHECK ${s}: FAIL trace NOHIT (terrain not loaded or no collision): $(echo "$hit" | sed 's/.*TRACE//' | cut -c1-120)"; bad=1;;
  esac
done
g="$(grep -a "BPROBE SN1TERRAIN" "$L" | tail -1 | sed 's/.*BPROBE //')"
echo "CHECK ground: $g"
a="$(echo "$g" | sed -n 's/.*actors=\([0-9]*\).*/\1/p')"; c="$(echo "$g" | sed -n 's/.*comps=\([0-9]*\).*/\1/p')"; gs="$(echo "$g" | sed -n 's/.*groundSurface=\([0-9]*\).*/\1/p')"
if [ -z "$a" ] || [ "$a" = 0 ] || [ "$c" != "$gs" ]; then echo "CHECK ground: FAIL (need actors>0 and groundSurface == comps)"; bad=1; fi
if [ -d "$RUN/crash" ] && [ -n "$(ls -A "$RUN/crash" 2>/dev/null)" ]; then echo "CHECK crash: FAIL crash folder not empty"; bad=1; fi
[ $bad = 0 ] && echo "CHECK PASS" || echo "CHECK FAILED"
exit $bad
