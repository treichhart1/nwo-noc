"""Explicitly authorized isolated qualification. No production publish/install."""
import argparse
from datetime import datetime,timezone
import hashlib,json,os,subprocess,sys,uuid
from pathlib import Path
from qualification_preflight import preflight,inputs,IMAGE

ROOT=Path(__file__).resolve().parents[2]


def prepare(args):
    sha=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True,timeout=30).strip();tree=subprocess.check_output(['git','rev-parse','HEAD^{tree}'],cwd=ROOT,text=True,timeout=30).strip()
    if subprocess.check_output(['git','status','--porcelain'],cwd=ROOT,text=True,timeout=30):raise ValueError('Clean reviewed checkout required')
    reports=[]
    for path in args.security.glob('image-*.json'):
        if not path.is_file() or path.is_symlink() or path.stat().st_size>50*1024**2:raise ValueError('Bounded regular scanner report required')
        body=json.loads(path.read_text());reports.append((path,body.get('Metadata',{}).get('ImageID')))
    data={'purpose':'offline-qualification-only','source_commit':sha,'source_tree':tree,'authorization_reference':args.authorization_reference,'lease_expires_at':args.lease_expires_at,'customer_profile':args.customers,'devices':args.devices}
    for role,ref in [('backend',args.backend),('postgres',args.postgres)]:
        if not IMAGE.fullmatch(ref):raise ValueError('Use exact immutable scanned image IDs, never mutable tags')
        ident=subprocess.check_output(['docker','image','inspect','--format','{{.Id}}',ref],text=True,timeout=30).strip()
        paths=[p for p,i in reports if i==ident]
        if len(paths)!=1:raise ValueError('One complete scan of each exact image required')
        data[role]={'image_id':ident,'scan':str(paths[0].resolve()),'scan_sha256':hashlib.sha256(paths[0].read_bytes()).hexdigest()}
    # Input review is an isolated-test approval, never an Ed25519 production signature.
    with open(args.inputs,'x',opener=lambda p,f:os.open(p,f|os.O_NOFOLLOW,0o600)) as stream:json.dump(data,stream,indent=2);stream.write('\n')
    print(json.dumps({'status':'REVIEW_REQUIRED','inputs':str(args.inputs),'production_authorized':False}))


def plan(data,phase,directory):
    common=[sys.executable,str(ROOT/'scripts/release/pilot_benchmark.py'),'--backend',data['backend']['image_id'],'--postgres',data['postgres']['image_id'],*(['--devices',str(data['devices'])] if data.get('devices',1000)!=1000 else [])]
    if phase=='six-hour':return [common+['--output',str(directory/'six-hour.json'),'--six-hour-diagnostic','--longrun-customers',str(data['customer_profile'])]]
    if phase=='original':return [common+['--output',str(directory/'standard.json'),'--require-target','--support-load','--verify-source'],common+['--output',str(directory/'sustained.json'),'--soak','--require-target','--support-load','--verify-source'],common+['--output',str(directory/'mature.json'),'--mature-diagnostic','--verify-source']]
    if phase=='matched':return [common+['--output',str(directory/('matched-'+layout+'.json')),'--matched-layout',layout] for layout in ['inline','process']]
    if phase=='combined':return [common+['--output',str(directory/f'combined-{run}-{cap}.json'),'--combined-diagnostic','--combined-profile',str(cap)] for run in [1,2] for cap in [500,1000,2500]]
    raise ValueError('Unknown phase')


def run(args):
    data=inputs(args.inputs,phase=args.phase);commands=plan(data,args.phase,args.evidence)
    if not args.execute:
        print(json.dumps({'status':'PLAN_ONLY','commands':commands,'host_changes':False,'production_authorized':False},indent=2));return 0
    report=preflight(args.inputs,args.evidence,args.phase,probe=True)
    if report['status']!='PASS':print(json.dumps(report));return 2
    directory=args.evidence/('run-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8]);directory.mkdir(mode=0o700)
    (directory/'preflight.json').write_text(json.dumps(report,indent=2)+'\n')
    commands=plan(data,args.phase,directory);results=[]
    try:
        for n,command in enumerate(commands):
            # The entire phase lease was checked before execution. Stop safely if
            # it expires; never forge a future uptime or source attestation.
            expires=datetime.fromisoformat(data['lease_expires_at'].replace('Z','+00:00'))
            if datetime.now(timezone.utc)>=expires:raise ValueError('Execution lease expired; all completed evidence retained')
            with open(directory/f'command-{n}.log','x',opener=lambda p,f:os.open(p,f|os.O_NOFOLLOW,0o600)) as log:
                result=subprocess.run(command,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,check=False,timeout=28000)
            results.append({'command_index':n,'return_code':result.returncode})
        # No approved release or signing operation is performed here.
        if args.phase=='original':
            # The mature profile records its rounds without judging them; the phase must judge them.
            from pilot_benchmark import require_mature
            try:require_mature(json.loads((directory/'mature.json').read_text()),devices=data.get('devices',1000));code=0
            except (OSError,ValueError) as error:code=1;print(json.dumps({'mature_check':str(error)}))
            results.append({'check':'mature','return_code':code})
        if args.phase=='combined':
            for run in [1,2]:
                paths=[str(directory/f'combined-{run}-{cap}.json') for cap in [500,1000,2500]]
                result=subprocess.run([sys.executable,str(ROOT/'scripts/release/combine_workloads.py'),'--profiles',*paths,'--output',str(directory/f'combined-{run}.json')],cwd=ROOT,check=False,timeout=120);results.append({'reconciliation':run,'return_code':result.returncode})
    finally:
        summary={'source_commit':data['source_commit'],'source_tree':data['source_tree'],'phase':args.phase,'devices':data.get('devices',1000),'results':results,'status':'PASS' if len(results)>=len(commands) and all(r['return_code']==0 for r in results) else 'FAIL','production_authorized':False}
        (directory/'execution.json').write_text(json.dumps(summary,indent=2)+'\n')
        files=sorted(p for p in directory.rglob('*') if p.is_file() and p.name!='SHA256SUMS');(directory/'SHA256SUMS').write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.relative_to(directory).as_posix()+'\n' for p in files));print(json.dumps(summary))
    return 0 if summary['status']=='PASS' else 1


if __name__=='__main__':
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='command',required=True)
    prep=sub.add_parser('prepare');prep.add_argument('--customers',type=int,choices=(500,1000,2500),required=True);prep.add_argument('--devices',type=int,choices=(500,1000),default=1000);prep.add_argument('--backend',required=True);prep.add_argument('--postgres',required=True);prep.add_argument('--security',type=Path,required=True);prep.add_argument('--authorization-reference',required=True);prep.add_argument('--lease-expires-at',required=True);prep.add_argument('--inputs',type=Path,required=True)
    start=sub.add_parser('run');start.add_argument('--inputs',type=Path,required=True);start.add_argument('--evidence',type=Path,required=True);start.add_argument('--phase',choices=('original','combined','matched','six-hour'),required=True);start.add_argument('--execute',action='store_true')
    args=p.parse_args()
    if args.command=='prepare':prepare(args)
    else:raise SystemExit(run(args))
