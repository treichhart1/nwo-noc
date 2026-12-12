"""Describe every same-host component measurement. Not acceptance or root proof."""
import argparse,json,statistics
from pathlib import Path
from pilot_benchmark import require_matched


def summarize(paths):
    reports=[json.loads(Path(p).read_text()) for p in paths]
    for r in reports:require_matched(r)
    if [r['matched_layout'] for r in reports]!=['inline','process']:raise ValueError('Both predetermined layouts required')
    for key in ['controller_boot_id_sha256','backend','postgres','source_commit','source_tree','host_cpus','host_memtotal','limits','postgres_settings','volume_filesystems']:
        if reports[0].get(key)!=reports[1].get(key):raise ValueError('Unmatched comparison: '+key)
    if not reports[0].get('controller_boot_id_sha256'):raise ValueError('Controller boot identity required')
    output=[]
    for report in reports:
        row=report['records'][0];models=sorted({r['runtime_diagnostics']['cpu']['model'] for r in row['rounds']})
        for mode in 'ABCDEF':
            rounds=[r for r in row['rounds'] if r['component_mode']==mode]
            if len(rounds)!=20:raise ValueError('Every component requires all20 predetermined measurements')
            values=[r['elapsed_seconds'] for r in rounds]
            output.append({'layout':report['matched_layout'],'mode':mode,'cpu_models':models,'minimum_seconds':min(values),'median_seconds':statistics.median(values),'maximum_seconds':max(values),'slow_rounds':[r['round'] for r in rounds if r['elapsed_seconds']>15],'all_rounds_seconds':values,'median_monitor_cpu_seconds':statistics.median(r['resources']['cpu_seconds'] for r in rounds),'gc_total_ms':[sum(g['total_ms'] for g in r['runtime_diagnostics']['gc'].values()) for r in rounds],'peak_cgroup_memory_bytes':max(r['resources']['diagnostic_end']['cgroup_v2'].get('memory.peak',0) for r in rounds)})
    if output[0]['cpu_models']!=output[6]['cpu_models']:raise ValueError('Different hardware model; not matched')
    return {'scope':'Same executor/image/resource profile; component order counterbalanced within each layout. Not original/combined/six-hour acceptance. Instrumented layouts run sequentially; residual temporal host variation must be reviewed. All240rounds retained.','profiles':output}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('reports',nargs=2,type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args();result=summarize(a.reports);a.output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
