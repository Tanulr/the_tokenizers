"""Install the built wheel into temporary project scratch and exercise its UI/backend."""
from pathlib import Path
import subprocess
import sys
import tempfile
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]

SMOKE = r'''
import json, os, sys, threading, urllib.request
from pathlib import Path
target = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(target))
os.environ["MODE"] = "backup"
os.environ["IW_TRUST_UNVERIFIED"] = "1"
import ingrediwise
from ingrediwise import config
from ingrediwise.backup_pipeline import run
from ingrediwise.schemas import Profile
from Frontend import server
assert Path(ingrediwise.__file__).resolve().is_relative_to(target)
assert Path(server.__file__).resolve().is_relative_to(target)
assert config.KB_SEED.is_file()
assert (Path(server.__file__).parent / "index.html").is_file()
assert (config.ROOT / "tools" / "windows_ocr.ps1").is_file()
assert (config.ROOT / "eval" / "data" / "dev.jsonl").is_file()
result = run(Profile(allergies=["tree_nut:all"], confirmed_by_user=True),
             text="Water, Almonds", category="food")
assert any(f.level == "confirmed" and f.ingredient.canonical_id == "almond" for f in result.report.flags)
http = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
thread = threading.Thread(target=http.serve_forever, daemon=True)
thread.start()
base = "http://127.0.0.1:" + str(http.server_port)
try:
    with urllib.request.urlopen(base, timeout=5) as response:
        assert b"IngrediWise" in response.read()
    body = json.dumps({"allergies":["tree_nuts"], "custom_allergies":[],
                       "category":"skincare", "ingredients":"Water, Prunus Amygdalus Dulcis Oil"}).encode()
    request = urllib.request.Request(base+"/api/scan", data=body, headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(request, timeout=5) as response:
        scan = json.load(response)
    assert any(m["allergy"] == "tree_nuts" and m["status"] == "contains" for m in scan["matches"])
finally:
    http.shutdown()
    http.server_close()
    thread.join(timeout=5)
print("Installed wheel smoke passed: packaged assets, local rules, frontend page and real scan API.")
'''


def main():
    wheels = list((ROOT / "dist").glob("ingrediwise-*.whl"))
    if not wheels:
        raise SystemExit("Run python -m build first")
    wheel = max(wheels, key=lambda p:p.stat().st_mtime)
    with ZipFile(wheel) as archive:
        names = archive.namelist()
        assert not any(".data/" in name or name.endswith(".env") for name in names)
    scratch = ROOT / ".cache"
    scratch.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="wheel-smoke-",dir=scratch) as folder:
        target = Path(folder).resolve()
        assert target.is_relative_to(scratch.resolve())
        subprocess.run([sys.executable,"-m","pip","install","--no-index","--no-deps",
                        "--target",str(target),str(wheel)],check=True,cwd=target)
        subprocess.run([sys.executable,"-c",SMOKE,str(target)],check=True,cwd=target)


if __name__ == "__main__":
    main()
