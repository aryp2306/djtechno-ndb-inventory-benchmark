import json,platform,shutil,subprocess
from pathlib import Path
report={'platform':platform.platform(),'python':platform.python_version(),
    'docker_available':bool(shutil.which('docker')),
    'mysql_oracle_ndb_binary_available':bool(shutil.which('ndbd')),
    'database_benchmark_executed':False,
    'purpose':'Feasibility check, NOT evidence of MySQL benchmark execution'}
if shutil.which('docker'):
    x=subprocess.run(['docker','info','--format','{{.ServerVersion}}'],capture_output=True,text=True,timeout=20)
    report['docker_daemon_accessible']=(x.returncode==0)
    report['docker_server_version']=x.stdout.strip() if x.returncode==0 else None
p=Path('artifacts/environment_check.json');p.parent.mkdir(exist_ok=True,parents=True)
p.write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
