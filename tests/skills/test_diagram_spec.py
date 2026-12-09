"""Shared diagram geometry and browser-free renderer regression tests."""

import importlib.util
import json
from pathlib import Path
import struct
import subprocess
import sys
from unittest.mock import Mock
import xml.etree.ElementTree as ET

import pytest

SKILL = (
    Path(__file__).resolve().parents[2]
    / "src/personal_os_setup/config/chezmoi/dot_claude/skills/html-output"
)


def load(name):
    """Import the repository skill, without relying on a deployed copy."""
    spec = importlib.util.spec_from_file_location(
        "spec_test_" + name, SKILL / "scripts" / (name + ".py")
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def model(monkeypatch):
    """Isolate the renderer from browsers and optional native tools."""
    monkeypatch.syspath_prepend(str(SKILL / "scripts"))
    module = load("diagram_spec")
    monkeypatch.setitem(sys.modules, "diagram_spec", module)
    return module


@pytest.fixture
def diagram(tmp_path):
    """Start from the exact distributed sample rather than a parallel test schema."""
    data = json.loads((SKILL / "assets/diagram-template/diagram.json").read_text(encoding="utf-8"))
    (tmp_path / "diagram.json").write_text(json.dumps(data), encoding="utf-8")
    return tmp_path, data


def save(diagram):
    """Persist a changed test model."""
    root, data = diagram
    (root / "diagram.json").write_text(json.dumps(data), encoding="utf-8")


def test_html_embeds_identical_svg(model, diagram):
    """Both presentation artifacts must use the same rendered geometry."""
    root, data = diagram
    data["title"] = "Client < Gateway & data"
    save(diagram)
    model.build(root)
    image = (root / "diagram.svg").read_text(encoding="utf-8").strip()
    page = (root / "index.html").read_text(encoding="utf-8")
    assert image in page
    tree = ET.fromstring(image)
    assert tree.attrib["viewBox"] == "0 0 1500 600"
    assert tree.find("{http://www.w3.org/2000/svg}title").text == data["title"]


@pytest.mark.parametrize(
    "defect",
    ["overlap", "crossing", "nonfinite"],
)
def test_invalid_geometry_is_rejected(model, diagram, defect):
    """Reject malformed geometry before invoking any rendering process."""
    root, data = diagram
    if defect == "unknown":
        data["unexpected"] = True
    elif defect == "overlap":
        data["nodes"][1]["x"] = 100
    elif defect == "outside":
        data["nodes"][0]["x"] = -1
    elif defect == "diagonal":
        data["edges"][0]["points"][0][1] += 1
    elif defect == "endpoint":
        data["edges"][0]["points"][0][0] -= 5
    elif defect == "crossing":
        data["edges"][2]["points"] = [[280, 315], [790, 315]]
    elif defect == "nonfinite":
        data["width"] = float("nan")
    elif defect == "fractional":
        data["width"] = 1500.5
    else:
        data["edges"][1]["badge"]["text"] = "1"
    save(diagram)
    with pytest.raises(SystemExit):
        model.load(root)


@pytest.mark.parametrize(
    "contents",
    [
        '<svg xmlns="http://www.w3.org/2000/svg"><script>bad()</script></svg>',
        '<svg xmlns="http://www.w3.org/2000/svg"><use href="https://example.invalid/icon.svg"/></svg>',
        '<svg xmlns="http://www.w3.org/2000/svg"><path style="fill:url(https://example.invalid/a)"/></svg>',
    ],
)
def test_external_or_active_logo_is_rejected(model, diagram, contents):
    """Offline rendering must not turn a logo into network access or active content."""
    root, data = diagram
    (root / "icon.svg").write_text(contents, encoding="utf-8")
    data["nodes"][0]["icon"] = "icon.svg"
    save(diagram)
    with pytest.raises(SystemExit):
        model.build(root)


def test_real_logo_geometry_and_local_ids_are_preserved(model, diagram):
    """Embed supplied paths and rename internal IDs to prevent collisions between logos."""
    root, data = diagram
    source = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><defs><linearGradient id="g"><stop offset="0" stop-color="red"/></linearGradient></defs><path d="M0 0L24 0L12 24Z" fill="url(#g)"/></svg>'
    (root / "icon.svg").write_text(source, encoding="utf-8")
    data["nodes"][0]["icon"] = "icon.svg"
    data["nodes"][1]["icon"] = "icon.svg"
    save(diagram)
    model.build(root)
    tree = ET.parse(root / "diagram.svg")
    paths = tree.findall(".//{http://www.w3.org/2000/svg}path")
    assert [p.attrib["d"] for p in paths] == ["M0 0L24 0L12 24Z"] * 2
    assert {p.attrib["fill"] for p in paths} == {"url(#icon-1-g)", "url(#icon-2-g)"}


def fake_png(path, width, height):
    """Supply the PNG header contract; real converter QA is a separate smoke render."""
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", width, height)
    )


def test_browser_free_render_verifies_then_renders(model, diagram, monkeypatch):
    """A selected graphics tool must produce a probe before the real diagram."""
    root, data = diagram
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        assert kwargs["timeout"] == 60
        width, height = int(command[2]), int(command[4])
        fake_png(Path(command[-1]), width, height)
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(model.subprocess, "run", run)
    output = root / "out.png"
    model.render(root, output, "resvg", "/fake/resvg", 2)
    assert len(calls) == 2
    assert calls[0][-2].endswith("probe.svg")
    assert calls[1][-2].endswith("diagram.svg")
    assert model.png_size(output) == (3000, 1200)


@pytest.mark.parametrize("failure", ["exit", "wrong-size"])
def test_failed_converter_probe_stops_and_preserves_output(model, diagram, monkeypatch, failure):
    """Do not retry tools or overwrite an existing output after a failed verification."""
    root, data = diagram
    output = root / "out.png"
    output.write_bytes(b"old")

    def run(command, **kwargs):
        if failure == "wrong-size":
            fake_png(Path(command[-1]), 1, 1)
        return subprocess.CompletedProcess(command, 1 if failure == "exit" else 0, "", "failure")

    process = Mock(side_effect=run)
    monkeypatch.setattr(model.subprocess, "run", process)
    with pytest.raises(SystemExit):
        model.render(root, output, "resvg", "/fake/resvg", 2)
    assert process.call_count == 1
    assert output.read_bytes() == b"old"
