#!/usr/bin/env bash
# Linux only: confirm that the isolated report and severity gate use committed data.
set -eu
cd "$(dirname "$0")/.."
cli="$PWD/plugins/repo-guard/skills/review-repo/scripts/guard.py"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp -R tests/fixture "$tmp/demo"
cd "$tmp/demo"
git init -q
git add .
git -c user.name=Demo -c user.email=demo@example.org commit -qm snapshot
echo bad > reports/sample.json
python3 -IB "$cli" ci --isolated --output isolated --require-reports --strict
test -s isolated/results.sarif
result=0
python3 -IB "$cli" ci --isolated --output policy --fail-on low || result=$?
test "$result" = 3
test -s policy/findings.jsonl
echo 'PASS: isolated CI and policy exit status'
# A real bubblewrap boundary for both sides of the text API worker.
python3 -IB - "$(dirname "$cli")" <<'PY'
import json,sys
sys.path.insert(0,sys.argv[1])
from repo_guard.broker import transform
spec={"provider":"openai","model":"demo","options":["verified"],"limit":512,"prompt":"sample"}
body=transform("request",spec,True)
assert body["messages"][-1]["content"]=="sample"
assert "tools" not in body
spec["raw"]=json.dumps({"id":"test","usage":{"prompt_tokens":33,"completion_tokens":8},"choices":[{"finish_reason":"stop","message":{"content":json.dumps({"verdict":"verified","evidence":"example"})}}]})
assert transform("response",spec,True)["verdict"]=="verified"
print("PASS: sandboxed API request and response workers")
PY
python3 -IB - "$(dirname "$cli")" <<'PY'
from argparse import Namespace
from unittest.mock import patch
from pathlib import Path
import json,subprocess,sys
sys.path.insert(0,sys.argv[1])
from repo_guard import sandbox,broker,panel,runs
sandbox.check()
args=Namespace(provider="openai",model="demo",timeout=15,max_output=512,isolated=True)
def respond(provider,model,body,timeout):
    assert "tools" not in body and 'demo-policy' in body["messages"][1]["content"]
    return json.dumps({"id":"example","usage":{"prompt_tokens":33,"completion_tokens":8},"choices":[{"finish_reason":"stop","message":{"content":json.dumps({"verdict":"verified","evidence":"policy match","severity":"low"})}}]})
with patch.object(broker,"exchange",side_effect=respond) as api:
    vote=panel.worker("triage","finding",{"rule":"demo-policy"},args,lambda _:None)
    assert vote["state"]=="done" and vote["severity"]=="low"
    api.assert_called_once()
print("PASS: full offline agent with mock HTTPS broker")
cli=str(Path(sys.argv[1])/"guard.py")
def guard(*args):
    subprocess.run([sys.executable,"-IB",cli,*args],check=True)
subprocess.run(["git","restore","reports/sample.json"],check=True)
guard("triage","reports")
r=runs.read("latest")
fid=r["rows"][0]["id"]
vote={"actor":"fixture-one","evidence":"synthetic test","verdict":"verified"}
Path("votes").write_text(json.dumps({"revision":r["rev"],"run":r["id"],"decisions":[{"id":fid,"triage":vote,"verifier":dict(vote,actor="fixture-two")}]}))
guard("decide","latest","votes")
Path(fid+".txt").write_text(Path("sample.py").read_text().replace("30","7"))
guard("suggest-patches","latest","--edits",".")
guard("regress","--each","--isolated","latest","--","python3","-c","import sample,os;assert not os.path.exists('.git');assert sample.retention_days()==7")
assert [(t["before"],t["after"]) for t in runs.read("latest")["patch"]["regressions"]]==[(1,0),(1,0)]
print("PASS: isolated per-patch and bundle tests")
PY
mv test_policy.py.in test_policy.py
# The committed fixture uses a template. Build a private baseline with a runnable module.
git add test_policy.py
git -c user.name=Demo -c user.email=demo@example.org commit -qm tests
python3 -IB - "$(dirname "$cli")" <<'PY'
from pathlib import Path
import json,sys,subprocess
sys.path.insert(0,sys.argv[1])
from repo_guard import runs
cli=str(Path(sys.argv[1])/"guard.py")
def guard(*args):
    subprocess.run([sys.executable,"-IB",cli,*args],check=True)
guard("triage","reports")
run=runs.read("latest")
doc=json.loads(Path("votes").read_text())
doc.update(run=run["id"],revision=run["rev"])
Path("votes").write_text(json.dumps(doc))
guard("decide","latest","votes")
guard("suggest-patches","latest","--edits",".")
guard("regress","--each","--isolated","--trace-python","latest","--","python3","-m","unittest","test_policy")
for test in runs.read("latest")["patch"]["regressions"]:
    assert test["line_coverage"]=={"added":1,"executed":1,"status":"measured"},test
print("PASS: measured added lines per patch and combined")
PY
python3 -IB - "$(dirname "$cli")" <<'PY'
from unittest.mock import patch
import json,sys,uuid
sys.path.insert(0,sys.argv[1])
from repo_guard import broker,cli,runs,sealed
args=cli.parser().parse_args(["triage","reports","--provider","openai","--model","demo","--sealed","--send","--source"])
def answer(provider,model,body,timeout):
    assert provider=="openai" and model=="demo" and "return 30" in body["messages"][-1]["content"]
    return json.dumps({"id":str(uuid.uuid4()),"usage":{"prompt_tokens":11,"completion_tokens":8},"choices":[{"finish_reason":"stop","message":{"content":json.dumps({"verdict":"verified","evidence":"test policy"})}}]})
with patch.object(broker,"exchange",side_effect=answer) as api:
    assert sealed.launch(args)==0 and api.call_count==3
    result=runs.read("latest")
    assert result["isolation"]["sealed"] and result["rows"][0]["status"]=="verified"
print("PASS: sealed coordinator on tmpfs using a mock HTTPS broker")
PY

export REPO_GUARD_HOME=$(mktemp -d "$tmp/seal.XXXXXX")
python3 -IB - "$(dirname "$cli")" <<'PY'
import json,sys,uuid,os
from unittest.mock import patch
sys.path.insert(0,sys.argv[1])
from repo_guard import cli,broker,runs
def mock(provider,model,body,timeout):
    s=body["messages"][-1]["content"]
    vote="propose" if "You are the author." in s else "approve" if '"diff":' in s else "verified"
    e=json.dumps([dict(path="sample.py",before="return 30",after="return 7")]) if vote=="propose" else "mock"
    return json.dumps({"id":str(uuid.uuid4()),"usage":{"prompt_tokens":11,"completion_tokens":8},"choices":[{"finish_reason":"stop","message":{"content":json.dumps({"verdict":vote,"evidence":e,"severity":"low"})}}]})
with patch.object(broker,"exchange",side_effect=mock):
    p=cli.parser()
    for items in (["ci-review","--source","--output",os.environ["REPO_GUARD_HOME"]+"/verified"],["draft","latest","--verify-patches"]):
        args=p.parse_args(items+["--sealed","--provider","openai","--model","demo","--evidence","POLICY.md","--send"])
        assert cli.dispatch(p,args)==0
    runs.require_approval(runs.read("latest"))
    print("PASS sealed CI and draft")

PY
