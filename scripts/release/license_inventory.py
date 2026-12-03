"""Evidence-linked license inventory. No automatic license or deployment approval."""
import argparse
import hashlib
import json
from pathlib import Path


def inventory(paths):
    rows=[]
    for root in paths:
        for file in sorted(Path(root).rglob('*.json')) if Path(root).is_dir() else [Path(root)]:
            raw=file.read_bytes();body=json.loads(raw);digest=hashlib.sha256(raw).hexdigest()
            if not isinstance(body,dict):continue
            for p in body.get('packages',[]) if body.get('spdxVersion') else []:
                rows.append({'name':p['name'],'version':p.get('versionInfo'),'declared':p.get('licenseDeclared','NOASSERTION'),
                    'concluded':p.get('licenseConcluded','NOASSERTION'),'source':str(file),'source_sha256':digest,
                    'status':'OPERATOR ACTION REQUIRED','scope':'Exact SPDX source; preserve notices, review distribution/source obligations. Unknown is not permissive.'})
            for target in body.get('Results',[]):
                for p in target.get('Licenses',[]):
                    rows.append({'name':p.get('PkgName'),'version':p.get('PkgVersion'),'declared':p.get('Name','NOASSERTION'),
                        'source':str(file),'source_sha256':digest,'status':'OPERATOR ACTION REQUIRED',
                        'scope':'Scanner-observed license; verify exact component and upstream terms; not legal clearance.'})
    if not rows:raise ValueError('No source/container license evidence supplied')
    return {'status':'OPERATOR ACTION REQUIRED','complete_for_supplied_artifacts_only':True,'rows':rows,
            'redis':'Pinned Redis7.4.12 remains RSALv2 OR SSPLv1; no replacement or Redis8/AGPL inference.',
            'datasets':'Separate dataset acquisition/attribution/retention approvals required, including restricted FCC Fabric.'}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('paths',nargs='+');p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    result=inventory(a.paths)
    a.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'inventory_rows':len(result['rows']),'unknown_declarations':sum(r['declared']=='NOASSERTION' for r in result['rows']),'status':result['status']}))
