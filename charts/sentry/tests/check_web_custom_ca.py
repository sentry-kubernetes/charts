import json
from pathlib import Path
import subprocess

import yaml


chart = Path(__file__).resolve().parents[1]


def render(custom_ca):
    values = {"sentry": {"web": {"customCA": custom_ca}}}
    result = subprocess.run(
        ["helm", "template", "test", str(chart), "--set", "user.create=false",
         "--show-only", "templates/sentry/web/deployment-sentry-web.yaml", "-f", "-"],
        input=json.dumps(values), text=True, capture_output=True,
    )
    assert result.returncode == 0, result.stderr
    spec = yaml.safe_load(result.stdout)["spec"]["template"]["spec"]
    web = next(c for c in spec["containers"] if c["name"] == "sentry-web")
    env = {e["name"]: e.get("value") for e in web["env"]}
    mounts = {m["name"]: m["mountPath"] for m in web["volumeMounts"]}
    volume = next(v for v in spec["volumes"] if v["name"] == "custom-ca")
    assert mounts["custom-ca"] == "/etc/pki/ca-trust/custom", mounts
    return volume["secret"], env["REQUESTS_CA_BUNDLE"]


# item picks the file REQUESTS_CA_BUNDLE points at. It is not a field of the
# secret volume source, so it must not be rendered there.
secret, bundle = render({"secretName": "custom-ca", "item": "root-ca.crt"})
assert secret == {"secretName": "custom-ca"}, secret
assert bundle == "/etc/pki/ca-trust/custom/root-ca.crt", bundle

secret, bundle = render({"secretName": "custom-ca"})
assert secret == {"secretName": "custom-ca"}, secret
assert bundle == "/etc/pki/ca-trust/custom/ca.crt", bundle

# Other secret volume fields are still passed through
items = [{"key": "root-ca.crt", "path": "root-ca.crt"}]
secret, _ = render({"secretName": "custom-ca", "item": "root-ca.crt", "items": items, "defaultMode": 0o444})
assert secret == {"secretName": "custom-ca", "items": items, "defaultMode": 0o444}, secret

print("Web custom CA checks passed")
