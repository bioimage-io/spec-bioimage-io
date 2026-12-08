from pathlib import Path
from types import SimpleNamespace
from typing import Any
from urllib.parse import urlsplit

import httpx
import pytest
from respx import MockRouter

from bioimageio.spec._internal.io import BioimageioYamlContent
from bioimageio.spec._internal.io_basics import Sha256
from bioimageio.spec._internal.validation_context import ValidationContext


def test_load_non_existing_rdf():
    from bioimageio.spec import load_description

    spec_path = Path("some/none/existing/path/to/spec.model.yaml")

    with pytest.raises(FileNotFoundError):
        _ = load_description(spec_path)


@pytest.mark.parametrize(
    "source, query",
    [
        ("invigorating-lab-coat", ""),
        ("invigorating-lab-coat/v0", "version=v0"),
    ],
)
def test_load_by_id(source: str, query: str):
    from bioimageio.spec._internal.io_utils import open_bioimageio_yaml

    opened = open_bioimageio_yaml(source)

    assert opened.content["id"] == "invigorating-lab-coat"
    assert opened.original_source_name is not None
    assert urlsplit(opened.original_source_name).query == query


def test_load_description_again(unet2d_data: BioimageioYamlContent):
    from bioimageio.spec import build_description, load_description

    descr = build_description(
        unet2d_data, context=ValidationContext(perform_io_checks=False)
    )
    descr2 = load_description(
        descr,  # pyright: ignore[reportArgumentType]
        perform_io_checks=False,
    )
    assert descr is descr2


def test_load_description_forwards_pbar(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    import bioimageio.spec._io as io_module
    from bioimageio.spec import load_description

    seen_source: list[object] = []
    seen_kwargs: dict[str, object] = {}
    expected = object()

    def fake_open_bioimageio_yaml(source: object, /, **kwargs: object):
        seen_source.append(source)
        seen_kwargs.update(kwargs)
        return SimpleNamespace(
            content={"type": "dataset", "format_version": "0.3.0"},
            original_root=tmp_path,
            original_file_name="bioimageio.yaml",
            original_source_name="mock-source",
        )

    seen_context: list[object] = []

    def fake_build_description(
        content: object, /, *, context: object, format_version: object
    ):
        seen_context.append(context)
        return expected

    monkeypatch.setattr(io_module, "open_bioimageio_yaml", fake_open_bioimageio_yaml)
    monkeypatch.setattr(io_module, "build_description", fake_build_description)

    result = load_description(tmp_path / "bioimageio.yaml", progressbar=False)

    assert result is expected
    assert seen_source == [tmp_path / "bioimageio.yaml"]
    assert seen_kwargs["progressbar"] is False
    assert seen_kwargs["sha256"] is None
    assert getattr(seen_context[0], "progressbar", "missing") is False


def test_open_bioimageio_yaml_forwards_progressbar_to_reader(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    from bioimageio.spec._internal import io_utils

    seen_source: list[object] = []
    seen_kwargs: dict[str, object] = {}

    class Reader:
        is_zipfile = False

        def read(self) -> bytes:
            return b"type: dataset\nformat_version: 0.3.0\n"

    def fake_get_reader(source: object, /, **kwargs: object) -> Reader:
        seen_source.append(source)
        seen_kwargs.update(kwargs)
        return Reader()

    monkeypatch.setattr(io_utils, "get_reader", fake_get_reader)

    source = tmp_path / "bioimageio.yaml"
    opened = io_utils.open_bioimageio_yaml(source, progressbar=False)

    assert opened.content == {"type": "dataset", "format_version": "0.3.0"}
    assert seen_source == [source]
    assert seen_kwargs["progressbar"] is False


@pytest.mark.parametrize(
    "source, url",
    [
        (
            "huggingface/org/repo/1.3",
            "https://example.com/hub/org/repo/1.3/bioimageio.yaml",
        ),
        (
            "huggingface/bioimage-io/curated/models/org/repo/1.3",
            "https://example.com/curated/org/repo/1.3/bioimageio.yaml",
        ),
    ],
)
def test_open_bioimageio_yaml_uses_huggingface_pattern_for_id(
    monkeypatch: pytest.MonkeyPatch,
    respx_mock: MockRouter,
    source: str,
    url: str,
):
    from bioimageio.spec._internal import io_utils

    monkeypatch.setattr(
        io_utils.settings,
        "huggingface_http_pattern",
        "https://example.com/hub/{repo_id}/{branch}/bioimageio.yaml",
    )
    monkeypatch.setattr(
        io_utils.settings,
        "huggingface_curated_http_pattern",
        "https://example.com/curated/{repo_id}/{version}/bioimageio.yaml",
    )
    route = respx_mock.get(url).mock(
        httpx.Response(200, content=b"type: dataset\nformat_version: 0.3.0\n")
    )

    with ValidationContext(disable_cache=True):
        opened = io_utils.open_bioimageio_yaml(source, progressbar=False)

    assert opened.content == {"type": "dataset", "format_version": "0.3.0"}
    assert opened.original_source_name == url
    assert respx_mock.calls == [route.calls.last]


@pytest.mark.parametrize("second_status", [200, 404])
def test_open_bioimageio_yaml_tries_collection_http_patterns_in_order(
    monkeypatch: pytest.MonkeyPatch, second_status: int
):
    from bioimageio.spec._internal import io_utils

    requested_urls: list[str] = []

    class Reader:
        is_zipfile = False

        def read(self) -> bytes:
            return b"type: dataset\nformat_version: 0.3.0\n"

    def fake_get_reader(source: object, /, **kwargs: object) -> Reader:
        url = str(source)
        requested_urls.append(url)
        if url.endswith("missing.yaml") or second_status == 404:
            raise FileNotFoundError(url)

        return Reader()

    def fake_interprete_file_source(source: Any) -> Any:
        raise FileNotFoundError(source)

    monkeypatch.setattr(io_utils, "interprete_file_source", fake_interprete_file_source)
    monkeypatch.setattr(io_utils, "get_reader", fake_get_reader)
    monkeypatch.setattr(
        io_utils.settings,
        "collection_http_pattern",
        (
            "https://example.com/{bioimageio_id}/missing.yaml",
            "https://example.com/{bioimageio_id}/bioimageio.yaml",
        ),
    )

    if second_status == 200:
        opened = io_utils.open_bioimageio_yaml("collection-id")
        assert opened.original_file_name == "bioimageio.yaml"
    else:
        with pytest.raises(
            ValueError, match="Could not resolve collection ID 'collection-id'"
        ):
            _ = io_utils.open_bioimageio_yaml("collection-id")

    assert requested_urls == [
        "https://example.com/collection-id/missing.yaml",
        "https://example.com/collection-id/bioimageio.yaml",
    ]


_DATASET_YAML = b"type: dataset\nformat_version: 0.3.0\n"
_MISMATCHED_SHA256 = Sha256("0" * 64)


@pytest.mark.parametrize("typed_url", [False, True])
def test_open_bioimageio_yaml_preserves_url_fetch_error(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    respx_mock: MockRouter,
    typed_url: bool,
):
    from bioimageio.spec._internal import io_utils
    from bioimageio.spec.common import HttpUrl

    monkeypatch.setattr(io_utils.settings, "cache_path", tmp_path)
    url = "https://example.com/model/rdf.yaml?version=v0"
    route = respx_mock.get(url).mock(httpx.Response(404))

    with ValidationContext(perform_io_checks=False):
        source = HttpUrl(url) if typed_url else url
        with pytest.raises(httpx.HTTPStatusError) as error:
            _ = io_utils.open_bioimageio_yaml(source, progressbar=False)

    assert error.value.response.status_code == 404
    assert respx_mock.calls == [route.calls.last]


def test_open_bioimageio_yaml_raises_checksum_error_for_local_str_source(
    tmp_path: Path,
):
    from bioimageio.spec._internal.io import Sha256Mismatch
    from bioimageio.spec._internal.io_utils import open_bioimageio_yaml

    source = tmp_path / "bioimageio.yaml"
    _ = source.write_bytes(_DATASET_YAML)

    with pytest.raises(Sha256Mismatch):
        _ = open_bioimageio_yaml(str(source), sha256=_MISMATCHED_SHA256)


def test_open_bioimageio_yaml_raises_checksum_error_for_url_str_source(
    respx_mock: MockRouter,
):
    from genericache import DigestMismatch

    from bioimageio.spec._internal.io_utils import open_bioimageio_yaml

    url = "https://example.com/model/bioimageio.yaml"
    _ = respx_mock.get(url).mock(httpx.Response(200, content=_DATASET_YAML))

    with ValidationContext(disable_cache=True), pytest.raises(DigestMismatch):
        _ = open_bioimageio_yaml(url, sha256=_MISMATCHED_SHA256, progressbar=False)


@pytest.mark.parametrize("second_matches", [False, True])
def test_open_bioimageio_yaml_raises_checksum_error_for_collection_id(
    monkeypatch: pytest.MonkeyPatch, respx_mock: MockRouter, second_matches: bool
):
    import hashlib

    from genericache import DigestMismatch

    from bioimageio.spec._internal import io_utils

    monkeypatch.setattr(
        io_utils.settings,
        "collection_http_pattern",
        (
            "https://example.com/{bioimageio_id}/rdf.yaml",
            "https://example.com/{bioimageio_id}/bioimageio.yaml",
        ),
    )
    other_content = b"type: dataset\nformat_version: 0.2.4\n"
    _ = respx_mock.get("https://example.com/collection-id/rdf.yaml").mock(
        httpx.Response(200, content=other_content)
    )
    _ = respx_mock.get("https://example.com/collection-id/bioimageio.yaml").mock(
        httpx.Response(200, content=_DATASET_YAML if second_matches else other_content)
    )
    sha256 = Sha256(hashlib.sha256(_DATASET_YAML).hexdigest())

    with ValidationContext(disable_cache=True):
        if second_matches:
            opened = io_utils.open_bioimageio_yaml(
                "collection-id", sha256=sha256, progressbar=False
            )
            assert opened.original_file_name == "bioimageio.yaml"
        else:
            with pytest.raises(DigestMismatch):
                _ = io_utils.open_bioimageio_yaml(
                    "collection-id", sha256=sha256, progressbar=False
                )


def test_load_dataset_description(covid_if_dataset_path: Path, tmp_path: Path):
    from bioimageio.spec import load_dataset_description
    from bioimageio.spec._io import save_bioimageio_yaml_only
    from bioimageio.spec.dataset.v0_2 import DatasetDescr

    dataset_descr = load_dataset_description(covid_if_dataset_path)
    assert isinstance(dataset_descr, DatasetDescr)

    # this example happens to consist only of the bioimageio.yaml file,
    # so we can test the roundtrip with `save_bioimageio_yaml_only`
    save_bioimageio_yaml_only(dataset_descr, tmp_path / "dataset.yaml")
    dataset_descr2 = load_dataset_description(tmp_path / "dataset.yaml")
    assert isinstance(dataset_descr2, DatasetDescr)  # we cannot expect
    assert dataset_descr.model_dump(mode="json") == dataset_descr2.model_dump(
        mode="json"
    )
