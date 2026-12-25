#!/usr/bin/env python3
"""ZAGRIBALKA CI-оркестратор Metalogos-гейтов (наряд #5, S0-01).

Полный прогон acceptance-harness (infra/acceptance/run_gates.py) по пину
infra/metalogos-pin.json: пин-сверка (sha256 бинаря vs SHA256SUMS релиза,
source commit vs BUILD-INFO) -> corpus тега -> фазы harness -> enforcement
вердиктов (docs/16 §3, docs/18).

Использование:
  python3 scripts/ci/metalogos_gates.py [--workspace DIR] [--phases ...] [--skip-download]

Вердикты:
  GREEN                  — все блокирующие гейты зелёные, findings нет
  GREEN-WITH-FINDINGS    — блокирующие зелёные; известные findings (F1 #19)
  RED                    — хотя бы один блокирующий гейт упал (exit 1)
"""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]          # корень ZAGRIBALKA
PIN_PATH = ROOT / "infra" / "metalogos-pin.json"
HARNESS = ROOT / "infra" / "acceptance" / "run_gates.py"

# Блокирующие фазы и их enforcement (docs/16 §3 / docs/18 §2);
# policy — платформенная матрица наряда #8 (S0-04, docs/10 §5)
BLOCKING_PHASES = ["smoke", "neg", "pos", "golden", "root", "property", "audit", "policy"]
INFORMATIONAL_PHASES = ["battery"]
# only-up floors (docs/18: корпус вырос 25/15 -> 86/37, №1121/№1128)
FLOORS = {"neg_caught": 86, "pos_pass": 37}
# известные env-обусловленные battery-fails (docs/18 §2: html-feature off-by-default,
# w385_* — реальный LLM-fallback вместо MOCK); only-up allowlist
BATTERY_ALLOW = re.compile(r"^(n5_|n5$|n6_|n6$|p88|w385_)")
# известный открытый finding: F1 (#19), не блокирует пин (docs/18 §4)
KNOWN_FINDINGS = {"still-broken(F1-open)"}

GH_ASSET_BASE = "https://github.com/ShkodnikAI/Metalogos-/releases/download/{tag}/{name}"
GH_TARBALL = "https://github.com/ShkodnikAI/Metalogos-/archive/refs/tags/{tag}.tar.gz"


def log(msg):
    print(f"[gates] {msg}", flush=True)


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(url: str, dest: Path, tries: int = 3):
    dest.parent.mkdir(parents=True, exist_ok=True)
    for i in range(tries):
        try:
            log(f"GET {url}")
            req = urllib.request.Request(url, headers={"User-Agent": "zagribalka-gates/1.0"})
            with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as f:
                shutil.copyfileobj(r, f, length=1 << 20)
            return
        except Exception as e:
            log(f"  attempt {i + 1}/{tries} failed: {e}")
            if i == tries - 1:
                raise
            time.sleep(3)


# ---------------- pin ----------------

def load_pin():
    pin = json.loads(PIN_PATH.read_text(encoding="utf-8"))
    for k in ("version", "tag", "binary", "sha256", "source_commit", "release"):
        if k not in pin:
            sys.exit(f"[gates] FATAL: pin missing '{k}' ({PIN_PATH})")
    return pin


# ---------------- workspace ----------------

def prepare_workspace(ws: Path, pin: dict, skip_download: bool):
    bin_dir = ws / "bin"
    src_dir = ws / "src"
    repo_dir = src_dir / "repo"
    binf = bin_dir / pin["binary"]
    sums = bin_dir / "SHA256SUMS"
    build_info = bin_dir / "BUILD-INFO.txt"
    dl_ok = skip_download and binf.exists() and sums.exists() and build_info.exists() and repo_dir.is_dir()
    if not dl_ok:
        if binf.exists():
            binf.unlink()
        download(GH_ASSET_BASE.format(tag=pin["tag"], name=pin["binary"]), binf)
        download(GH_ASSET_BASE.format(tag=pin["tag"], name="SHA256SUMS"), sums)
        download(GH_ASSET_BASE.format(tag=pin["tag"], name="BUILD-INFO.txt"), build_info)
        tarball = src_dir / "corpus.tar.gz"
        download(GH_TARBALL.format(tag=pin["tag"]), tarball)
        if repo_dir.exists():
            shutil.rmtree(repo_dir)
        src_dir.mkdir(parents=True, exist_ok=True)
        with tarfile.open(tarball, "r:gz") as tf:
            try:
                tf.extractall(src_dir, filter="data")
            except TypeError:
                tf.extractall(src_dir)
        extracted = next(src_dir.glob("Metalogos-*"))
        extracted.rename(repo_dir)
    binf.chmod(0o755)
    return binf, sums, build_info, repo_dir


def verify_supply_chain(binf: Path, sums: Path, build_info: Path, pin: dict):
    """Пин-сверка: sha256 бинаря vs пин vs SHA256SUMS; commit vs BUILD-INFO (docs/13 §4)."""
    checks = []
    actual = sha256_file(binf)
    checks.append({"check": "sha256(binary) == pin.sha256",
                   "ok": actual == pin["sha256"],
                   "detail": f"{actual} vs pin {pin['sha256']}"})
    in_sums = False
    for line in sums.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[0].lower() == pin["sha256"]:
            in_sums = True
            checks.append({"check": "pin.sha256 in SHA256SUMS (asset)",
                           "ok": True, "detail": line.strip()})
            break
    if not in_sums:
        checks.append({"check": "pin.sha256 in SHA256SUMS (asset)", "ok": False,
                       "detail": "нет строки с ожидаемым дайджестом"})
    m = re.search(r"commit[:\s]+([0-9a-f]{40})", build_info.read_text(encoding="utf-8", errors="replace"), re.I)
    commit_ok = bool(m) and m.group(1) == pin["source_commit"]
    checks.append({"check": "BUILD-INFO commit == pin.source_commit",
                   "ok": commit_ok,
                   "detail": f"{m.group(1) if m else 'n/a'} vs {pin['source_commit']}"})
    return checks


# ---------------- phases ----------------

def run_phase(phase: str, ws: Path):
    out = ws / "results" / f"{phase}.json"
    t0 = time.time()
    p = subprocess.run([sys.executable, str(HARNESS), phase, str(ws)],
                       cwd=str(ROOT), capture_output=True, text=True, timeout=3600)
    (ws / "results").mkdir(parents=True, exist_ok=True)
    (ws / "results" / f"{phase}.log").write_text(p.stdout + "\n--- STDERR ---\n" + p.stderr, encoding="utf-8")
    if not out.exists():
        return {"phase": phase, "enforcement": "fail", "detail": f"harness produced no result ({phase})",
                "log_tail": (p.stdout + p.stderr)[-600:], "ms": int((time.time() - t0) * 1000)}
    data = json.loads(out.read_text(encoding="utf-8"))
    return enforce(phase, data, ws)


def enforce(phase: str, data: dict, ws: Path) -> dict:
    items = data.get("items", [])
    fails = [x for x in items if str(x.get("verdict", "")).startswith(("fail", "miss", "NOT"))]
    if phase == "smoke":
        f2 = [x for x in items if x.get("gate") == "F2-parity"]
        f1 = [x for x in items if x.get("gate") == "F1-status"]
        f2_fail = [x for x in f2 if x.get("verdict") != "pass"]
        f1_verdicts = {x.get("verdict") for x in f1}
        f1_known = bool(f1) and f1_verdicts <= (KNOWN_FINDINGS | {"fixed"})
        if f2_fail or not f1_known:
            det = {"F2_fails": [x.get("item") for x in f2_fail], "F1": list(f1_verdicts)}
            return {"phase": phase, "enforcement": "fail", "detail": det}
        return {"phase": phase, "enforcement": "pass", "finding": sorted(f1_verdicts - {"fixed"}) or None}
    if phase == "neg":
        caught = sum(1 for x in items if x.get("verdict") in ("caught", "caught@root"))
        total = len(items)
        if caught != total or caught < FLOORS["neg_caught"]:
            return {"phase": phase, "enforcement": "fail",
                    "detail": f"{caught}/{total} caught (floor {FLOORS['neg_caught']})",
                    "missed": [x.get("item") for x in items if x.get("verdict") not in ("caught", "caught@root")]}
        return {"phase": phase, "enforcement": "pass", "detail": f"{caught}/{total} caught"}
    if phase == "pos":
        passed = sum(1 for x in items if x.get("verdict") == "pass")
        total = len(items)
        if passed != total or passed < FLOORS["pos_pass"]:
            return {"phase": phase, "enforcement": "fail",
                    "detail": f"{passed}/{total} pass (floor {FLOORS['pos_pass']})",
                    "failed": [x.get("item") for x in fails]}
        return {"phase": phase, "enforcement": "pass", "detail": f"{passed}/{total} pass"}
    if phase in ("golden", "root", "property", "audit", "policy"):
        if fails:
            return {"phase": phase, "enforcement": "fail",
                    "detail": f"{len(fails)} fail",
                    "failed": [{k: x.get(k) for k in ("item", "verdict")} for x in fails]}
        return {"phase": phase, "enforcement": "pass", "detail": data.get("summary") or f"{len(items)} items ok"}
    if phase == "battery":
        unexpected = [x["item"] for x in fails if not BATTERY_ALLOW.match(str(x.get("item", "")))]
        allowed = [x["item"] for x in fails if BATTERY_ALLOW.match(str(x.get("item", "")))]
        res = {"phase": phase, "enforcement": "pass", "informational": True,
               "detail": data.get("summary"), "allowlist": allowed}
        if unexpected:
            res["finding"] = {"unexpected_fails": unexpected}
        return res
    return {"phase": phase, "enforcement": "fail", "detail": f"unknown phase {phase}"}


# ---------------- main ----------------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workspace", default="/home/z/my-project/acceptance-ws")
    ap.add_argument("--phases", nargs="*",
                    default=BLOCKING_PHASES + INFORMATIONAL_PHASES)
    ap.add_argument("--skip-download", action="store_true",
                    help="переиспользовать уже скачанные бинарь/corpus в workspace")
    args = ap.parse_args()

    pin = load_pin()
    ws = Path(args.workspace).resolve()
    log(f"pin: {pin['tag']}  binary: {pin['binary']}  workspace: {ws}")

    binf, sums, build_info, repo_dir = prepare_workspace(ws, pin, args.skip_download)
    supply = verify_supply_chain(binf, sums, build_info, pin)
    for c in supply:
        log(f"supply-chain: {c['check']} -> {'OK' if c['ok'] else 'FAIL'} ({c['detail']})")
    if not all(c["ok"] for c in supply):
        verdict = "RED"
        report = {"verdict": verdict, "supply_chain": supply}
        (ws / "verdict.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
        log(f"VERDICT: {verdict} — supply-chain mismatch, пин не подтверждён")
        sys.exit(1)
    log(f"corpus: {repo_dir}")

    phase_results = []
    findings = []
    for phase in args.phases:
        log(f"phase {phase} ...")
        try:
            res = run_phase(phase, ws)
        except subprocess.TimeoutExpired:
            res = {"phase": phase, "enforcement": "fail", "detail": "phase timeout (3600s)"}
        phase_results.append(res)
        log(f"phase {phase}: {res['enforcement']} {res.get('detail', '')}")
        if res.get("finding"):
            findings.append({"phase": phase, "finding": res["finding"]})

    blocking_fail = [r for r in phase_results
                     if r["phase"] in BLOCKING_PHASES and r["enforcement"] != "pass"]
    if blocking_fail:
        verdict = "RED"
    elif findings:
        verdict = "GREEN-WITH-FINDINGS"
    else:
        verdict = "GREEN"

    report = {
        "verdict": verdict, "pin": {"tag": pin["tag"], "sha256": pin["sha256"]},
        "supply_chain": supply, "phases": phase_results, "findings": findings,
        "floors": FLOORS, "battery_allowlist": "^(n5_|n5$|n6_|n6$|p88|w385_)",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    vpath = ws / "verdict.json"
    vpath.parent.mkdir(parents=True, exist_ok=True)
    vpath.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"report: {vpath}")
    log(f"VERDICT: {verdict}")
    sys.exit(1 if verdict == "RED" else 0)


if __name__ == "__main__":
    main()
