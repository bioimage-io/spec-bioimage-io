from __future__ import annotations

from collections.abc import Collection, Mapping
from typing import Any

import httpx
import pytest

from bioimageio.spec import ValidationContext
from bioimageio.spec.common import HttpUrl, Sha256
from tests.utils import check_bioimageio_yaml, expensive_test, run_expensive_tests

INDEX_URL = "https://bioimage-io.github.io/collection/index.json"

KNOWN_INVALID = {
    "bountiful-moon-cake/v0",  # extra download_url field
    "enthralling-flatshoe/v0",  # plain cover and documentation paths
    "modest-spider/v0",  # non-batch id 'b'
    "naked-rabbit/v0",  # nonzero tolerance for a discrete output
}
EXCLUDE_FIELDS_FROM_ROUNDTRIP_DEFAULT: Collection[str] = {
    "version_number",  # deprecated field that gets dropped in favor of `version``
    "version",  # may be set from deprecated `version_number`
    "documentation",  # plain source to FileDescr(source=...)
    "covers",  # plain source to FileDescr(source=...)
    "config.bioimageio.reproducibility_tolerance",  # added by serializing defaults
    "inputs.axes.concatenable",  # set to False when converting from format < 0.5.15
}
EXCLUDE_FIELDS_FROM_ROUNDTRIP: Mapping[str, Collection[str]] = {
    "affable-shark/v0": {
        "inputs",  # preprocessing ensure_dtype added
        "documentation",  # plain source to FileDescr(source=...)
        "covers",  # plain source to FileDescr(source=...)
        "config.bioimageio.reproducibility_tolerance",  # added by serializing defaults
    },
    "charismatic-whale/v0": {
        "inputs",  # int -> float
        "outputs",  # int -> float
        "documentation",  # plain source to FileDescr(source=...)
        "covers",  # plain source to FileDescr(source=...)
        "config.bioimageio.reproducibility_tolerance",  # added by serializing defaults
    },
    "dynamic-t-rex/v0": {
        "inputs",  # int -> float
        "documentation",  # plain source to FileDescr(source=...)
        "covers",  # plain source to FileDescr(source=...)
    },
    "impartial-shrimp/v0": {
        "inputs",  # preprocessing ensure_dtype added
        "cite",
        "documentation",  # plain source to FileDescr(source=...)
        "covers",  # plain source to FileDescr(source=...)
        "config.bioimageio.reproducibility_tolerance",  # added by serializing defaults
    },
    "philosophical-panda/v0": {
        "outputs",  # int -> float
        "inputs.axes.concatenable",
        "documentation",  # plain source to FileDescr(source=...)
        "covers",  # plain source to FileDescr(source=...)
        "config.bioimageio.reproducibility_tolerance",  # added by serializing defaults
    },
    "polite-pig/v0": {
        "inputs",
        "outputs",
        "documentation",  # plain source to FileDescr(source=...)
        "covers",  # plain source to FileDescr(source=...)
    },
    "tough-lion/v0": {
        *EXCLUDE_FIELDS_FROM_ROUNDTRIP_DEFAULT,
        "inputs.preprocessing",  # inserted ensure_dtype shifts existing steps
    },
}


def _get_rdf_sources():
    response = httpx.get(INDEX_URL, follow_redirects=True).raise_for_status()
    items: Any = response.json()["items"]
    ret: dict[str, tuple[HttpUrl, Sha256]] = {}
    with ValidationContext(perform_io_checks=False):
        for item in items:
            if not (versions := item["versions"]):
                continue

            # The index lists versions from oldest to newest.
            version = versions[-1]
            resource_id = item["id"].removeprefix("bioimage-io/")
            ret[f"{resource_id}/{version['version']}"] = (
                HttpUrl(version["source"]),
                Sha256(version["sha256"]),
            )

    return ret


ALL_RDF_SOURCES: Mapping[str, tuple[HttpUrl, Sha256]] = (
    _get_rdf_sources() if run_expensive_tests else {}
)


@expensive_test
@pytest.mark.parametrize(
    "descr_url,sha,key",
    [
        pytest.param(descr_url, sha, key, id=key)
        for key, (descr_url, sha) in sorted(ALL_RDF_SOURCES.items())
    ],
)
def test_rdf(
    descr_url: HttpUrl,
    sha: Sha256,
    key: str,
    bioimageio_json_schema: Mapping[Any, Any],
):
    excl_fields = set(
        EXCLUDE_FIELDS_FROM_ROUNDTRIP.get(key, EXCLUDE_FIELDS_FROM_ROUNDTRIP_DEFAULT)
    )
    excl_fields.update(("inputs.axes.channel_colors", "outputs.axes.channel_colors"))
    check_bioimageio_yaml(
        descr_url,
        sha=sha,
        as_latest=False,
        is_invalid=key in KNOWN_INVALID,
        exclude_fields_from_roundtrip=excl_fields,
        bioimageio_json_schema=bioimageio_json_schema,
        perform_io_checks=False,
    )


@expensive_test
@pytest.mark.parametrize(
    "rdf_id",
    [
        "ambitious-sloth/v0",
        "breezy-handbag/v0",
        "faithful-chicken/v3",
        "ilastik:ilastik/v0",
        "uplifting-ice-cream/v0",
    ],
)
def test_exemplary_rdf(rdf_id: str, bioimageio_json_schema: Mapping[Any, Any]):
    """test a list of models we expect to be compatible with the latest spec version"""
    source, sha = ALL_RDF_SOURCES[rdf_id]
    excl_fields = set(
        EXCLUDE_FIELDS_FROM_ROUNDTRIP.get(rdf_id, EXCLUDE_FIELDS_FROM_ROUNDTRIP_DEFAULT)
    )
    excl_fields.update(("inputs.axes.channel_colors", "outputs.axes.channel_colors"))
    check_bioimageio_yaml(
        source,
        sha=sha,
        as_latest=True,
        exclude_fields_from_roundtrip=excl_fields,
        bioimageio_json_schema=bioimageio_json_schema,
        perform_io_checks=True,
    )
