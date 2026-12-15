from __future__ import annotations

from collections.abc import Callable, Mapping
from copy import deepcopy
from datetime import datetime, timezone
from types import MappingProxyType
from typing import Any

import pytest
from pydantic import RootModel, ValidationError

from bioimageio.spec import (
    build_description,
    load_model_description,
    validate_format,
)
from bioimageio.spec._internal.io import FileDescr
from bioimageio.spec._internal.license_id import LicenseId
from bioimageio.spec._internal.url import HttpUrl
from bioimageio.spec._internal.validation_context import ValidationContext
from bioimageio.spec.model.v0_5 import (
    ArchitectureFromFileDescr,
    Author,
    AxisId,
    BatchAxis,
    ChannelAxis,
    CiteEntry,
    Datetime,
    Identifier,
    InputAxis,
    InputTensorDescr,
    IntervalOrRatioDataDescr,
    KerasHdf5WeightsDescr,
    Maintainer,
    ModelDescr,
    ModelId,
    OnnxWeightsDescr,
    OutputTensorDescr,
    ParameterizedSize,
    PytorchStateDictWeightsDescr,
    Sha256,
    SizeReference,
    SpaceInputAxis,
    SpaceOutputAxis,
    TensorDescrBase,
    TensorflowJsWeightsDescr,
    TensorflowSavedModelBundleWeightsDescr,
    TensorId,
    TorchscriptWeightsDescr,
    Version,
    WeightsDescr,
    validate_tensors,
)
from tests.conftest import UNET2D_ROOT
from tests.utils import check_node, check_type


@pytest.mark.parametrize(
    "kwargs",
    [
        {
            "id": "t0",
            "test_tensor": {"source": UNET2D_ROOT / "test_input.npy"},
            "data": {"values": ["cat", "dog", "parrot"]},
            "axes": [{"type": "channel", "channel_names": ["animal"]}],
        },
        {
            "id": "t1",
            "test_tensor": {"source": UNET2D_ROOT / "test_input.npy"},
            "data": [
                {"values": ["cat", "dog", "parrot"]},
                {"values": ["mouse", "zebra", "elephant"]},
            ],
            "axes": [{"type": "channel", "channel_names": ["animal", "other_animal"]}],
        },
        {
            "id": "t2",
            "test_tensor": {"source": UNET2D_ROOT / "test_input.npy"},
            "data": [
                {"values": [1, 2, 3]},
                {"type": "uint8"},
            ],
            "axes": [
                {"type": "channel", "channel_names": ["animal_code", "animal_count"]}
            ],
        },
        pytest.param(
            {
                "id": "t3",
                "test_tensor": {"source": UNET2D_ROOT / "test_input.npy"},
                "data": [
                    {"values": ["mouse", "zebra", "elephant"]},
                    {"type": "uint8"},
                ],
                "axes": [
                    {"type": "channel", "channel_names": ["animal_code", "count"]}
                ],
            },
            id="string values and uint data type",
        ),
    ],
)
def test_tensor_base(kwargs: dict[str, Any]):
    check_node(
        TensorDescrBase, kwargs, context=ValidationContext(perform_io_checks=False)
    )


@pytest.mark.parametrize(
    "kwargs",
    [
        pytest.param(
            {
                "id": "t5",
                "test_tensor": {"source": UNET2D_ROOT / "test_input.npy"},
                "data": [
                    {"values": ["cat", "dog", "parrot"]},
                    {"values": [1.1, 2.2, 3.3]},
                ],
            },
            id="str and float values",
        ),
        pytest.param(
            {
                "id": "t7",
                "test_tensor": {"source": UNET2D_ROOT / "test.npy"},
                "data": [
                    {"values": ["mouse", "zebra", "elephant"]},
                    {"type": "int8"},
                ],
            },
            id="string values and int data type",
        ),
    ],
)
def test_tensor_base_invalid(kwargs: dict[str, Any]):
    check_node(
        TensorDescrBase,
        kwargs,
        is_invalid=True,
        context=ValidationContext(perform_io_checks=False),
    )


@pytest.mark.parametrize(
    "kwargs",
    [
        {
            "id": "input_1",
            "description": "Input 1",
            "data": {"type": "float32", "range": ["-inf", float("inf")]},
            "axes": [
                {"type": "space", "id": "x", "size": 10},
                {"type": "space", "id": "y", "size": 11},
                {"type": "channel", "channel_names": tuple("abc")},
            ],
            "preprocessing": [
                {
                    "id": "scale_range",
                    "kwargs": {
                        "max_percentile": 99,
                        "min_percentile": 5,
                        "axes": ("x", "y"),
                    },
                }
            ],
            "test_tensor": {"source": UNET2D_ROOT / "test_input.npy"},
        }
    ],
)
def test_input_tensor(kwargs: dict[str, Any]):
    check_node(
        InputTensorDescr, kwargs, context=ValidationContext(perform_io_checks=False)
    )


@pytest.mark.parametrize(
    "kwargs",
    [
        pytest.param(
            {
                "id": "input_2",
                "test_tensor": {"source": UNET2D_ROOT / "test.npy"},
                "data": [
                    {"values": ["cat", "dog", "parrot"]},
                    {"values": ["mouse", "zebra", "elephant"]},
                ],
                "axes": [{"type": "channel", "channel_names": ["a", "b", "c"]}],
            },
            id="channel mismatch",
        ),
    ],
)
def test_input_tensor_invalid(kwargs: dict[str, Any]):
    check_node(
        InputTensorDescr,
        kwargs,
        is_invalid=True,
        context=ValidationContext(perform_io_checks=False),
    )


def test_input_tensor_error_count(model_data: dict[str, Any]):
    """this test checks that the discrminated union for `InputAxis` does its
    thing and we don't get errors for all options"""
    from bioimageio.spec import build_description

    model_data["inputs"][0]["axes"][0]["id"] = 42
    invalid = build_description(
        model_data, context=ValidationContext(perform_io_checks=False)
    )
    assert len(invalid.validation_summary.details[0].errors) == 1, (
        invalid.validation_summary.details[0].errors
    )


@pytest.mark.parametrize(
    "kwargs",
    [{}, {"type": "batch"}],
)
def test_batch_axis(kwargs: dict[str, Any]):
    check_node(
        BatchAxis,
        kwargs,
        expected_dump_python={
            "type": "batch",
            "name": "batch",
            "description": "",
            "size": None,
        },
    )


@pytest.mark.parametrize(
    "kwargs",
    [
        {"type": "space", "id": "x", "size": 10},
        SpaceInputAxis(id=AxisId("x"), size=10),
        {"type": "batch"},
    ],
)
def test_input_axis(kwargs: dict[str, Any] | SpaceInputAxis):
    check_type(InputAxis, kwargs)


@pytest.fixture(scope="module")
def model():
    """reuse model object to avoid expensive model validation,
    use only when not manipulating the model!"""
    with ValidationContext(perform_io_checks=False):
        return ModelDescr(
            documentation=FileDescr(source=UNET2D_ROOT / "README.md"),
            license=LicenseId("MIT"),
            git_repo=HttpUrl("https://github.com/bioimage-io/core-bioimage-io-python"),
            description="description",
            authors=[
                Author(name="Author 1", affiliation="Affiliation 1"),
                Author(name="Author 2"),
            ],
            maintainers=[
                Maintainer(
                    name="Maintainer 1",
                    affiliation="Affiliation 1",
                    github_user="fynnbe",
                ),
                Maintainer(github_user="githubuser2"),
            ],
            timestamp=Datetime(datetime.now(timezone.utc)),
            cite=[CiteEntry(text="Paper title", url=HttpUrl("https://example.com/"))],
            inputs=[
                InputTensorDescr(
                    id=TensorId("input_1"),
                    description="Input 1",
                    data=IntervalOrRatioDataDescr(type="float32"),
                    axes=[
                        BatchAxis(),
                        ChannelAxis(channel_names=[Identifier("intensity")]),
                        SpaceInputAxis(
                            id=AxisId("x"),
                            size=SizeReference(
                                tensor_id=TensorId("input_1"), axis_id=AxisId("y")
                            ),
                            concatenable=False,
                        ),
                        SpaceInputAxis(
                            id=AxisId("y"),
                            size=ParameterizedSize(min=256, step=8),
                            concatenable=False,
                        ),
                    ],
                    test_tensor=FileDescr(source=UNET2D_ROOT / "test_input.npy"),
                ),
            ],
            outputs=[
                OutputTensorDescr(
                    id=TensorId("output_1"),
                    description="Output 1",
                    axes=[
                        BatchAxis(),
                        ChannelAxis(channel_names=[Identifier("intensity")]),
                        SpaceOutputAxis(id=AxisId("x"), size=512),
                        SpaceOutputAxis(id=AxisId("y"), size=512),
                    ],
                    test_tensor=FileDescr(source=UNET2D_ROOT / "test_output.npy"),
                ),
            ],
            name="Model",
            tags=[],
            weights=WeightsDescr(
                onnx=OnnxWeightsDescr(
                    source=UNET2D_ROOT / "weights.onnx", opset_version=15
                )
            ),
            type="model",
        )


@pytest.fixture(scope="module")
def const_model_data(model: ModelDescr):
    data = model.model_dump(mode="json")
    assert data["documentation"]["source"] == str(UNET2D_ROOT / "README.md"), (
        data["documentation"],
        str(UNET2D_ROOT / "README.md"),
    )
    return MappingProxyType(data)


@pytest.fixture
def model_data(const_model_data: Mapping[str, Any]):
    return deepcopy(dict(const_model_data))


@pytest.mark.parametrize(
    "update",
    [
        {"run_mode": {"name": "special_run_mode", "kwargs": {"marathon": True}}},
        {
            "weights": {
                "torchscript": {
                    "source": UNET2D_ROOT / "weights.onnx",
                    "pytorch_version": 1.15,
                }
            }
        },
        {
            "weights": {
                "keras_hdf5": {
                    "source": UNET2D_ROOT / "weights.onnx",
                    "tensorflow_version": 1.10,
                }
            }
        },
        {
            "weights": {
                "tensorflow_js": {
                    "source": UNET2D_ROOT / "weights.onnx",
                    "tensorflow_version": 1.10,
                }
            }
        },
        {
            "weights": {
                "tensorflow_saved_model_bundle": {
                    "source": UNET2D_ROOT / "weights.onnx",
                    "tensorflow_version": 1.10,
                }
            }
        },
        {
            "weights": {
                "onnx": {"source": UNET2D_ROOT / "weights.onnx", "opset_version": 15}
            }
        },
        {
            "weights": {
                "pytorch_state_dict": {
                    "source": UNET2D_ROOT / "weights.onnx",
                    "pytorch_version": "1.15",
                    "architecture": {
                        "callable": "Model",
                        "source": "https://example.com/file.py",
                        "sha256": "0" * 64,  # dummy sha256
                    },
                },
            }
        },
    ],
)
def test_model(model_data: dict[str, Any], update: dict[str, Any]):
    model_data.update(update)
    summary = validate_format(
        model_data, context=ValidationContext(perform_io_checks=False)
    )
    summary.display()
    assert summary.status == "valid-format", summary.display()


@pytest.mark.parametrize("axis_type", ["index", "time", "space"])
@pytest.mark.parametrize("referenced", [False, True])
@pytest.mark.parametrize("concatenable", [True, "applicable", "reproducible"])
def test_concatenable_input_axis(
    model_data: dict[str, Any],
    axis_type: str,
    referenced: bool,
    concatenable: bool | str,
):
    input_axis = model_data["inputs"][0]["axes"][3]
    input_axis.update(type=axis_type, concatenable=concatenable)
    if axis_type == "index":
        input_axis.pop("unit")
        input_axis.pop("scale")
    if referenced:
        model_data["outputs"][0]["axes"][3]["size"] = {
            "tensor_id": "input_1",
            "axis_id": "y",
        }

    with ValidationContext(perform_io_checks=False):
        if referenced:
            _ = ModelDescr.model_validate(model_data)
        else:
            with pytest.raises(ValidationError, match=r"input_1\.y"):
                _ = ModelDescr.model_validate(model_data)


def test_concatenable_axes_are_matched_by_tensor_id(model_data: dict[str, Any]):
    second_input = deepcopy(model_data["inputs"][0])
    second_input["id"] = "input_2"
    second_input["axes"] = [second_input["axes"][3]]
    second_input["axes"][0]["concatenable"] = True
    model_data["inputs"].append(second_input)
    model_data["outputs"][0]["axes"][3]["size"] = {
        "tensor_id": "input_1",
        "axis_id": "y",
    }

    with (
        ValidationContext(perform_io_checks=False),
        pytest.raises(ValidationError, match=r"input_2\.y"),
    ):
        _ = ModelDescr.model_validate(model_data)


def test_concatenable_axis_can_be_referenced_by_another_output(
    model_data: dict[str, Any],
):
    model_data["inputs"][0]["axes"][3]["concatenable"] = True
    second_output = deepcopy(model_data["outputs"][0])
    second_output["id"] = "output_2"
    second_output["axes"][3]["size"] = {"tensor_id": "input_1", "axis_id": "y"}
    model_data["outputs"].append(second_output)

    with ValidationContext(perform_io_checks=False):
        _ = ModelDescr.model_validate(model_data)


def test_concatenable_batch_axis_requires_output_batch(model_data: dict[str, Any]):
    model_data["outputs"][0]["axes"].pop(0)
    with (
        ValidationContext(perform_io_checks=False),
        pytest.raises(ValidationError, match=r"input_1\.batch"),
    ):
        _ = ModelDescr.model_validate(model_data)


def test_warn_long_name(model_data: dict[str, Any]):
    model_data["name"] = (
        "veeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeery loooooooooooooooong name"
    )
    summary = validate_format(
        model_data, context=ValidationContext(perform_io_checks=False)
    )

    assert summary.status == "valid-format", summary.display()
    assert summary.details[1].warnings[0].loc == ("name",), summary.display()
    assert summary.details[1].warnings[0].msg == "Name longer than 64 characters."


def test_model_schema_raises_invalid_input_id(model_data: dict[str, Any]):
    model_data["inputs"][0]["id"] = "invalid/id"
    summary = validate_format(
        model_data, context=ValidationContext(perform_io_checks=False)
    )
    assert summary.status == "failed", summary.display()


def test_output_fixed_shape_too_small(model_data: dict[str, Any]):
    model_data["outputs"][0]["halo"] = 999
    summary = validate_format(
        model_data, context=ValidationContext(perform_io_checks=False)
    )
    assert summary.status == "failed", summary.display()


def test_get_axis_sizes_with_surplus_n(model: ModelDescr):
    key = (model.inputs[0].id, AxisId("y"))
    _ = model.get_axis_sizes(ns={key: 1}, batch_size=1)


def test_get_axis_sizes_with_partial_max_size(model: ModelDescr):
    key = (model.inputs[0].id, AxisId("y"))
    ns = {key: 100}
    wo_max_shape = model.get_axis_sizes(ns=ns)
    with_max_shape = model.get_axis_sizes(ns=ns, max_input_shape={key: 32})
    assert wo_max_shape.inputs[key] > with_max_shape.inputs[key]


def test_get_axis_sizes_raises_with_missing_n(model_data: dict[str, Any]):
    model_data["inputs"][0]["axes"][2] = {
        "type": "space",
        "id": "x",
        "size": {"min": 10, "step": 5},
        "concatenable": False,
    }

    with ValidationContext(perform_io_checks=False):
        model = ModelDescr(**model_data)

    with pytest.raises(ValueError):
        _ = model.get_axis_sizes(ns={}, batch_size=1)


def test_output_ref_shape_mismatch(model_data: dict[str, Any]):
    model_data["outputs"][0]["axes"][2] = {
        "type": "space",
        "id": "x",
        "size": {"tensor_id": "input_1", "axis_id": "y"},
        "halo": 2,
    }
    summary = validate_format(
        model_data, context=ValidationContext(perform_io_checks=False)
    )
    assert summary.status == "valid-format", summary.display()
    # input_1.x -> input_1.z
    model_data["outputs"][0]["axes"][2] = {
        "type": "space",
        "id": "x",
        "size": {"tensor_id": "input_1", "axis_id": "z"},
        "halo": 2,
    }
    summary = validate_format(
        model_data, context=ValidationContext(perform_io_checks=False)
    )
    assert summary.status == "failed", summary.display()


def test_output_ref_shape_too_small(model_data: dict[str, Any]):
    model_data["outputs"][0]["axes"][2] = {
        "type": "space",
        "id": "x",
        "size": {"tensor_id": "input_1", "axis_id": "y"},
        "halo": 2,
    }
    summary = validate_format(
        model_data, context=ValidationContext(perform_io_checks=False)
    )
    assert summary.status == "valid-format", summary.display()

    model_data["outputs"][0]["axes"][2]["halo"] = 999
    summary = validate_format(
        model_data, context=ValidationContext(perform_io_checks=False)
    )
    assert summary.status == "failed", summary.display()


def test_model_has_parent_with_id(model_data: dict[str, Any]):
    model_data["parent"] = {"id": "10.5281/zenodo.5764892/6647674"}
    summary = validate_format(
        model_data, context=ValidationContext(perform_io_checks=False)
    )
    assert summary.status == "valid-format", summary.display()


def test_model_with_expanded_output(model_data: dict[str, Any]):
    model_data["outputs"][0]["axes"] = [
        {
            "type": "space",
            "id": "x",
            "size": {"tensor_id": "input_1", "axis_id": "y"},
            "scale": 0.5,
        },
        {
            "type": "space",
            "id": "y",
            "size": {"tensor_id": "input_1", "axis_id": "y"},
            "scale": 4,
        },
        {"type": "space", "id": "z", "size": 7},
        {"type": "channel", "channel_names": list("abc")},
        {"type": "batch"},
    ]

    model = build_description(
        model_data, context=ValidationContext(perform_io_checks=False)
    )
    assert isinstance(model, ModelDescr), model.validation_summary.format()
    actual_inputs, actual_outputs = model.get_axis_sizes(
        {(TensorId("input_1"), AxisId("y")): 1}, batch_size=13
    )
    expected_inputs = {
        (TensorId("input_1"), AxisId("batch")): 13,
        (TensorId("input_1"), AxisId("channel")): 1,
        (TensorId("input_1"), AxisId("x")): 256 + 8,
        (TensorId("input_1"), AxisId("y")): 256 + 8,
    }
    expected_outputs = {
        (TensorId("output_1"), AxisId("batch")): 13,
        (TensorId("output_1"), AxisId("channel")): 3,
        (TensorId("output_1"), AxisId("x")): 2 * (256 + 8),
        (TensorId("output_1"), AxisId("y")): (256 + 8) // 4,
        (TensorId("output_1"), AxisId("z")): 7,
    }
    assert actual_inputs == expected_inputs
    assert actual_outputs == expected_outputs


def test_model_rdf_is_valid_general_rdf(model_data: dict[str, Any]):
    model_data["type"] = "model_as_generic"
    model_data["format_version"] = "0.3.0"
    summary = validate_format(
        model_data, context=ValidationContext(perform_io_checks=False)
    )
    assert summary.status == "valid-format", summary.display()


def test_model_does_not_accept_unknown_fields(model_data: dict[str, Any]):
    model_data["unknown_additional_field"] = "shouldn't be here"
    summary = validate_format(
        model_data, context=ValidationContext(perform_io_checks=False)
    )
    assert summary.status == "failed", summary.display()


def test_empty_axis_data():
    from bioimageio.spec.model.v0_5 import InputAxis as InputAxisUnion
    from bioimageio.spec.model.v0_5 import OutputAxis as OutputAxisUnion

    InputAxis = RootModel[InputAxisUnion]

    with pytest.raises(ValidationError):
        _ = InputAxis.model_validate({})

    OutputAxis = RootModel[OutputAxisUnion]

    with pytest.raises(ValidationError):
        _ = OutputAxis.model_validate({})


@pytest.mark.parametrize(
    "a,b", [(TensorId("t"), TensorId("t")), (AxisId("a"), AxisId("a"))]
)
def test_identifier_identity(a: Any, b: Any):
    assert a == b


def test_validate_parameterized_size(model: ModelDescr):
    param_size = model.inputs[0].axes[3].size
    assert isinstance(param_size, ParameterizedSize), type(param_size)
    assert (actual := param_size.validate_size(512)) == 512, actual


def test_absolute_tolerance(model_data: dict[str, Any]):
    model_data["config"]["bioimageio"]["reproducibility_tolerance"] = [
        {"absolute_tolerance": 100000}
    ]
    with ValidationContext(perform_io_checks=False):
        model_descr = ModelDescr.model_validate(model_data)

    with pytest.raises(ValueError), ValidationContext(perform_io_checks=True):
        _ = model_descr._validate_test_tensors()  # type: ignore[reportPrivateUsage]


@pytest.mark.parametrize(
    ("concatenable", "minimum_size", "expect_error"),
    [
        ("reproducible", 512, True),
        ("reproducible", 504, False),
        (True, 512, False),
        ("applicable", 512, False),
    ],
)
def test_reproducible_concatenable_test_tensor_size(
    model_data: dict[str, Any],
    concatenable: bool | str,
    minimum_size: int,
    expect_error: bool,
):
    input_axis = model_data["inputs"][0]["axes"][3]
    input_axis.update(
        concatenable=concatenable,
        size={"min": minimum_size, "step": 8},
    )
    model_data["outputs"][0]["axes"][3]["size"] = {
        "tensor_id": "input_1",
        "axis_id": "y",
    }

    with ValidationContext(perform_io_checks=False):
        model_descr = ModelDescr.model_validate(model_data)

    with ValidationContext(perform_io_checks=True):
        if expect_error:
            with pytest.raises(ValueError, match="must be larger than minimum size"):
                _ = model_descr._validate_test_tensors()  # type: ignore[reportPrivateUsage]
        else:
            _ = model_descr._validate_test_tensors()  # type: ignore[reportPrivateUsage]


def test_old_format_concatenable_defaults_to_false(model_data: dict[str, Any]):
    model_data["format_version"] = "0.5.14"
    axes = model_data["inputs"][0]["axes"]
    for a in axes:
        _ = a.pop("concatenable", None)

    axes[3]["concatenable"] = True
    model_data["outputs"][0]["axes"][3]["size"] = {
        "tensor_id": "input_1",
        "axis_id": "y",
    }

    with ValidationContext(perform_io_checks=False):
        descr = ModelDescr.model_validate(model_data)

    assert descr.format_version == ModelDescr.implemented_format_version
    assert descr.inputs[0].axes[2].concatenable is False
    assert descr.inputs[0].axes[3].concatenable is True


def test_get_set_weights_descr(model: ModelDescr):
    available = model.weights.available_formats
    assert not any(a in model.weights.missing_formats for a in available), (
        model.weights.missing_formats,
        available,
    )
    with ValidationContext(perform_io_checks=False):
        root_url = "https://example.com/"
        model.weights.keras_hdf5 = KerasHdf5WeightsDescr(
            source=HttpUrl(root_url + "weights.h5"), tensorflow_version=Version("2.10")
        )
        model.weights.pytorch_state_dict = PytorchStateDictWeightsDescr(
            source=HttpUrl(root_url + "weights.pth"),
            pytorch_version=Version("1.15"),
            architecture=ArchitectureFromFileDescr(
                callable=Identifier("Model"),
                source=HttpUrl(root_url + "code.py"),
                sha256=Sha256("0" * 64),  # dummy sha256
            ),
        )
        model.weights.torchscript = TorchscriptWeightsDescr(
            source=HttpUrl(root_url + "weights_ts.pt"), pytorch_version=Version("1.15")
        )
        model.weights.tensorflow_saved_model_bundle = (
            TensorflowSavedModelBundleWeightsDescr(
                source=HttpUrl(root_url + "weights_sm"),
                tensorflow_version=Version("2.10"),
            )
        )
        model.weights.tensorflow_js = TensorflowJsWeightsDescr(
            source=HttpUrl(root_url + "weights_js"), tensorflow_version=Version("2.10")
        )
        model.weights.onnx = None


# --- postprocessing tests ---


def test_custom_postprocessing_with_source():
    """Custom op: source + sha256 packaged with the model."""
    from bioimageio.spec.model.v0_5 import CustomProcessingDescr

    with ValidationContext(perform_io_checks=False):
        descr = CustomProcessingDescr.model_validate(
            {
                "id": "custom",
                "callable": "my_postprocess",
                "source": "my_postprocess.py",
                "sha256": "a" * 64,
                "kwargs": {"threshold": 0.5},
            }
        )
    assert descr.id == "custom"
    assert descr.callable == "my_postprocess"
    assert descr.source is not None
    assert descr.sha256 is not None
    assert descr.kwargs == {"threshold": 0.5}


def test_custom_postprocessing_source_required():
    """source is a required field — omitting it raises a validation error."""
    import pytest
    from pydantic import ValidationError

    from bioimageio.spec.model.v0_5 import CustomProcessingDescr

    with pytest.raises(ValidationError):
        _ = CustomProcessingDescr.model_validate(
            {
                "id": "custom",
                "callable": "my_postprocess",
                # source intentionally omitted
            }
        )


@pytest.mark.parametrize("blockwise", [None, True, False])
def test_custom_postprocessing_blockwise(
    model_data: dict[str, Any], blockwise: bool | None
):
    from bioimageio.spec.model.v0_5 import CustomProcessingDescr

    custom: dict[str, Any] = {
        "id": "custom",
        "callable": "my_postprocess",
        "source": "my_postprocess.py",
    }
    if blockwise is None:
        model_data["format_version"] = "0.5.15"
    else:
        custom["blockwise"] = blockwise
    model_data["outputs"][0]["postprocessing"] = [custom]

    with ValidationContext(perform_io_checks=False):
        result = ModelDescr.model_validate(model_data)

    op = result.outputs[0].postprocessing[0]
    assert isinstance(op, CustomProcessingDescr)
    assert op.blockwise is (True if blockwise is None else blockwise)

    output = result.model_dump(mode="json", exclude_unset=True)["outputs"][0]
    assert output["postprocessing"][0].get("blockwise") is blockwise


@pytest.mark.parametrize("measure_of_spread", [None, "std", "mad"])
def test_zero_mean_unit_variance_scale(
    model_data: dict[str, Any], measure_of_spread: str | None
):
    from bioimageio.spec.model.v0_5 import ZeroMeanUnitVarianceDescr

    kwargs: dict[str, Any] = {"axes": ["x", "y"]}
    if measure_of_spread is None:
        model_data["format_version"] = "0.5.16"
    else:
        kwargs["measure_of_spread"] = measure_of_spread
    model_data["inputs"][0]["preprocessing"] = [
        {"id": "zero_mean_unit_variance", "kwargs": kwargs}
    ]

    with ValidationContext(perform_io_checks=False):
        result = ModelDescr.model_validate(model_data)

    assert result.format_version == ModelDescr.implemented_format_version
    [op] = [
        p
        for p in result.inputs[0].preprocessing
        if isinstance(p, ZeroMeanUnitVarianceDescr)
    ]
    assert op.kwargs.measure_of_spread == (measure_of_spread or "std")


def test_zero_mean_unit_variance_invalid_scale(model_data: dict[str, Any]):
    model_data["inputs"][0]["preprocessing"] = [
        {"id": "zero_mean_unit_variance", "kwargs": {"measure_of_spread": "iqr"}}
    ]
    with ValidationContext(perform_io_checks=False), pytest.raises(ValidationError):
        _ = ModelDescr.model_validate(model_data)


@pytest.mark.parametrize(
    "dtype,expected_range",
    [
        ("uint8", (0, 255)),
        ("uint16", (0, 65535)),
        ("int32", (-2147483648, 2147483647)),
        ("uint64", (0, 18446744073709551615)),
    ],
)
def test_nominal_instance_ids(dtype: str, expected_range: tuple[int, int]):
    from bioimageio.spec.model.v0_5 import NominalOrOrdinalDataDescr

    data = NominalOrOrdinalDataDescr.model_validate(
        {"values": "instance_ids", "type": dtype}
    )
    assert data.values == "instance_ids"
    assert data.range == expected_range
    assert data.model_dump(mode="json")["values"] == "instance_ids"


@pytest.mark.parametrize("dtype", ["bool", "float32", "float64"])
def test_nominal_instance_ids_requires_integer_type(dtype: str):
    from bioimageio.spec.model.v0_5 import NominalOrOrdinalDataDescr

    with pytest.raises(ValidationError, match="requires an integer data type"):
        _ = NominalOrOrdinalDataDescr.model_validate(
            {"values": "instance_ids", "type": dtype}
        )


@pytest.mark.parametrize("values", ["labels", "ids", ["instance_ids", 1]])
def test_nominal_invalid_values(values: Any):
    from bioimageio.spec.model.v0_5 import NominalOrOrdinalDataDescr

    with pytest.raises(ValidationError):
        _ = NominalOrOrdinalDataDescr.model_validate(
            {"values": values, "type": "uint8"}
        )


def test_model_with_instance_id_output(model_data: dict[str, Any]):
    model_data["outputs"][0]["data"] = {"type": "uint16", "values": "instance_ids"}
    with ValidationContext(perform_io_checks=False):
        result = ModelDescr.model_validate(model_data)

    assert result.format_version == ModelDescr.implemented_format_version
    data = result.outputs[0].data
    assert not isinstance(data, list)
    assert data.values == "instance_ids"  # pyright: ignore[reportAttributeAccessIssue]


def test_custom_op_class_style():
    """Both callable class and factory function work as custom ops."""
    import numpy as np
    from numpy.typing import NDArray

    # -- class style --
    class MyClassOp:
        def __init__(self, threshold: float = 0.5) -> None:
            super().__init__()
            self.threshold = threshold

        def __call__(self, *arrays: NDArray[np.generic]) -> NDArray[np.generic]:
            return (arrays[0] > self.threshold).astype(np.uint8)  # type: ignore[return-value]

    op = MyClassOp(threshold=0.3)
    arr: NDArray[np.float64] = np.array([0.1, 0.4])
    result = op(arr)
    assert list(result) == [0, 1]

    # -- factory function style --
    def my_factory_op(
        threshold: float = 0.5,
    ) -> Callable[..., NDArray[np.generic]]:
        def run(*arrays: NDArray[np.generic]) -> NDArray[np.generic]:
            return (arrays[0] > threshold).astype(np.uint8)  # type: ignore[return-value]

        return run

    op2 = my_factory_op(threshold=0.3)
    result2 = op2(arr)
    assert list(result2) == [0, 1]

    # Both produce the same result — they are runtime-equivalent
    assert list(result) == list(result2)


def test_input_is_output_of(model: ModelDescr):
    affable_shark = load_model_description(
        "affable-shark", perform_io_checks=False, format_version="latest"
    )
    with pytest.raises(ValidationError):
        model.inputs[0].output_of = ModelId("affable-shark")

    model.inputs[0].id = affable_shark.outputs[0].id
    model.inputs[0].output_of = ModelId("affable-shark")


@pytest.mark.parametrize(
    "raw,norm",
    [
        ("b", "batch"),
        ("B", "batch"),
        ("c", "channel"),
        ("C", "channel"),
        ("x", "x"),
        ("X", "x"),
        ("y", "y"),
        ("Y", "y"),
        ("z", "z"),
        ("Z", "z"),
        ("I", "index"),
        ("t", "time"),
        ("Quannel", "quannel"),
        ("Ind", "ind"),
    ],
)
def test_normalize_axis_id(raw: str, norm: str):
    from bioimageio.spec.model.v0_5 import AxisId

    processed = str(AxisId(raw))
    assert processed == norm, f"raw: {raw}, processed: {processed}, expected: {norm}"


def test_SizeReference_get_size_floatingpoint():
    sr = SizeReference(tensor_id=TensorId("input"), axis_id=AxisId("y"))
    x = SpaceInputAxis(
        id=AxisId("y"),
        size=ParameterizedSize(min=44, step=1),
        scale=0.24,
        unit="micrometer",
    )
    y = SpaceOutputAxis(id=AxisId("y"), size=sr, scale=0.24, unit="micrometer")

    assert isinstance(y.size, SizeReference)
    assert y.size.get_size(y, x, n=0) == 44


def test_validate_tensors_size_reference_float():
    """Test the scale validation"""
    import numpy as np

    scale = 0.24
    ipt = InputTensorDescr(
        id=TensorId("input"),
        data=IntervalOrRatioDataDescr(type="float32"),
        axes=[
            BatchAxis(),
            ChannelAxis(channel_names=[Identifier("intensity")]),
            SpaceInputAxis(
                id=AxisId("y"),
                size=ParameterizedSize(min=44, step=1),
                scale=scale,
                unit="micrometer",
            ),
        ],
    )
    out = OutputTensorDescr(
        id=TensorId("output"),
        data=IntervalOrRatioDataDescr(type="float32"),
        axes=[
            BatchAxis(),
            ChannelAxis(channel_names=[Identifier("intensity")]),
            SpaceOutputAxis(
                id=AxisId("y"),
                size=SizeReference(tensor_id=TensorId("input"), axis_id=AxisId("y")),
                scale=scale,
                unit="micrometer",
            ),
        ],
    )
    array = np.ones((1, 1, 44), dtype="float32")

    validate_tensors({ipt.id: (ipt, array), out.id: (out, array)})

    with pytest.raises(ValueError, match="invalid for referenced size"):
        validate_tensors({ipt.id: (ipt, array), out.id: (out, array[:, :, :43])})


@pytest.fixture(scope="module")
def multi_tensor_model() -> ModelDescr:
    model = load_model_description(
        UNET2D_ROOT.parent / "unet2d_multi_tensor" / "bioimageio.yaml",
        perform_io_checks=False,
    )
    assert isinstance(model, ModelDescr)
    return model


def _sizes(extra: Mapping[str, int] | None = None, batch: int = 1):
    extra = dict(extra or {})
    return {
        TensorId(t): {
            AxisId("batch"): batch,
            AxisId("channel"): 1,
            AxisId("y"): 256,
            AxisId("x"): 256,
            **{AxisId(k): v for k, v in extra.items()},
        }
        for t in ("input0", "input1")
    }


def test_get_output_tensor_sizes_batch_size_mismatch(multi_tensor_model: ModelDescr):
    sizes = _sizes()
    sizes[TensorId("input0")][AxisId("batch")] = 2
    sizes[TensorId("input1")][AxisId("batch")] = 3
    with pytest.raises(ValueError, match="batch size mismatch"):
        _ = multi_tensor_model.get_output_tensor_sizes(sizes)


def test_get_output_tensor_sizes_inconsistent_extra_axis_sizes(
    multi_tensor_model: ModelDescr,
):
    sizes = _sizes({"extra": 2})
    sizes[TensorId("input1")][AxisId("extra")] = 3
    with pytest.raises(ValueError, match="inconsistent sizes across input tensors"):
        _ = multi_tensor_model.get_output_tensor_sizes(sizes)


def test_get_output_tensor_sizes_mismatching_extra_axes(
    multi_tensor_model: ModelDescr,
):
    sizes = _sizes()
    sizes[TensorId("input0")][AxisId("extra")] = 2
    with pytest.raises(ValueError, match="same set of additonal axes"):
        _ = multi_tensor_model.get_output_tensor_sizes(sizes)
