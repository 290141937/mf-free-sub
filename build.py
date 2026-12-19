import base64
import json
import os
import re
import socket
import sys
import time
import urllib.parse
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
try:
    import yaml
except ImportError:
    import yaml  # noqa: F401

ROOT = os.path.dirname(HERE)

SOURCES = [
    {"tag": "ZH", "url": "https://fastly.jsdelivr.net/gh/zhuhaiuk/free-nodes@main/clash_config.yaml", "kind": "clash"},
    {"tag": "RP", "url": "https://fastly.jsdelivr.net/gh/ripaojiedian/freenode@main/clash", "kind": "clash"},
    {"tag": "RS", "url": "https://fastly.jsdelivr.net/gh/ripaojiedian/freenode@main/sub", "kind": "sub"},
    {"tag": "PW", "url": "https://fastly.jsdelivr.net/gh/Pawdroid/Free-servers@main/sub", "kind": "sub"},
    {"tag": "NMW", "url": "https://fastly.jsdelivr.net/gh/peasoft/NoMoreWalls@master/list.yml", "kind": "clash"},
]

MAX_NODES = 100
TCP_TIMEOUT = 2.5
TCP_WORKERS = 32

DIRECT_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def fetch_url(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": "curl/8.0"})
    with DIRECT_OPENER.open(req, timeout=timeout) as r:
        return r.read()


def _b64d(s):
    s = s.strip()
    s += "=" * (-len(s) % 4)
    return base64.b64decode(s)


def parse_sub_text(raw, tag):
    out = []
    n = 0
    for line in raw.splitlines():
        line = line.strip()
        if "://" not in line:
            continue
        try:
            proto = line.split("://", 1)[0]
            if proto == "vmess":
                j = json.loads(_b64d(line.split("://", 1)[1].split("#")[0]))
                px = {"name": j.get("ps") or j.get("add"), "type": "vmess", "server": j.get("add"),
                      "port": int(j.get("port")), "uuid": j.get("id"), "alterId": int(j.get("aid") or 0),
                      "cipher": "auto", "udp": True, "skip-cert-verify": True}
                if str(j.get("tls", "")).lower() in ("tls", "true", "1"):
                    px["tls"] = True
                    px["servername"] = j.get("sni") or j.get("host") or j.get("add")
                net = j.get("net") or "tcp"
                if net == "ws":
                    px["network"] = "ws"
                    px["ws-opts"] = {"path": j.get("path") or "/", "headers": {"Host": j.get("host") or j.get("add")}}
                elif net in ("grpc", "h2", "http"):
                    continue
            elif proto == "ss":
                body = line.split("://", 1)[1]
                name = ""
                if "#" in body:
                    body, name = body.split("#", 1)
                    name = urllib.parse.unquote(name)
                if "@" in body:
                    user, host = body.rsplit("@", 1)
                    method, pw = _b64d(user).decode().split(":", 1)
                else:
                    method, pw, host = _b64d(body).decode().split(":", 2)
                port = int(host.rsplit(":", 1)[1].split("/")[0].split("?")[0])
                srv = host.rsplit(":", 1)[0].strip("[]")
                px = {"name": name or srv, "type": "ss", "server": srv, "port": port,
                      "cipher": method, "password": pw, "udp": True}
            elif proto == "vless":
                u = urlsplit(line)
                q = urllib.parse.parse_qs(u.query)
                px = {"name": urllib.parse.unquote(u.fragment) or u.hostname, "type": "vless",
                      "server": u.hostname, "port": u.port, "uuid": u.username, "udp": True,
                      "skip-cert-verify": True}
                sec = (q.get("security") or [""])[0]
                if sec in ("tls", "reality"):
                    px["tls"] = True
                    px["servername"] = (q.get("sni") or [u.hostname])[0]
                    if sec == "reality":
                        px["reality-opts"] = {"public-key": (q.get("pbk") or [""])[0],
                                              "short-id": (q.get("sid") or [""])[0]}
                net = (q.get("type") or ["tcp"])[0]
                if net == "ws":
                    px["network"] = "ws"
                    px["ws-opts"] = {"path": (q.get("path") or ["/"])[0],
                                     "headers": {"Host": (q.get("host") or [px.get("servername") or u.hostname])[0]}}
                elif net == "grpc":
                    px["network"] = "grpc"
                    px["grpc-opts"] = {"grpc-service-name": (q.get("serviceName") or [""])[0]}
                elif net in ("http", "h2"):
                    continue
                flow = (q.get("flow") or [""])[0]
                if flow:
                    px["flow"] = flow
            elif proto == "trojan":
                u = urlsplit(line)
                q = urllib.parse.parse_qs(u.query)
                px = {"name": urllib.parse.unquote(u.fragment) or u.hostname, "type": "trojan",
                      "server": u.hostname, "port": u.port, "password": urllib.parse.unquote(u.username or ""),
                      "sni": (q.get("sni") or [u.hostname])[0], "udp": True, "skip-cert-verify": True}
            else:
                continue
            if not px.get("server") or not px.get("port"):
                continue
            try:
                px["port"] = int(px["port"])
            except Exception:
                continue
            px["name"] = ("%s-%03d-%s" % (tag, n, px["name"]))[:90]
            n += 1
            out.append(px)
        except Exception:
            pass
    return out


def parse_subscription_content(text, tag, kind):
    text = text.strip()
    if kind == "clash" or text.startswith("proxies:") or "\nproxies:" in text[:2000]:
        try:
            d = yaml.safe_load(text)
            if isinstance(d, dict) and isinstance(d.get("proxies"), list):
                out = []
                for i, p in enumerate(d["proxies"]):
                    if not isinstance(p, dict) or "name" not in p or "server" not in p or "port" not in p:
                        continue
                    q = dict(p)
                    try:
                        q["port"] = int(q["port"])
                    except Exception:
                        continue
                    q["name"] = ("%s-%03d-%s" % (tag, i, q["name"]))[:90]
                    out.append(q)
                return out
        except Exception:
            pass
    raw = text
    try:
        dec = _b64d(raw).decode("utf-8", "ignore")
        if "://" in dec:
            raw = dec
    except Exception:
        pass
    return parse_sub_text(raw, tag)


def node_key(p):
    return "%s|%s|%s" % (str(p.get("type") or "").lower(), str(p.get("server") or "").lower(), p.get("port"))


def fetch_all():
    nodes = []
    seen = set()
    stats = {}
    for s in SOURCES:
        tag = s["tag"]
        try:
            raw = fetch_url(s["url"])
            text = raw.decode("utf-8", "ignore")
            parsed = parse_subscription_content(text, tag, s["kind"])
        except Exception as e:
            print("source %s failed: %s" % (tag, e))
            stats[tag] = 0
            continue
        kept = 0
        for p in parsed:
            k = node_key(p)
            if k in seen:
                continue
            seen.add(k)
            nodes.append(p)
            kept += 1
        stats[tag] = kept
        print("source %s: parsed=%d added=%d" % (tag, len(parsed), kept))
    return nodes, stats


def tcp_probe(p):
    host = str(p.get("server") or "").strip("[]")
    try:
        t0 = time.time()
        with socket.create_connection((host, int(p["port"])), timeout=TCP_TIMEOUT):
            pass
        return p, (time.time() - t0) * 1000.0
    except Exception:
        return p, None


def health_filter(nodes):
    if not nodes:
        return [], 0
    alive = 0
    results = []
    with ThreadPoolExecutor(max_workers=TCP_WORKERS) as ex:
        futs = [ex.submit(tcp_probe, p) for p in nodes]
        for f in as_completed(futs):
            p, ms = f.result()
            if ms is not None:
                alive += 1
                results.append((ms, p))
    results.sort(key=lambda x: x[0])
    if alive < 15:
        print("tcp probe found only %d alive, keep all nodes for phone-side url-test" % alive)
        return list(nodes), alive
    return [p for _, p in results[:MAX_NODES]], alive


def load_rules():
    with open(os.path.join(HERE, "rules.json"), encoding="utf-8") as f:
        r = json.load(f)
    smart = list(r["local"])
    smart += ["DOMAIN-SUFFIX,%s,SMART" % d for d in r["smart_proxy"]]
    smart += ["DOMAIN-SUFFIX,%s,DIRECT" % d for d in r["smart_direct"]]
    smart += ["MATCH,SMART"]
    global_rules = list(r["local"])
    global_rules += ["DOMAIN-SUFFIX,%s,DIRECT" % d for d in r.get("global_direct", [])]
    global_rules += ["MATCH,GLOBAL_SELECT"]
    return smart, global_rules


def clean_proxy(p):
    out = {}
    for k, v in p.items():
        if v is None:
            continue
        if isinstance(v, str) and k != "name" and v.strip().lower() in ("null", "none", ""):
            continue
        out[k] = v
    return out


def build_phone_config(proxies, rules):
    names = []
    used = set()
    out = []
    for p in proxies:
        p = clean_proxy(p)
        nm = str(p.get("name") or "node")
        base = nm
        k = 2
        while nm in used:
            nm = ("%s#%d" % (base[:84], k))
            k += 1
        used.add(nm)
        q = dict(p)
        q["name"] = nm
        out.append(q)
        names.append(nm)
    groups = [
        {"name": "AUTO", "type": "url-test", "proxies": list(names),
         "url": "https://www.gstatic.com/generate_204", "interval": 300, "tolerance": 50, "lazy": True},
        {"name": "SMART", "type": "select", "proxies": ["AUTO"] + list(names) + ["DIRECT"]},
        {"name": "GLOBAL_SELECT", "type": "select", "proxies": list(names) + ["DIRECT"]},
    ]
    conf = {
        "mixed-port": 7890,
        "allow-lan": False,
        "mode": "rule",
        "log-level": "warning",
        "ipv6": False,
        "unified-delay": True,
        "tcp-concurrent": True,
        "dns": {
            "enable": True,
            "ipv6": False,
            "enhanced-mode": "fake-ip",
            "fake-ip-range": "198.18.0.1/16",
            "fake-ip-filter": ["*.lan", "*.local", "+.msftconnecttest.com", "+.msftncsi.com", "localhost.ptlogin2.qq.com"],
            "nameserver": ["223.5.5.5", "119.29.29.29", "https://doh.pub/dns-query"],
            "fallback": ["8.8.8.8", "1.1.1.1", "https://dns.google/dns-query"],
            "fallback-filter": {"geoip": False, "ipcidr": ["240.0.0.0/4"]},
        },
        "proxies": out,
        "proxy-groups": groups,
        "rules": rules,
    }
    return conf


def main():
    started = time.time()
    nodes, stats = fetch_all()
    total = len(nodes)
    print("unique nodes: %d" % total)
    healthy, alive = health_filter(nodes)
    print("tcp alive: %d, exported: %d" % (alive, len(healthy)))
    if not healthy:
        raise SystemExit("no usable nodes, abort")
    smart_rules, global_rules = load_rules()
    for fname, rules in (("mf-clash-smart.yaml", smart_rules), ("mf-clash-global.yaml", global_rules)):
        conf = build_phone_config(healthy, rules)
        text = yaml.safe_dump(conf, allow_unicode=True, sort_keys=False, width=100000)
        with open(os.path.join(ROOT, fname), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        print("wrote %s (%d bytes)" % (fname, len(text.encode("utf-8"))))
    meta = {
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "unique_nodes": total,
        "tcp_alive": alive,
        "exported_nodes": len(healthy),
        "sources": stats,
        "probe_seconds": round(time.time() - started, 1),
    }
    with open(os.path.join(ROOT, "meta.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    print(json.dumps(meta, ensure_ascii=False))


if __name__ == "__main__":
    main()
