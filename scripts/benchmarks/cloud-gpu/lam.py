"""Lambda Cloud helper for the GPU benchmark scripts.

Reads the API key from a local file and sends it only as the Authorization header to the Lambda
Cloud API. It never prints the key, and it removes the key from any API response it prints.

Key file: $QCW_LAMBDA_KEY_FILE, default ~/.config/qcw/lambda-api-key
SSH key:  $QCW_SSH_KEY, default ~/.ssh/id_ed25519_qcw_cloud (registered as "qcw-cloud-gpu")

Commands (the first output line of each is the HTTP status, so scripts can read `head -1`):
  types                       A100 and H100 instance types, prices and regions with capacity
  keys | addkey               list SSH keys | register the SSH public key
  launch <region> <type> [name]
  status <id>                 prints "<http> <status> <ip> <region> <type>" on one line
  list                        all instances
  terminate <id>
  pushkey <host>              writes the API key over SSH standard input into /root/.lambda-key
                              (mode 600, owner root), for the instance's self-terminate timer
"""
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

BASE = "https://cloud.lambda.ai/api/v1"
KEYFILE = os.path.expanduser(os.environ.get("QCW_LAMBDA_KEY_FILE", "~/.config/qcw/lambda-api-key"))
SSHKEY = os.path.expanduser(os.environ.get("QCW_SSH_KEY", "~/.ssh/id_ed25519_qcw_cloud"))
SSH_KEY_NAME = "qcw-cloud-gpu"


def key():
    with open(KEYFILE, encoding="utf-8") as f:
        return f.read().strip()


def scrub(text):
    k = key()
    return text.replace(k, "[REDACTED]") if k else text


def call(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    req.add_header("Authorization", "Bearer " + key())
    req.add_header("Accept", "application/json")
    req.add_header("User-Agent", "qcw-benchmark/1.0")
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
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "types":
        s, r = call("GET", "/instance-types")
        for name, v in r.get("data", {}).items():
            if "a100" in name or "h100" in name:
                it = v["instance_type"]
                print(name, it.get("price_cents_per_hour"), it.get("description"),
                      [x["name"] for x in v.get("regions_with_capacity_available", [])])
        if s != 200:
            out(r)
    elif cmd == "keys":
        s, r = call("GET", "/ssh-keys")
        print(s, [k["name"] for k in r.get("data", [])])
    elif cmd == "addkey":
        with open(SSHKEY + ".pub", encoding="utf-8") as f:
            pub = f.read().strip()
        s, r = call("POST", "/ssh-keys", {"name": SSH_KEY_NAME, "public_key": pub})
        print(s)
        out(r)
    elif cmd == "launch":
        region, itype = sys.argv[2], sys.argv[3]
        s, r = call("POST", "/instance-operations/launch", {
            "region_name": region, "instance_type_name": itype, "ssh_key_names": [SSH_KEY_NAME],
            "quantity": 1, "name": sys.argv[4] if len(sys.argv) > 4 else "qcw-bench"})
        print(s)
        out(r)
    elif cmd == "status":
        s, r = call("GET", "/instances/" + sys.argv[2])
        d = r.get("data", {})
        print(s, d.get("status"), d.get("ip"), d.get("region", {}).get("name"),
              d.get("instance_type", {}).get("name"))
        if s != 200:
            out(r)
    elif cmd == "list":
        s, r = call("GET", "/instances")
        print(s, [(d["id"], d.get("status"), d.get("ip")) for d in r.get("data", [])])
    elif cmd == "terminate":
        s, r = call("POST", "/instance-operations/terminate", {"instance_ids": [sys.argv[2]]})
        print(s)
        out(r)
    elif cmd == "pushkey":
        host = sys.argv[2]
        known = os.environ.get("QCW_KH", os.path.expanduser("~/.ssh/known_hosts"))
        p = subprocess.run(
            ["ssh", "-i", SSHKEY, "-o", "StrictHostKeyChecking=accept-new", "-o", "BatchMode=yes",
             "-o", "ConnectTimeout=15", "-o", "UserKnownHostsFile=" + known, "ubuntu@" + host,
             "sudo install -m 600 -o root -g root /dev/stdin /root/.lambda-key"
             " && sudo wc -c /root/.lambda-key"],
            input=(key() + "\n").encode(), capture_output=True)
        print(p.returncode, scrub(p.stdout.decode()), scrub(p.stderr.decode()))
    else:
        sys.exit(__doc__)


main()
