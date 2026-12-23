import copy
import json

import httpx
import pytest

from qchem_workbench.executors.release_images import (
    ReleaseRecordError,
    cached_release_record,
    check_pulled,
    check_record,
    download_record,
    find_image,
    has_image,
)

AMD64_MANIFEST = "sha256:" + "a" * 64
AMD64_IMAGE_ID = "sha256:" + "b" * 64
ARM64_MANIFEST = "sha256:" + "c" * 64
ARM64_IMAGE_ID = "sha256:" + "d" * 64
GPU_MANIFEST = "sha256:" + "e" * 64
GPU_IMAGE_ID = "sha256:" + "f" * 64
CPU_INDEX = "sha256:" + "1" * 64
GPU_INDEX = "sha256:" + "2" * 64

RECORD = {
    "schema": "qcw.engine-images.v1", "workbench_version": "0.6.0", "engine_version": "0.5.0",
    "repository": "ghcr.io/quachem/engine",
    "images": [
        {"variant": "cpu", "arch": "amd64", "tag": "0.5.0-cpu", "gpu": False,
         "manifest_digest": AMD64_MANIFEST, "image_id": AMD64_IMAGE_ID,
         "index_digest": CPU_INDEX},
        {"variant": "cpu", "arch": "arm64", "tag": "0.5.0-cpu", "gpu": False,
         "manifest_digest": ARM64_MANIFEST, "image_id": ARM64_IMAGE_ID,
         "index_digest": CPU_INDEX},
        {"variant": "gpu", "arch": "amd64", "tag": "0.5.0-gpu", "gpu": True,
         "manifest_digest": GPU_MANIFEST, "image_id": GPU_IMAGE_ID, "index_digest": GPU_INDEX},
    ],
}
RECORD_URL = ("https://github.com/quachem/quachem-workbench/releases/download/v0.6.0/"
              "engine-images.json")


def test_the_record_gives_the_image_for_an_architecture_and_variant():
    image = find_image(RECORD, "arm64", "cpu")
    assert image.pull_reference == "ghcr.io/quachem/engine@" + ARM64_MANIFEST
    assert image.image_id == ARM64_IMAGE_ID and image.platform == "linux/arm64"
    assert image.tag_reference == "ghcr.io/quachem/engine:0.5.0-cpu"


def test_an_image_the_record_does_not_list_is_refused_with_the_images_it_does_list():
    with pytest.raises(ReleaseRecordError, match="no gpu image for arm64.*cpu for amd64"):
        find_image(RECORD, "arm64", "gpu")
    assert has_image(RECORD, "amd64", "gpu") and not has_image(RECORD, "arm64", "gpu")


def test_a_record_for_another_engine_version_is_refused():
    with pytest.raises(ReleaseRecordError, match="engine version 0.4.0"):
        check_record(dict(RECORD, engine_version="0.4.0"), engine_version="0.5.0")


def test_a_record_for_this_engine_version_is_accepted():
    assert check_record(RECORD, engine_version="0.5.0") == RECORD


def test_a_digest_that_is_not_a_sha256_is_refused():
    bad = copy.deepcopy(RECORD)
    bad["images"][0]["image_id"] = "latest"
    with pytest.raises(ReleaseRecordError, match="image_id"):
        check_record(bad, engine_version="0.5.0")


@pytest.mark.parametrize(("field", "value"), [("variant", "gh200"), ("arch", "ppc64le"),
                                               ("gpu", "yes"), ("tag", "0.4.0-cpu")])
def test_an_image_entry_with_an_unknown_value_is_refused(field, value):
    bad = copy.deepcopy(RECORD)
    bad["images"][0][field] = value
    with pytest.raises(ReleaseRecordError, match=field):
        check_record(bad, engine_version="0.5.0")


def test_a_record_with_another_schema_is_refused():
    with pytest.raises(ReleaseRecordError, match="qcw.engine-images.v2"):
        check_record(dict(RECORD, schema="qcw.engine-images.v2"))


def test_the_record_is_downloaded_from_the_release_of_this_workbench_version(tmp_path):
    seen = []

    def answer(request):
        seen.append(str(request.url))
        return httpx.Response(200, json=RECORD)

    record = download_record("0.6.0", cache=tmp_path, transport=httpx.MockTransport(answer))
    assert record == RECORD
    assert seen == [RECORD_URL]


def test_a_downloaded_record_is_cached_per_version_and_read_from_the_cache_next_time(tmp_path):
    seen = []

    def answer(request):
        seen.append(str(request.url))
        return httpx.Response(200, json=RECORD)

    transport = httpx.MockTransport(answer)
    download_record("0.6.0", cache=tmp_path, transport=transport)
    assert download_record("0.6.0", cache=tmp_path, transport=transport) == RECORD
    assert len(seen) == 1
    assert json.loads((tmp_path / "engine-images-0.6.0.json").read_text("utf-8")) == RECORD


def test_a_record_that_fails_its_checks_is_not_cached(tmp_path):
    bad = dict(RECORD, schema="something-else")
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=bad))
    with pytest.raises(ReleaseRecordError):
        download_record("0.6.0", cache=tmp_path, transport=transport)
    assert list(tmp_path.iterdir()) == []


def test_a_release_without_a_record_says_so_and_suggests_building_from_source(tmp_path):
    transport = httpx.MockTransport(lambda request: httpx.Response(404, text="Not Found"))
    with pytest.raises(ReleaseRecordError) as caught:
        download_record("0.6.0", cache=tmp_path, transport=transport)
    message = str(caught.value)
    assert message.startswith("The release record of version 0.6.0 could not be downloaded "
                              "from GitHub: HTTP 404")
    assert message.endswith("Build from source with: qcw engine build --from-source")


def test_an_offline_computer_gets_the_plain_message(tmp_path):
    def answer(request):
        raise httpx.ConnectError("Name or service not known", request=request)

    with pytest.raises(ReleaseRecordError, match="could not be downloaded from GitHub: "
                       "Name or service not known"):
        download_record("0.6.0", cache=tmp_path, transport=httpx.MockTransport(answer))


def test_a_download_that_is_not_json_is_refused(tmp_path):
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text="<html>"))
    with pytest.raises(ReleaseRecordError, match="is not JSON"):
        download_record("0.6.0", cache=tmp_path, transport=transport)


def test_a_pulled_image_passes_with_the_record_id_or_with_the_manifest_digest_docker_reports():
    # Docker's classic image store reports the config digest as the image ID; its containerd
    # image store reports the manifest digest that was pulled. Both name the recorded image.
    image = find_image(RECORD, "amd64", "gpu")
    check_pulled(image, f"{GPU_IMAGE_ID} amd64", "qcw-engine:test")
    check_pulled(image, f"{GPU_MANIFEST} amd64", "qcw-engine:test")
    with pytest.raises(ReleaseRecordError, match="differs from the image the release records"):
        check_pulled(image, "sha256:" + "d" * 64 + " amd64", "qcw-engine:test")


def test_the_cached_record_is_read_without_a_download_and_is_none_when_absent(tmp_path):
    from qchem_workbench import ENGINE_VERSION, __version__

    assert cached_release_record(cache=tmp_path) is None
    record = copy.deepcopy(RECORD)
    record["engine_version"] = ENGINE_VERSION
    for entry in record["images"]:
        entry["tag"] = f"{ENGINE_VERSION}-{entry['variant']}"
    (tmp_path / f"engine-images-{__version__}.json").write_text(json.dumps(record),
                                                                  encoding="utf-8")
    assert cached_release_record(cache=tmp_path) == record
    (tmp_path / f"engine-images-{__version__}.json").write_text("not json", encoding="utf-8")
    assert cached_release_record(cache=tmp_path) is None
