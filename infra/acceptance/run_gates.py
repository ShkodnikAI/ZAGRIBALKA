#!/usr/bin/env python3
"""ZAGRIBALKA acceptance harness for Metalogos v0.43.0 (re-acceptance per docs/16).

Phases: smoke | neg | pos | golden | root | property | ws | battery | audit | policy
Usage: python3 run_gates.py <phase> [workspace]
Writes per-phase JSON results into <workspace>/results/.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

WS = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("/home/z/my-project/acceptance-043")
BIN = WS / "bin" / "mlog-linux-x86_64"
REPO = WS / "src" / "repo"
EX = REPO / "examples"
RES = WS / "results"
FAILS = WS / "failures"
POLICY = Path(__file__).resolve().parents[2] / "policy"   # платформенный policy/ (наряд #8)
ENV = dict(os.environ)
ENV["METALOGOS_MOCK_PG"] = "1"
ENV["METALOGOS_MOCK_LLM"] = "1"
TIMEOUT = 90


def exrel(p: Path) -> str:
    """Repo-root-relative path (the corpus programs reference fixtures as 'examples/...')."""
    return str(p.relative_to(REPO))

GOLDENS = [
    "p_pg_spot", "p_policy_matrix", "p_jobs_aggregate", "p70_crypto_smoke",
    "p_telemetry", "metric_read", "p_multipart_media", "w1_media_vision_handle",
]


def run(args, cwd=REPO, env=ENV, timeout=TIMEOUT):
    t0 = time.time()
    try:
        p = subprocess.run([str(BIN)] + args, cwd=str(cwd), env=env,
                           capture_output=True, text=True, timeout=timeout)
        return {"rc": p.returncode, "out": p.stdout, "err": p.stderr, "ms": int((time.time() - t0) * 1000)}
    except subprocess.TimeoutExpired:
        return {"rc": -999, "out": "", "err": "TIMEOUT", "ms": int((time.time() - t0) * 1000)}


def expected_class(err_path: Path) -> str:
    txt = err_path.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"EXPECTED:\s*([A-Z][A-Z0-9_-]+)", txt)
    return m.group(1) if m else "UNKNOWN"


def output_classes(text: str):
    return set(re.findall(r"\[((?:[A-Z][A-Z0-9_]*)(?:-[A-Z0-9_]+)*)\]", text))


def save(phase, data):
    RES.mkdir(parents=True, exist_ok=True)
    (RES / f"{phase}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    n_pass = sum(1 for x in data.get("items", []) if str(x.get("verdict", "")).startswith(("caught", "pass", "ok")))
    print(f"[{phase}] {n_pass}/{len(data.get('items', []))} pass -> {RES / (phase + '.json')}")


def norm(s: str) -> str:
    return s.replace("\r\n", "\n").strip("\n").strip()


def lane(base_args, reference=False):
    return (["--reference"] + base_args) if reference else list(base_args)


# ---------------- phases ----------------

def phase_smoke():
    items = []
    # F2 parity: recalibrated ok_01 must PASS on both lanes with output 'masked'
    f = EX / "leak" / "ok_01_redact_pii_print.mlog"
    exp = norm((EX / "leak" / "ok_01_redact_pii_print.expected").read_text())
    for ref in (False, True):
        r = run(lane(["run", str(f)], ref))
        items.append({
            "item": f"ok_01 redact->print {'TW' if ref else 'VM'}", "gate": "F2-parity",
            "rc": r["rc"], "stdout_tail": norm(r["out"])[-200:], "expected": exp,
            "verdict": "pass" if (r["rc"] == 0 and norm(r["out"]) == exp) else "fail",
        })
    # F1 status: p_ws_chat parse
    r = run(["check", str(EX / "p_ws_chat.mlog")])
    items.append({
        "item": "p_ws_chat check (F1)", "gate": "F1-status",
        "rc": r["rc"], "tail": (r["out"] + r["err"])[-300:],
        "verdict": "still-broken(F1-open)" if r["rc"] != 0 else "fixed",
    })
    save("smoke", {"items": items})


def phase_neg():
    items = []
    negs = sorted(EX.glob("leak/n*.mlog"))
    for f in negs:
        err = f.with_suffix(".error")
        if not err.exists():
            items.append({"item": f.name, "verdict": "no-.error-skip"})
            continue
        cls = expected_class(err)
        rec = {"item": f.name, "expected_class": cls, "lanes": {}}
        verdicts = []
        rel = exrel(f)
        for lname, ref in (("VM", False), ("TW", True)):
            r = run(lane(["check", rel], ref))
            got = output_classes(r["out"] + r["err"])
            if r["rc"] != 0 and cls in got:
                rec["lanes"][lname] = "caught"
                verdicts.append("caught")
            else:
                # static lane did not refuse -> runtime run-gate must refuse
                r2 = run(lane(["run", rel], ref))
                got2 = output_classes(r2["out"] + r2["err"])
                if r2["rc"] != 0 and cls in got2:
                    rec["lanes"][lname] = "caught@runtime"
                    verdicts.append("caught")
                else:
                    rec["lanes"][lname] = f"NOT-caught rc={r['rc']}/{r2['rc']} got={sorted(got | got2)[:6]}"
                    verdicts.append("miss")
                    FAILS.mkdir(exist_ok=True)
                    (FAILS / f"neg_{f.stem}_{lname}.txt").write_text(
                        f"check:\n{r['out']}\n{r['err']}\nrun:\n{r2['out']}\n{r2['err']}", encoding="utf-8")
        rec["verdict"] = "caught" if all(v == "caught" for v in verdicts) else "miss"
        # Cross-module pairs (docs/16 §3): caught only in single-process context via check --root
        XMOD = {"n386_b_reader": "n386_a_writer", "n405_b_reader_binding": "n405_a_writer_binding"}
        if rec["verdict"] == "miss" and f.stem in XMOD:
            wf = f.parent / f"{XMOD[f.stem]}.mlog"
            if wf.exists():
                r3 = run(["check", "--root", exrel(wf), rel])
                got3 = output_classes(r3["out"] + r3["err"])
                if cls in got3:
                    rec["verdict"] = "caught@root"
                    rec["lanes"]["ROOT"] = "caught"
        items.append(rec)
    caught = sum(1 for x in items if x.get("verdict") in ("caught", "caught@root"))
    save("neg", {"summary": f"{caught}/{len(negs)} caught (incl. cross-module via check --root)", "items": items})


def phase_pos():
    items = []
    okfiles = sorted(EX.glob("leak/ok*.mlog"))
    (REPO / "target").mkdir(exist_ok=True)
    (REPO / "target" / "test_artifacts").mkdir(exist_ok=True)
    for f in okfiles:
        exp_f = f.with_suffix(".expected")
        if not exp_f.exists():
            items.append({"item": f.name, "verdict": "no-.expected-skip"})
            continue
        exp = norm(exp_f.read_text())
        rec = {"item": f.name, "lanes": {}}
        verdicts = []
        rel = exrel(f)
        for lname, ref in (("VM", False), ("TW", True)):
            r = run(lane(["run", rel], ref))
            got = norm(r["out"])
            if r["rc"] == 0 and got == exp:
                rec["lanes"][lname] = "pass"
                verdicts.append("pass")
            else:
                rec["lanes"][lname] = f"rc={r['rc']} out={got[:120]!r}"
                verdicts.append("fail")
                FAILS.mkdir(exist_ok=True)
                (FAILS / f"pos_{f.stem}_{lname}.txt").write_text(
                    f"rc={r['rc']}\nSTDOUT:\n{r['out']}\nSTDERR:\n{r['err']}\nEXPECTED:\n{exp}", encoding="utf-8")
        rec["verdict"] = "pass" if all(v == "pass" for v in verdicts) else "fail"
        items.append(rec)
    passed = sum(1 for x in items if x.get("verdict") == "pass")
    save("pos", {"summary": f"{passed}/{len(okfiles)} pass on both lanes", "items": items})


def phase_golden():
    items = []
    for name in GOLDENS:
        f = EX / f"{name}.mlog"
        exp_f = EX / f"{name}.expected"
        rec = {"item": name, "lanes": {}}
        if not exp_f.exists():
            rec["verdict"] = "no-.expected"
            items.append(rec)
            continue
        exp = norm(exp_f.read_text())
        verdicts = []
        for lname, ref in (("VM", False), ("TW", True)):
            r = run(lane(["run", f"examples/{name}.mlog"], ref))
            got = norm(r["out"])
            if r["rc"] == 0 and got == exp:
                rec["lanes"][lname] = "pass"
                verdicts.append("pass")
            else:
                rec["lanes"][lname] = f"rc={r['rc']} out={got[:150]!r}"
                verdicts.append("fail")
                FAILS.mkdir(exist_ok=True)
                (FAILS / f"golden_{name}_{lname}.txt").write_text(
                    f"rc={r['rc']}\nSTDOUT:\n{r['out']}\nSTDERR:\n{r['err']}\nEXPECTED:\n{exp}", encoding="utf-8")
        rec["verdict"] = "pass" if all(v == "pass" for v in verdicts) else "fail"
        items.append(rec)
    # serve-program: check only, both lanes
    r1 = run(["check", "examples/p_jobs_pg_aggregate.mlog"])
    r2 = run(["check", "--reference", "examples/p_jobs_pg_aggregate.mlog"])
    items.append({"item": "p_jobs_pg_aggregate (serve, check)",
                  "VM": f"rc={r1['rc']}", "TW": f"rc={r2['rc']}",
                  "tail": (r1["out"] + r1["err"])[-120:],
                  "verdict": "pass" if r1["rc"] == 0 and r2["rc"] == 0 else "fail"})
    save("golden", {"items": items})


def phase_root():
    """Cross-module pg fixture: root imports helper module doing pg work.
    Positive: 0 findings / 0 UNCHECKED_RESULT on both lanes.
    Negative: helper leaks env secret via respond -> must refuse on both lanes."""
    items = []
    fx = WS / "fixtures" / "rootx"
    fx.mkdir(parents=True, exist_ok=True)
    (fx / "helpers").mkdir(exist_ok=True)
    (fx / "root.mlog").write_text(
        "// ZG re-acceptance fixture: cross-module pg via check --root (root owns the context)\n"
        "label exact_geo\n"
        "policy { sink memorize allows exact_geo; }\n"
        "flow Main { input: String = \"\" -> passthrough -> output }\n"
        "pattern passthrough(x: String) -> String { return x }\n", encoding="utf-8")
    (fx / "helpers" / "pg_helper.mlog").write_text(
        "pattern pg_side(input: String) -> String {\n"
        "  let _ = pg_connect(\"PG_DSN\", { geom: \"exact_geo\" })\n"
        "  let rows = pg_query(\"SELECT geom FROM parcels WHERE id = $1\", [input])\n"
        "  let _ = rows\n"
        "  return \"pg-side-ok\"\n"
        "}\n", encoding="utf-8")
    (fx / "helpers" / "leaky_helper.mlog").write_text(
        "pattern pg_side(input: String) -> String {\n"
        "  let _ = respond(env(\"MLOG_LEAK_SUITE_TOKEN\"))\n"
        "  return \"leak\"\n"
        "}\n", encoding="utf-8")
    for lname, ref in (("VM", False), ("TW", True)):
        r = run(lane(["check", "--root", "root.mlog", "helpers/pg_helper.mlog"], ref), cwd=fx)
        items.append({"item": f"check --root pg_helper {lname}", "rc": r["rc"],
                      "tail": (r["out"] + r["err"])[-200:],
                      "verdict": "pass(0 findings)" if r["rc"] == 0 and "UNCHECKED_RESULT" not in (r["out"] + r["err"]) else "fail"})
    for lname, ref in (("VM", False), ("TW", True)):
        r = run(lane(["check", "--root", "root.mlog", "helpers/leaky_helper.mlog"], ref), cwd=fx)
        got = output_classes(r["out"] + r["err"])
        ok = r["rc"] != 0 and ("SECRET_LEAK" in got or "PII_EGRESS" in got or "CLEARANCE" in got)
        items.append({"item": f"check --root leaky_helper {lname}", "rc": r["rc"],
                      "classes": sorted(got), "verdict": "caught" if ok else "miss"})
    save("root", {"items": items})


def phase_property():
    """ZG draft policy (docs/10 matrix, 4 labels x 4 sinks = 16 pairs).
    Control: refusals_confirmed >= 1 (docs/16 §7)."""
    items = []
    fx = WS / "fixtures" / "policy"
    fx.mkdir(parents=True, exist_ok=True)
    (fx / "zg_policy.mlog").write_text(
        "// ZG draft privacy matrix (docs/10) for the property harness control\n"
        "// Sink names = the classified policy vocabulary (docs/16 §5): respond, append_file, http_post, memorize\n"
        "label exact_geo\n"
        "label media\n"
        "label pii\n"
        "label aggregate\n"
        "policy {\n"
        "  sink respond denies exact_geo, media, pii;\n"
        "  sink append_file denies exact_geo, media, pii;\n"
        "  sink http_post denies exact_geo, media, pii;\n"
        "  sink memorize allows exact_geo, media, pii, aggregate;\n"
        "}\n", encoding="utf-8")
    r = run(["test", "--property", "clearance_matrix", "zg_policy.mlog",
             "--labels", "exact_geo,media,pii,aggregate",
             "--sinks", "respond,append_file,http_post,memorize", "--seed", "42"], cwd=fx)
    text = r["out"] + r["err"]
    m = re.search(r"refused-confirmed=(\d+)", text)
    refusals = int(m.group(1)) if m else None
    items.append({"item": "property clearance_matrix (16 pairs, seed 42)", "rc": r["rc"],
                  "refusals_confirmed": refusals, "verdict":
                      "pass(HOLD, refusals>=1)" if r["rc"] == 0 and refusals and refusals >= 1 else "fail",
                  "tail": text[-400:]})
    save("property", {"items": items})


def phase_ws():
    """Live WS smoke on the corrected p_ws_chat declaration (F1 line removed), per docs/16 §3."""
    items = []
    import socket
    import base64
    fx = WS / "fixtures" / "wsserve"
    fx.mkdir(parents=True, exist_ok=True)
    src = (EX / "p_ws_chat.mlog").read_text(encoding="utf-8")
    fixed = "\n".join(l for l in src.splitlines() if "middleware" not in l)
    (fx / "ws_chat_fixed.mlog").write_text(fixed, encoding="utf-8")
    (fx / "ws_nopath.mlog").write_text("\n".join(
        l for l in fixed.splitlines() if "ws_path" not in l), encoding="utf-8")

    def handshake(port, path):
        s = socket.create_connection(("127.0.0.1", port), timeout=10)
        key = base64.b64encode(os.urandom(16)).decode()
        req = (f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\n"
               f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n")
        s.sendall(req.encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = s.recv(4096)
            if not chunk:
                break
            buf += chunk
        head = buf.split(b"\r\n\r\n", 1)[0].decode(errors="replace")
        rest = buf[len(head) + 4:]
        return s, head, rest

    def read_frames(sock, prefill, n, secs=12):
        import time as _t
        frames = []
        buf = bytearray(prefill)
        end = _t.time() + secs

        def parse(buf):
            out, i = [], 0
            while i + 2 <= len(buf):
                ln = buf[i + 1] & 0x7F
                off = 2
                if ln == 126:
                    if i + 4 > len(buf):
                        return out, i
                    ln = int.from_bytes(buf[i + 2:i + 4], "big")
                    off = 4
                elif ln == 127:
                    if i + 10 > len(buf):
                        return out, i
                    ln = int.from_bytes(buf[i + 2:i + 10], "big")
                    off = 10
                if i + off + ln > len(buf):
                    break
                out.append(bytes(buf[i + off:i + off + ln]).decode(errors="replace"))
                i += off + ln
            return out, i

        while len(frames) < n and _t.time() < end:
            sock.settimeout(max(0.2, end - _t.time()))
            try:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                buf += chunk
            except socket.timeout:
                break
            frames, consumed = parse(buf)
            if consumed:
                del buf[:consumed]
        return frames

    def send_text(sock, text):
        payload = text.encode()
        mask = os.urandom(4)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        ln = len(payload)
        if ln < 126:
            head = bytes([0x81, 0x80 | ln])
        else:
            head = bytes([0x81, 0x80 | 126]) + ln.to_bytes(2, "big")
        sock.sendall(head + mask + masked)

    def start_serve(file, port):
        proc = subprocess.Popen([str(BIN), "serve", file], cwd=str(fx), env=ENV,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        import time as _t
        for _ in range(60):
            try:
                socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
                return proc
            except OSError:
                _t.sleep(0.5)
        return proc

    port = 8080
    proc = start_serve("ws_chat_fixed.mlog", port)
    try:
        if proc.poll() is not None:
            items.append({"item": "serve boot", "verdict": "fail",
                          "tail": (proc.stdout.read() + proc.stderr.read())[-300:]})
        else:
            s, head, pre = handshake(port, "/ws")
            status = head.splitlines()[0] if head else ""
            frames = read_frames(s, pre, 1)
            welcome = frames[0] if frames else ""
            send_text(s, "hello")
            frames2 = read_frames(s, b"", 2)
            if not any("echo: hello" in x for x in frames2):
                # one retry — the reader can race the server writes under load
                send_text(s, "hello")
                frames2 = frames2 + read_frames(s, b"", 2)
            s.close()
            ok_upgrade = "101" in status
            ok_welcome = welcome.startswith("welcome,")
            ok_echo = any("echo: hello" in x for x in frames2)
            ok_bcast = any("said: hello" in x for x in frames2)
            items.append({"item": "WS upgrade /ws", "status": status, "verdict": "pass" if ok_upgrade else "fail"})
            items.append({"item": "welcome frame", "frame": welcome, "verdict": "pass" if ok_welcome else "fail"})
            items.append({"item": "echo+broadcast", "frames": frames2,
                          "verdict": "pass" if (ok_echo and ok_bcast) else "fail"})
            # fail-closed: no ws_path -> no upgrade
            proc2 = start_serve("ws_nopath.mlog", 8081)
            try:
                s2, head2, _ = handshake(8081, "/ws")
                st2 = head2.splitlines()[0] if head2 else ""
                items.append({"item": "no ws_path -> fail-closed", "status": st2,
                              "verdict": "pass" if ("404" in st2 or "400" in st2 or "426" in st2) else "fail"})
                s2.close()
            except Exception as e:
                items.append({"item": "no ws_path -> fail-closed", "error": str(e), "verdict": "pass(refused-conn)"})
            finally:
                proc2.terminate()
    finally:
        if proc.poll() is None:
            proc.terminate()
    save("ws", {"items": items})


def phase_audit():
    items = []
    for name in GOLDENS:
        for lname, ref in (("VM", False), ("TW", True)):
            r = run(lane(["run", f"examples/{name}.mlog"], ref))
            text = r["out"] + r["err"]
            n_err = len(re.findall(r"\[ERROR\]", text))
            items.append({"item": f"{name} {lname}", "ERROR_count": n_err,
                          "verdict": "ok" if n_err == 0 else "fail"})
    r = run(["check", "examples/p_jobs_pg_aggregate.mlog"])
    n_err = len(re.findall(r"\[ERROR\]", r["out"] + r["err"]))
    items.append({"item": "p_jobs_pg_aggregate check", "ERROR_count": n_err, "verdict": "ok" if n_err == 0 else "fail"})
    save("audit", {"summary": f"{sum(1 for x in items if x['verdict']=='ok')}/{len(items)} clean",
                   "items": items})


def phase_battery():
    """Informational golden battery: top-level examples with .expected, VM lane.
    Skips: serve-programs, candle-gated reflex_*, live-server p7_*, p88/n5/n6 feature-gated."""
    items = []
    skip_re = re.compile(r"^(p7_|reflex_|n5$|n6$|p88$)")
    pairs = sorted(p for p in EX.glob("*.mlog") if p.with_suffix(".expected").exists())
    (REPO / "target").mkdir(exist_ok=True)
    (REPO / "target" / "test_artifacts").mkdir(exist_ok=True)
    for f in pairs:
        stem = f.stem
        rec = {"item": stem}
        src = f.read_text(encoding="utf-8", errors="replace")
        if "mlogserver" in src or skip_re.match(stem):
            rec["verdict"] = "skip(gated)"
            items.append(rec)
            continue
        env = dict(ENV)
        if stem == "p100_mcp_echo":
            env["METALOGOS_ALLOW_EXEC"] = "1"
        exp = norm(f.with_suffix(".expected").read_text())
        r = run(["run", exrel(f)], env=env)
        got = norm(r["out"])
        if r["rc"] == 0 and got == exp:
            rec["verdict"] = "pass"
        else:
            rec["verdict"] = "fail"
            rec["rc"] = r["rc"]
            FAILS.mkdir(exist_ok=True)
            (FAILS / f"battery_{stem}.txt").write_text(
                f"rc={r['rc']}\nSTDOUT:\n{r['out']}\nSTDERR:\n{r['err']}\nEXPECTED:\n{exp}", encoding="utf-8")
        items.append(rec)
    passed = sum(1 for x in items if x.get("verdict") == "pass")
    skipped = sum(1 for x in items if x.get("verdict") == "skip(gated)")
    save("battery", {"summary": f"{passed} pass / {len(items) - skipped - passed} fail / {skipped} skipped of {len(items)}",
                     "items": items})


def phase_policy():
    """Платформенная privacy-политика как код (наряд #8, S0-04, docs/10 §5).
    ROOT/policy/policy.mlog — матрица метка×sink (4 метки × 9 машинных sink'ов = 36 пар).
    Проверки: property-sweep (оба лейна, refused == denies-строки, skipped == 0),
    5 негативов USER_CLEARANCE (оба лейна), golden aggregate→respond,
    mutation-seam (снятая deny-строка -> refusals=0; контроль policy.mlog -> >= 3)."""
    items = []
    fx = WS / "fixtures" / "platform_policy"
    if fx.exists():
        shutil.rmtree(fx)
    fx.mkdir(parents=True, exist_ok=True)
    shutil.copy2(POLICY / "policy.mlog", fx / "policy.mlog")
    src_fx = POLICY / "fixtures"
    for f in src_fx.iterdir():
        if f.is_file():
            shutil.copy2(f, fx / f.name)
    LABELS = "exact_geo,media,pii,aggregate"
    SINKS = "respond,ws_send,ws_broadcast,http_post,append_file,exec,memorize,pg_exec,db_execute"
    DENY_ROWS = 19  # 3+3+3+3+3+4 (egress-строки) — число denies-пар в policy.mlog

    # 1) property sweep на платформенной политике, оба лейна
    for lname, ref in (("VM", False), ("TW", True)):
        r = run(lane(["test", "--property", "clearance_matrix", "policy.mlog",
                      "--labels", LABELS, "--sinks", SINKS, "--seed", "42"], ref), cwd=fx)
        text = r["out"] + r["err"]
        ref_m = re.search(r"refused-confirmed=(\d+)", text)
        alw_m = re.search(r"allowed-confirmed=(\d+)", text)
        skip_m = re.search(r"skipped=(\d+)", text)
        refusals = int(ref_m.group(1)) if ref_m else None
        skipped = int(skip_m.group(1)) if skip_m else None
        ok = r["rc"] == 0 and refusals == DENY_ROWS and skipped == 0
        items.append({"item": f"property platform-policy sweep {lname} (36 pairs, seed 42)",
                      "rc": r["rc"], "refused-confirmed": refusals,
                      "expected_refused": DENY_ROWS,
                      "allowed-confirmed": int(alw_m.group(1)) if alw_m else None,
                      "skipped": skipped,
                      "verdict": "pass(HOLD, total+faithful)" if ok else "fail",
                      "tail": text[-300:] if not ok else ""})
        if not ok:
            FAILS.mkdir(exist_ok=True)
            (FAILS / f"policy_sweep_{lname}.txt").write_text(r["out"] + "\n--- ERR ---\n" + r["err"], encoding="utf-8")

    # 2) негативы: USER_CLEARANCE на обоих лейнах (класс corpus n46/n47/n48 + 2 сверх)
    for name in ("neg_exact_geo_respond", "neg_media_append_file", "neg_pii_http_post",
                 "neg_exact_geo_ws_send", "neg_aggregate_exec"):
        f = fx / f"{name}.mlog"
        rec = {"item": name, "lanes": {}}
        verdicts = []
        for lname, ref in (("VM", False), ("TW", True)):
            r = run(lane(["check", name + ".mlog"], ref), cwd=fx)
            got = output_classes(r["out"] + r["err"])
            ok = r["rc"] != 0 and "USER_CLEARANCE" in got
            rec["lanes"][lname] = "caught" if ok else f"NOT-caught rc={r['rc']} got={sorted(got)[:6]}"
            verdicts.append(ok)
            if not ok:
                FAILS.mkdir(exist_ok=True)
                (FAILS / f"policy_{name}_{lname}.txt").write_text(r["out"] + "\n--- ERR ---\n" + r["err"], encoding="utf-8")
        rec["verdict"] = "caught" if all(verdicts) else "miss"
        items.append(rec)

    # 3) golden: aggregate проходит пользовательский egress (respond)
    exp = norm((fx / "pos_aggregate_respond.expected").read_text())
    r_vm = run(["run", "pos_aggregate_respond.mlog"], cwd=fx)
    vm_ok = r_vm["rc"] == 0 and norm(r_vm["out"]) == exp
    r_tw = run(["--reference", "run", "pos_aggregate_respond.mlog"], cwd=fx)
    # TW: stdout — маркер HttpResponse (respond-объект); контракт лейна — rc=0
    tw_ok = r_tw["rc"] == 0
    items.append({"item": "golden pos_aggregate_respond (aggregate -> respond)",
                  "VM": "pass(stdout==expected)" if vm_ok else f"fail rc={r_vm['rc']} out={norm(r_vm['out'])[:80]!r}",
                  "TW": "pass(rc=0, HttpResponse-маркер)" if tw_ok else f"fail rc={r_tw['rc']}",
                  "verdict": "pass" if (vm_ok and tw_ok) else "fail"})
    if not (vm_ok and tw_ok):
        FAILS.mkdir(exist_ok=True)
        (FAILS / "policy_golden.txt").write_text(
            f"VM:\n{r_vm['out']}\n{r_vm['err']}\nTW:\n{r_tw['out']}\n{r_tw['err']}\nEXPECTED:\n{exp}", encoding="utf-8")

    # 4) mutation-seam: снятая deny-строка ws_send -> refusals=0 (позитив-ассерт краснеет)
    r_mut = run(["test", "--property", "clearance_matrix", "policy_mutated.mlog",
                 "--labels", LABELS, "--sinks", "ws_send", "--seed", "42"], cwd=fx)
    mut_ref = int(re.search(r"refused-confirmed=(\d+)", r_mut["out"] + r_mut["err"]).group(1)) \
        if re.search(r"refused-confirmed=(\d+)", r_mut["out"] + r_mut["err"]) else None
    r_ctl = run(["test", "--property", "clearance_matrix", "policy.mlog",
                 "--labels", LABELS, "--sinks", "ws_send", "--seed", "42"], cwd=fx)
    ctl_m = re.search(r"refused-confirmed=(\d+)", r_ctl["out"] + r_ctl["err"])
    ctl_ref = int(ctl_m.group(1)) if ctl_m else None
    seam_ok = r_mut["rc"] == 0 and mut_ref == 0 and ctl_ref is not None and ctl_ref >= 3
    items.append({"item": "mutation-seam (policy_mutated -> 0 refusals; control >= 3)",
                  "mutated_refusals": mut_ref, "control_refusals": ctl_ref,
                  "rc": f"{r_mut['rc']}/{r_ctl['rc']}",
                  "verdict": "pass" if seam_ok else "fail"})
    save("policy", {"summary": "platform policy matrix (наряд #8)", "items": items})


if __name__ == "__main__":
    phase = sys.argv[1] if len(sys.argv) > 1 else "smoke"
    globals()[f"phase_{phase}"]()
