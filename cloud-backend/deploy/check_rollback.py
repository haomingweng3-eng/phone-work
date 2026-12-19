"""Exercise two installed backend revisions on a disposable fixture; never open a live DB."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

STEP = """
from pathlib import Path
import sqlite3
import sys
from app.db import Database

stage = sys.argv[1]
db = Database(Path('fixture.db'))
if stage == 'create':
    db.register_device('fixture-token', 'test-phone')
    db.add_message('thread-bot-guide','bot-guide','bot','before',meta={'cards':[
        {'schema_version':1,'kind':'result','data':{'count':1},'source_refs':['synthetic']}]})
    Path('station').write_text(db.get_setting('workstation_id'))
    with sqlite3.connect('backup.db') as backup:
        db._conn.backup(backup)
elif stage == 'rollback':
    db.add_message('thread-bot-guide','bot-guide','user','after')
assert db.get_setting('workstation_id') == Path('station').read_text()
assert db.device_for('fixture-token') == 'test-phone'
rows = db.list_messages('thread-bot-guide')
assert rows[0]['meta']['cards'][0]['kind'] == 'result'
assert [r['content'] for r in rows] == (['before'] if stage=='create' else ['before','after'])
assert db._conn.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
db.close()
if stage == 'restore':
    with sqlite3.connect('backup.db') as backup, sqlite3.connect('restored.db') as restored:
        backup.backup(restored)
    restored = Database(Path('restored.db'))
    assert restored.device_for('fixture-token') == 'test-phone'
    assert [r['content'] for r in restored.list_messages('thread-bot-guide')] == ['before']
    restored.close()
print(stage, 'PASS')
"""

if __name__ == '__main__':
    current, previous = [Path(x).resolve(strict=True) for x in sys.argv[1:]]
    with tempfile.TemporaryDirectory() as folder:
        for stage, release in [('create',current),('rollback',previous),('restore',current)]:
            subprocess.run([sys.executable,'-B','-c',STEP,stage],cwd=folder,check=True,
                env=dict(os.environ,PYTHONPATH=str(release),GROKBOT_DATA_DIR=folder,
                         GROKBOT_WORKSPACE_DIR=folder,PYTEST_CURRENT_TEST='rollback'))
