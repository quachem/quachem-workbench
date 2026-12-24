#!/bin/sh
# qcw-fetch-image: download a published engine image's layers from a registry and unpack them
# into a root folder, for the enroot build job (remote/images.py, docs/decisions.md "Pyxis and
# enroot on Slurm"). It runs on a compute node with curl, tar (with gzip), sha256sum and the
# POSIX tools only.
#
#   sh qcw-fetch-image.sh <registry URL> <repository> <manifest digest> <image ID> <root> <env file>
#
# for example https://ghcr.io quachem/engine sha256:<64 hex> sha256:<64 hex> /tmp/qcw-image-x
# /tmp/qcw-image-x.env. It gets an anonymous pull token, fetches the per-architecture manifest by
# its digest and checks its SHA-256, checks that the manifest's config is the image ID and that
# the downloaded config's SHA-256 is the image ID, then for each layer in order downloads it to
# <root>.download, checks its SHA-256, refuses absolute paths and .. entries, applies the
# layer's whiteouts (.wh.<name> removes <name>, .wh..wh..opq empties its folder) and unpacks it
# with tar --no-same-owner. It writes the image's environment to <env file>, one NAME=value line
# each, without the NVIDIA variables and HOME, then HOME=/tmp (as image_environment() does).
#
# Exit codes: 0 done; 75 the registry could not be reached or a download failed (the workbench
# then uploads the image instead); 1 a check failed or a layer could not be unpacked; 64 usage.
# Layers must be gzip tars. Trust in the layers' contents comes from the digests, which the
# release record pins: tar follows symbolic links that earlier layers made.
set -u
if [ $# -ne 6 ]; then
  echo "usage: qcw-fetch-image.sh <registry URL> <repository> <manifest digest> <image ID> <root> <env file>" >&2
  exit 64
fi
base=$1 repo=$2 manifest_digest=$3 image_id=$4 root=$5 env_file=$6
work="$root.download"

fail() { echo "qcw-fetch-image: $*" >&2; rm -rf "$work"; exit 1; }
offline() { echo "qcw-fetch-image: $*" >&2; rm -rf "$work"; exit 75; }

for tool in curl tar sha256sum sed; do
  command -v "$tool" >/dev/null 2>&1 || offline "$tool is not on this node"
done
case "$manifest_digest$image_id" in
  *[!a-z0-9:]*) fail "the manifest digest or the image ID is not a SHA-256 digest";;
esac
rm -rf "$work"
mkdir -p "$work" "$root" || fail "$work or $root could not be made"

curl -fsS --connect-timeout 10 --max-time 60 -o "$work/token" \
  "$base/token?scope=repository:$repo:pull" || offline "no pull token from $base"
token=$(sed -n 's/.*"token"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$work/token")

# get URL FILE [ACCEPT]: download with the token; blobs may redirect to another host, which
# curl does not send the token to.
get() {
  if [ $# -eq 3 ]; then
    curl -fsSL --retry 3 --connect-timeout 20 -H "Authorization: Bearer $token" \
      -H "Accept: $3" -o "$2" "$1"
  else
    curl -fsSL --retry 3 --connect-timeout 20 -H "Authorization: Bearer $token" -o "$2" "$1"
  fi
}

check() {
  got="sha256:$(sha256sum "$1" | sed 's/[[:space:]].*//')"
  [ "$got" = "$2" ] || fail "$3 has the SHA-256 $got, not $2"
}

get "$base/v2/$repo/manifests/$manifest_digest" "$work/manifest" \
  "application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json" \
  || offline "the manifest $manifest_digest could not be downloaded from $base"
check "$work/manifest" "$manifest_digest" "the manifest"
tr -d ' \t\r\n' < "$work/manifest" > "$work/flat"
grep -q '"manifests":' "$work/flat" && fail "$manifest_digest is an image index, not an image manifest"
config=$(sed -n 's/.*"config":{\([^}]*\)}.*/\1/p' "$work/flat" \
  | sed -n 's/.*"digest":"\(sha256:[0-9a-f]\{64\}\)".*/\1/p')
[ "$config" = "$image_id" ] || fail "the manifest's config is ${config:-missing}, not the image ID $image_id"
sed -n 's/.*"layers":\[\([^]]*\)\].*/\1/p' "$work/flat" | tr ',' '\n' > "$work/layers"
if grep '"mediaType"' "$work/layers" | grep -qv 'gzip"'; then
  fail "a layer is not a gzip tar"
fi
layers=$(sed -n 's/.*"digest":"\(sha256:[0-9a-f]\{64\}\)".*/\1/p' "$work/layers")
[ -n "$layers" ] || fail "the manifest lists no layers"

get "$base/v2/$repo/blobs/$image_id" "$work/config" || offline "the image config could not be downloaded"
check "$work/config" "$image_id" "the image config"

n=0
for digest in $layers; do
  n=$((n + 1))
  blob="$work/layer"
  get "$base/v2/$repo/blobs/$digest" "$blob" || offline "layer $n ($digest) could not be downloaded"
  check "$blob" "$digest" "layer $n"
  tar -tzf "$blob" > "$work/list" || fail "layer $n is not a gzip tar"
  sed 's|^\./||; s|/$||' "$work/list" > "$work/names"
  if grep -q -e '^/' -e '^\.\.$' -e '^\.\./' -e '/\.\./' -e '/\.\.$' "$work/names"; then
    fail "layer $n holds an absolute path or a .. entry"
  fi
  # Earlier layers may have unpacked folders without write permission.
  chmod -R u+w "$root" 2>/dev/null
  while IFS= read -r entry; do
    name=${entry##*/}
    case "$entry" in */*) dir="$root/${entry%/*}";; *) dir=$root;; esac
    case "$name" in
      .wh..wh..opq) [ -d "$dir" ] && rm -rf "$dir"/* "$dir"/.[!.]* "$dir"/..?*;;
      .wh.*) rm -rf "$dir/${name#.wh.}";;
    esac
  done < "$work/names"
  tar -xzf "$blob" -C "$root" --no-same-owner --exclude='.wh.*' \
    || fail "layer $n could not be unpacked"
  rm -f "$blob"
done

# The environment: the strings of the config's "Env" list, one per line.
tr -d '\r\n' < "$work/config" | sed -n 's/.*"Env":[[:space:]]*\[\([^]]*\)\].*/\1/p' \
  | sed 's/"[[:space:]]*,[[:space:]]*"/"\
"/g' | sed 's/^[[:space:]]*"//; s/"[[:space:]]*$//' \
  | grep -v -e '^$' -e '^NVIDIA_VISIBLE_DEVICES=' -e '^NVIDIA_DRIVER_CAPABILITIES=' \
       -e '^NVIDIA_REQUIRE_CUDA=' -e '^HOME=' > "$env_file.partial"
echo "HOME=/tmp" >> "$env_file.partial" && mv -f "$env_file.partial" "$env_file" \
  || fail "$env_file could not be written"
rm -rf "$work"
exit 0
