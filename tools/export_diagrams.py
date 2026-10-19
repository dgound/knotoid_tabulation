#!/usr/bin/env python3
"""Export the original catalogue PDF paths as web SVGs (no new layout)."""
import argparse,csv,hashlib,json
from pathlib import Path
import fitz
p=argparse.ArgumentParser();p.add_argument('--manuscript',type=Path,required=True);p.add_argument('--site',type=Path,required=True);args=p.parse_args()
report=[]
for space,folder,table in [('planar','plane','primes_5_crossings_plane.txt'),('spherical','sphere','primes_6_crossings_sphere_with_external_region.txt')]:
 for row in csv.DictReader((args.manuscript/'figures'/folder/table).open(),delimiter='\t'):
  source=args.manuscript/'figures'/folder/(row['name']+'.pdf')
  doc=fitz.open(source);assert len(doc)==1
  dest=args.site/'assets'/space/(row['name']+'.svg');dest.parent.mkdir(parents=True,exist_ok=True)
  dest.write_text(doc[0].get_svg_image())
  report.append({'space':space,'id':row['name'],'sourceSha256':hashlib.sha256(source.read_bytes()).hexdigest(),'svgSha256':hashlib.sha256(dest.read_bytes()).hexdigest()})
(args.site/'assets'/'provenance.json').write_text(json.dumps(report,indent=2)+'\n')
print('Exported',len(report),'original vector diagrams.')
