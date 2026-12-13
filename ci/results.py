"""Summarize the fresh logs, including partial failures, without application data."""
import json
import re
from pathlib import Path

out = Path('artifacts')
checks = []
for line in (out/'status.txt').read_text().splitlines():
    label, code = line.split()
    log = (out/(label+'.log')).read_text(errors='replace')
    result = {'name': label, 'exit_code': int(code), 'log': label+'.log'}
    counts = re.findall(r'^Ran (\d+) tests? in ', log, flags=re.MULTILINE)
    if counts:
        result['unittest_count'] = sum(map(int, counts))
        result['skipped'] = sum(map(int, re.findall(r'skipped=(\d+)', log)))
    checks.append(result)
(out/'TEST-RESULT.json').write_text(json.dumps({'hardware':False, 'checks':checks},indent=2)+'\n')
