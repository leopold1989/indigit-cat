from pathlib import Path
import json,sys
root=Path(sys.argv[1])
target=('yaw_rad','roll_rad','pitch_rad','y_m','z_s_m')
for f in sorted(root.glob('[pqr][0-9]*.command.json')):
 c=json.loads(f.read_text());d=root/c['label']/'vector.json'
 if c['exitCode']:
  print(c['label'],'FAIL',(root/c['stderr']).read_text().splitlines()[-1]);continue
 if not d.exists():continue
 a=json.loads(d.read_text())
 print(c['label'],[(k,round(a[k]['coarse_mid_max_over_floor'],2),round(a[k]['mid_fine_max_over_floor'],2),
     len(a[k]['pointwise_increase_above_floor_s']),len(a[k]['resolved_sign_reversal_s']))
     for k in target])
