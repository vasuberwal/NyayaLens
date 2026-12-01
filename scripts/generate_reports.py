"""Generate an honest status report; measured metrics are never synthesized."""
from pathlib import Path
import json
from backend.app.store import connect

def main():
 with connect() as c:
  counts={r['status']:r['n'] for r in c.execute('SELECT status,count(*) n FROM pairs GROUP BY status')}
 gold=c.execute('SELECT count(*) FROM adjudications').fetchone()[0]
 report={'pair_counts':counts,'human_gold':gold,'gold_target':300,'evaluation':'Not yet evaluated','results':None}
 Path('reports').mkdir(exist_ok=True);Path('reports/status.json').write_text(json.dumps(report,indent=2),encoding='utf8')
 print(json.dumps(report,indent=2))
if __name__=='__main__':main()
