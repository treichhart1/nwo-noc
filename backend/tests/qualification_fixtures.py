"""Forged unit records, never executed capacity evidence."""
def companion(count,*,cycles=178,gets=24):
    resources={'cpu_max':'200000 100000','memory_max':'805306368','membership':'0::/','cgroup_inode':42}
    return {'round_correlation':'nonblocking_shared_counter','execution_layout':'isolated_process_same_cgroup','resources':resources,'final_resources':dict(resources),'parent_resources':dict(resources),'customer_mappings':count,'successful_authentications':48 if cycles>=1800 else 4,'worker_threads':1,'dashboard_http_concurrency':1,'database_pool_size':1,'pool_checked_out_at_stop':0,'same_backend_resource_limit':True,'fixture_http_requests':gets,'errors':[],
        'cycles':[{'dashboard_http_seconds':0.02,'canonical_tickets':1,'summary':{'active_services':count,'active_customers':count,'counts_reconciled':True}} for _ in range(cycles)]}
