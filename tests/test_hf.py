from pathlib import Path

import pytest

from bioimageio.spec import load_model_description
from bioimageio.spec.model.v0_5 import (
    Author,
    DatasetId,
    Evaluation,
    HttpUrl,
    LicenseId,
    LinkedModel,
    ModelId,
    OnnxWeightsDescr,
    Version,
    WeightsDescr,
)


@pytest.mark.parametrize("fill_meta", (True, False))
def test_hf(unet2d_path: Path, fill_meta: bool, tmp_path: Path):
    from bioimageio.spec._hf import push_to_hub

    model = load_model_description(unet2d_path, format_version="latest")
    model.id = ModelId("unet2d_nuclei_broad")

    if fill_meta:
        model.license = LicenseId("AAL")
        model.parent = LinkedModel(
            id=ModelId("unet2d_nuclei_broad_v0.1"),
            version=Version("0.1"),
        )
        model.config.bioimageio.architecture_type = "Unet"
        model.config.bioimageio.architecture_description = "A 2D Unet"
        model.config.bioimageio.modality = "fluorescence microscopy"
        model.config.bioimageio.target_structure = ["nuclei"]
        model.config.bioimageio.task = "segmentation"
        model.config.bioimageio.environmental_impact.hardware_type = "GTX 2080 Ti"
        model.config.bioimageio.environmental_impact.hours_used = 10
        model.config.bioimageio.environmental_impact.compute_region = "Germany"
        model.config.bioimageio.environmental_impact.co2_emitted = 0.54
        model.config.bioimageio.environmental_impact.cloud_provider = "EMBL Heidelberg"
        model.config.bioimageio.funded_by = "EMBL"
        model.config.bioimageio.new_version = ModelId(
            "huggingface/bioimageio/not_a_real_model"
        )
        model.config.bioimageio.out_of_scope_use = (
            "for testing only. do not use this model for real applications."
        )
        model.config.bioimageio.model_parameter_count = 123456
        model.config.bioimageio.training.training_epochs = 100
        model.config.bioimageio.training.training_batch_size = 10
        model.config.bioimageio.training.initial_learning_rate = 1e-4
        model.config.bioimageio.training.learning_rate_schedule = "ausgefuxt"
        model.config.bioimageio.training.loss_function = "dice_loss"
        model.config.bioimageio.training.loss_function_kwargs = {"smooth": 1e-5}
        model.config.bioimageio.training.optimizer = "Adam"
        model.config.bioimageio.training.optimizer_kwargs = {"weight_decay": 1e-5}
        model.config.bioimageio.training.regularization = "drop-out"
        model.config.bioimageio.training.training_duration = 1
        model.config.bioimageio.training.training_preprocessing = (
            "some preprocessing description"
        )
        model.config.bioimageio.inference_time = "super fast"
        model.config.bioimageio.memory_requirements_inference = "not much"
        model.config.bioimageio.memory_requirements_training = "also not much"
        model.config.bioimageio.evaluations.append(
            Evaluation(
                dataset_id=DatasetId("my_test_set"),
                dataset_source=HttpUrl("https://example.com/dataset_source"),
                dataset_role="test",
                sample_count=3,
                evaluation_factors=["nuclei", "membrane"],
                evaluation_factors_long=["cell nuclei", "cell membrane"],
                metrics=["DICE", "IoU"],
                metrics_long=["dice score", "IoU score"],
                results=[[1, 2], [3, 4]],
                results_summary="dummy summary",
            ),
        )
        model.config.bioimageio.evaluations.append(
            Evaluation(
                model_id=model.id,
                dataset_id=DatasetId("my_test_set"),
                dataset_source=HttpUrl("https://example.com/dataset_source"),
                dataset_role="independent",
                sample_count=3,
                evaluation_factors=["nuclei", "membrane"],
                evaluation_factors_long=["cell nuclei", "cell membrane"],
                metrics=["DICE", "IoU"],
                metrics_long=["dice score", "IoU score"],
                results=[[1, 2], [3, 4]],
                results_summary="dummy summary",
            ),
        )
    else:
        model.authors = []
        model.cite = []
        model.license = None
        assert model.weights.onnx is not None
        model.weights = WeightsDescr(
            onnx=OnnxWeightsDescr(
                source=model.weights.onnx.source,
                opset_version=11,
                comment="fake example weights",
            )
        )  # create invalid empty weights descr

    push_to_hub(model, "thefynnbe", prep_only_no_upload=True, prep_dir=tmp_path)

    if not fill_meta:
        with pytest.raises(ValueError):  # non-empty output dir
            push_to_hub(model, "thefynnbe", prep_only_no_upload=True, prep_dir=tmp_path)

        model.id = None
        with pytest.raises(ValueError):
            push_to_hub(model, "thefynnbe", prep_only_no_upload=True)


def test_push_to_hub_local_files_only(
    unet2d_path: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    from bioimageio.spec._hf import push_to_hub
    from bioimageio.spec._internal import io
    from bioimageio.spec._internal.validation_context import ValidationContext
    from bioimageio.spec.model.v0_5 import FileDescr

    def fail_download(source: HttpUrl, **kwargs: object):
        pytest.fail(f"Unexpected download of {source}")

    monkeypatch.setattr(io, "_open_url", fail_download)
    model = load_model_description(
        unet2d_path, format_version="latest", perform_io_checks=False
    )
    model.id = ModelId("unet2d_nuclei_broad")
    model.packaged_by = [
        Author(name="Package Contributor", affiliation="Packaging Lab")
    ]
    with ValidationContext(perform_io_checks=False):
        remote_root = HttpUrl("https://example.com/model")
        assert model.weights.onnx is not None
        model.weights.onnx.source = HttpUrl(f"{remote_root}/weights.onnx")
        model.inputs[0].sample_tensor = FileDescr(
            source=HttpUrl(f"{remote_root}/sample.png")
        )
        with ValidationContext(root=remote_root, perform_io_checks=False):
            model.documentation = FileDescr(source=io.RelativeFilePath(Path("docs.md")))
            model.covers[0] = FileDescr(source=io.RelativeFilePath(Path("cover.png")))

    push_to_hub(
        model,
        "thefynnbe",
        prep_only_no_upload=True,
        prep_dir=tmp_path,
        local_files_only=True,
    )

    package_dir = tmp_path / "package"
    packaged = load_model_description(
        package_dir, format_version="latest", perform_io_checks=False
    )
    assert packaged.weights.onnx is not None
    assert str(packaged.weights.onnx.source) == f"{remote_root}/weights.onnx"
    assert not (package_dir / "weights.onnx").exists()
    assert (package_dir / "test_input.npy").is_file()
    assert (tmp_path / "images" / "input_raw_sample.png").is_file()
    assert not (tmp_path / "images" / "cover.png").exists()
    readme = (tmp_path / "README.md").read_text(encoding="utf-8")
    assert f"]({remote_root}/docs.md)" in readme
    assert f"]({remote_root}/cover.png)" in readme
    shared_by = readme.split("- **Shared by:**", 1)[1].split("\n- ", 1)[0]
    assert f"\n    - {model.authors[0].name}" in shared_by
    assert shared_by.endswith(
        "\n    - Package Contributor (packaged this model for bioimageio compatibility), Packaging Lab"
    )


@pytest.mark.parametrize(
    "source,expected",
    [
        (
            "huggingface/thefynnbe/ambitious-sloth",
            "https://huggingface.co/thefynnbe/ambitious-sloth/resolve/main/package/bioimageio.yaml",
        ),
        (
            "huggingface/thefynnbe/ambitious-sloth/",
            "https://huggingface.co/thefynnbe/ambitious-sloth/resolve/main/package/bioimageio.yaml",
        ),
        (
            "huggingface/thefynnbe/ambitious-sloth/1.3",
            "https://huggingface.co/thefynnbe/ambitious-sloth/resolve/1.3/package/bioimageio.yaml",
        ),
        (
            "huggingface/thefynnbe/ambitious-sloth/draft",
            "https://huggingface.co/thefynnbe/ambitious-sloth/resolve/draft/package/bioimageio.yaml",
        ),
        (
            "huggingface/bioimage-io/curated/models/thefynnbe/ambitious-sloth",
            "https://huggingface.co/datasets/bioimage-io/curated/resolve/main/models/thefynnbe/ambitious-sloth/main/bioimageio.yaml",
        ),
        (
            "huggingface/bioimage-io/curated/models/thefynnbe/ambitious-sloth/",
            "https://huggingface.co/datasets/bioimage-io/curated/resolve/main/models/thefynnbe/ambitious-sloth/main/bioimageio.yaml",
        ),
        (
            "huggingface/bioimage-io/curated/models/thefynnbe/ambitious-sloth/1.3",
            "https://huggingface.co/datasets/bioimage-io/curated/resolve/main/models/thefynnbe/ambitious-sloth/1.3/bioimageio.yaml",
        ),
        ("huggingface/bioimage-io/curated/models/thefynnbe", None),
        (
            "huggingface/bioimage-io/curated/models/thefynnbe/ambitious-sloth/1.3/x",
            None,
        ),
        ("huggingface/thefynnbe", None),
        ("huggingface/thefynnbe//1.3", None),
        ("huggingface/thefynnbe/ambitious-sloth/1.3/x", None),
        ("https://huggingface.co/thefynnbe/ambitious-sloth", None),
    ],
)
def test_resolve_huggingface_source(source: str, expected: str | None):
    from bioimageio.spec._internal.io_utils import resolve_huggingface_source

    resolved = resolve_huggingface_source(source)
    assert (None if resolved is None else str(resolved)) == expected
