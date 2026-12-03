"""Complete raw finding comparison; disappearance is not proof of a vendor patch."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import zipfile

BASELINE_SHA256='d0621b2bb994ed4ff3d0d7ee341524d9519ae281316bc1c6edf9a77d0b34ab10'


def exposure(package):
    if 'sqlite' in package or 'expat' in package or 'zstd' in package:
        return 'Native structured-data parser: GIS/document ingestion may reach this library. Private roles, upload bounds/scanning and nonroot isolation reduce exposure but do not patch it. Review vendor guidance and actual parser imports.'
    if 'ssl' in package or 'gnutls' in package or package.startswith('libc') or 'python' in package:
        return 'Runtime/network/parser dependency is present. Approved endpoint allowlists, TLS verification, rate limits and bounded input remain required; do not assume an unused or unreachable vulnerable function without call-path evidence.'
    return 'Base-system/local utility remains present. Backend is nonroot, read-only and capability-free; no arbitrary command execution is authorized. This constrains privileged/local attack paths but is not elimination, a host waiver or a patch.'


def read_reports(source):
    source=Path(source)
    if source.is_file():
        raw=source.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=BASELINE_SHA256:
            raise ValueError('Historical NOC137B artifact checksum mismatch')
        with zipfile.ZipFile(source) as z:
            entries=[v for v in z.infolist() if re.fullmatch(r'image-\d+\.json',Path(v.filename).name)]
            if not entries or sum(v.file_size for v in entries)>128*1024*1024:
                raise ValueError('Missing or excessive raw scan evidence')
            reports=[(v.filename,json.loads(z.read(v))) for v in entries]
    else:
        reports=[(p.name,json.loads(p.read_text())) for p in sorted(source.glob('image-*.json'))]
    if not reports:raise ValueError('No raw image reports')
    result=[]
    for name,body in reports:
        identity=body.get('Metadata',{}).get('ImageID')
        if not re.fullmatch(r'sha256:[a-f0-9]{64}',identity or '') or not body.get('Results'):
            raise ValueError('Image identity/results missing')
        findings=[]
        for target in body['Results']:
            for row in target.get('Vulnerabilities',[]):
                # Preserve the whole scanner record and its vendor references, not just severity counts.
                findings.append({'target':target.get('Target'),'type':target.get('Type'),'raw':row,
                    'disposition':'UPDATE_AVAILABLE_REVIEW' if row.get('FixedVersion') else 'UNRESOLVED_VENDOR_REVIEW',
                    'exposure':exposure(row['PkgName'])})
        result.append({'scan':name,'image_id':identity,'findings':findings,'count':len(findings)})
    return result


def compare(before,after):
    def keys(reports):
        return {(v['raw']['VulnerabilityID'],v['raw']['PkgName'],v['raw'].get('InstalledVersion'))
                for r in reports for v in r['findings']}
    return {'before':before,'after':after,'removed_rows':sorted(keys(before)-keys(after)),
            'new_rows':sorted(keys(after)-keys(before)),
            'warning':'Removed rows/package versions are not proof of patching. Historical advisories and legal/operator gates remain independently reviewed.'}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--before',required=True);p.add_argument('--after',required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    result=compare(read_reports(a.before),read_reports(a.after))
    a.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'before_images':[(r['image_id'],r['count']) for r in result['before']], 'after_images':[(r['image_id'],r['count']) for r in result['after']], 'removed_rows':result['removed_rows'],'new_rows':result['new_rows'],'warning':result['warning']}))
