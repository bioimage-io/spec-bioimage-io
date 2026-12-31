import io
import shutil
from pathlib import Path

import pytest
from deepdiff.diff import DeepDiff

from bioimageio.spec.model import v0_4, v0_5


def test_package_pytorch_export(tmp_path: Path, unet2d_path: Path):
    from bioimageio.spec import load_model_description, save_bioimageio_package

    model = load_model_description(
        unet2d_path, format_version="latest", perform_io_checks=False
    )
    assert isinstance(model, v0_5.ModelDescr)
    weights = tmp_path / "weights.pt2"
    _ = weights.write_bytes(b"Example exported program")
    model.weights["pytorch_export"] = v0_5.PytorchExportWeightsDescr(
        source=weights,
        pytorch_version=v0_5.Version("2.16.0"),
        parent="pytorch_state_dict",
    )

    output = save_bioimageio_package(
        model,
        output_path=tmp_path / "model.zip",
        weights_priority_order=("pytorch_export",),
    )
    packaged = load_model_description(output)

    assert isinstance(packaged, v0_5.ModelDescr)
    assert set(packaged.weights.available_formats) == {"pytorch_export"}
    entry = packaged.weights["pytorch_export"]
    assert isinstance(entry, v0_5.PytorchExportWeightsDescr)
    assert entry.parent is None
    assert entry.get_reader().read() == weights.read_bytes()

    with pytest.raises(ValueError, match=r"\.pt2"):
        _ = v0_5.PytorchExportWeightsDescr(
            source=output,
            pytorch_version=v0_5.Version("2.16.0"),
        )


def test_package(unet2d_path: Path):
    from bioimageio.spec import dump_description, load_description

    descr = load_description(unet2d_path)
    rdf1 = dump_description(descr)
    zip = descr.package()
    descr2 = load_description(zip)
    rdf2 = dump_description(descr2)

    # assert expected differences
    assert (
        rdf1["weights"]["pytorch_state_dict"].pop("source")  # type: ignore
        == "http://files.ilastik.org/bioimageio_test/unet2d_nuclei_broad_weights.torch"
    )
    assert (
        rdf2["weights"]["pytorch_state_dict"].pop("source")  # type: ignore
        == "unet2d_nuclei_broad_weights.torch"
    )

    diff = DeepDiff(rdf1, rdf2)
    assert not diff, diff.pretty()


def test_package_v0_4_local_architecture(unet2d_path_old: Path):
    from bioimageio.spec import get_package_content, load_model_description

    descr = load_model_description(unet2d_path_old, perform_io_checks=False)
    assert isinstance(
        descr.weights.pytorch_state_dict, v0_4.PytorchStateDictWeightsDescr
    )
    assert isinstance(
        descr.weights.pytorch_state_dict.architecture, v0_4.CallableFromFile
    )
    architecture = descr.weights.pytorch_state_dict.architecture.source_file

    package_content = get_package_content(descr, local_files_only=True)

    assert str(architecture) in package_content


def test_package_invalid():
    from bioimageio.spec import save_bioimageio_package

    with pytest.raises(ValueError, match=".* is invalid:.*"):
        _ = save_bioimageio_package({"invalid": True})


def test_save_bioimageio_package(unet2d_path: Path):
    from bioimageio.spec import load_model_description, save_bioimageio_package

    package_path = save_bioimageio_package(unet2d_path)
    assert package_path.exists()

    model = load_model_description(package_path)
    assert isinstance(model, v0_5.ModelDescr)


def test_save_bioimageio_package_to_stream(unet2d_path: Path):
    from bioimageio.spec import save_bioimageio_package_to_stream

    output_stream = io.BytesIO()
    stream = save_bioimageio_package_to_stream(unet2d_path, output_stream=output_stream)
    assert isinstance(stream, io.BytesIO)
    assert stream == output_stream


def test_save_bioimageio_package_to_stream_default(unet2d_path: Path):
    from bioimageio.spec import save_bioimageio_package_to_stream

    stream = save_bioimageio_package_to_stream(unet2d_path)
    assert isinstance(stream, io.BytesIO)


def test_save_bioimageio_package_as_folder(unet2d_path: Path, tmp_path: Path):
    from bioimageio.spec import load_description, save_bioimageio_package_as_folder

    package_folder = tmp_path / "package"
    _ = save_bioimageio_package_as_folder(unet2d_path, output_path=package_folder)

    # load package
    model = load_description(package_folder)
    assert isinstance(model, v0_5.ModelDescr)
    assert model.documentation is not None

    # alter package
    doc = model.documentation.source
    assert isinstance(doc, v0_5.RelativeFilePath)
    new_doc = f"copy_{doc}"
    _ = shutil.move(str(package_folder / str(doc)), str(package_folder / new_doc))
    model.documentation = v0_5.FileDescr(source=package_folder / new_doc)

    # export altered package
    altered_package = tmp_path / "altered_package"
    altered_package = save_bioimageio_package_as_folder(
        model, output_path=altered_package, weights_priority_order=["onnx"]
    )
    assert (altered_package / new_doc).exists(), altered_package / new_doc

    # load altered package
    reloaded_model = load_description(altered_package)
    assert isinstance(reloaded_model, v0_5.ModelDescr)
    assert reloaded_model.documentation is not None
    assert str(reloaded_model.documentation.source).startswith("copy_")
