"""Lambda Cloud helper. Reads the API key only here; never prints it."""
import json, os, subprocess, sys, urllib.request, urllib.error

BASE = "https://cloud.lambda.ai/api/v1"
KEYFILE = os.path.expanduser("~/.config/qcw/lambda-api-key")
SSHKEY = os.path.expanduser("~/.ssh/id_ed25519_qcw_cloud")

def key():
    with open(KEYFILE, "r", encoding="utf-8") as f:
        return f.read().strip()

def scrub(text):
    k = key()
    return text.replace(k, "[REDACTED]") if k else text

def call(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    req.add_header("Authorization", "Bearer " + key())
    req.add_header("Accept", "application/json")
    req.add_header("User-Agent", "qcw-helper/1.0")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode() or "{}")
        except Exception:
            return e.code, {"error": "unparsed"}

def out(obj):
    print(scrub(json.dumps(obj, indent=1)))

def main():
    cmd = sys.argv[1]
    if cmd == "types":
        s, r = call("GET", "/instance-types")
        for name, v in r.get("data", {}).items():
            if "a100" in name:
                it = v["instance_type"]
                print(name, it.get("price_cents_per_hour"), it.get("description"),
                      [x["name"] for x in v.get("regions_with_capacity_available", [])])
        if s != 200: out(r)
    elif cmd == "keys":
        s, r = call("GET", "/ssh-keys"); print(s, [k["name"] for k in r.get("data", [])])
    elif cmd == "addkey":
        pub = open(SSHKEY + ".pub").read().strip()
        s, r = call("POST", "/ssh-keys", {"name": "qcw-cloud-gpu", "public_key": pub}); print(s); out(r)
    elif cmd == "launch":
        region, itype = sys.argv[2], sys.argv[3]
        s, r = call("POST", "/instance-operations/launch", {
            "region_name": region, "instance_type_name": itype,
            "ssh_key_names": ["qcw-cloud-gpu"], "quantity": 1, "name": "qcw-a100-libxc"})
        print(s); out(r)
    elif cmd == "status":
        s, r = call("GET", "/instances/" + sys.argv[2])
        d = r.get("data", {})
        print(s, d.get("status"), d.get("ip"), d.get("region", {}).get("name"),
              d.get("instance_type", {}).get("name"))
        if s != 200: out(r)
    elif cmd == "list":
        s, r = call("GET", "/instances")
        print(s, [(d["id"], d.get("status"), d.get("ip")) for d in r.get("data", [])])
    elif cmd == "fs":
        s, r = call("GET", "/file-systems"); print(s, [(d.get("name"), d.get("id")) for d in r.get("data", [])])
    elif cmd == "terminate":
        s, r = call("POST", "/instance-operations/terminate", {"instance_ids": [sys.argv[2]]}); print(s); out(r)
    elif cmd == "pushkey":
        host = sys.argv[2]
        p = subprocess.run(["ssh", "-i", SSHKEY, "-o", "StrictHostKeyChecking=accept-new",
                            "ubuntu@" + host, "sudo install -m 600 -o root -g root /dev/stdin /root/.lambda-key && sudo wc -c /root/.lambda-key"],
                           input=(key() + "\n").encode(), capture_output=True)
        print(p.returncode, scrub(p.stdout.decode()), scrub(p.stderr.decode()))
    else:
        sys.exit("unknown command")

main()
