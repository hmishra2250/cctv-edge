"""Validate source references and shared scheme without the Xcode SDK."""
import json
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

root = Path(__file__).resolve().parents[1]
project = json.loads(subprocess.check_output([
    "plutil", "-convert", "json", "-o", "-", str(root / "CCTVEdge.xcodeproj/project.pbxproj")
]))
objects = project["objects"]
project_node = objects[project["rootObject"]]
assert project_node["isa"] == "PBXProject"
target_id, = project_node["targets"]
target = objects[target_id]
assert target["productType"] == "com.apple.product-type.application"
source_phases = [objects[key] for key in target["buildPhases"] if objects[key]["isa"] == "PBXSourcesBuildPhase"]
source_phase, = source_phases
source_paths = []
for key in source_phase["files"]:
    reference = objects[objects[key]["fileRef"]]
    path = root / "CCTVEdge" / reference["path"]
    assert path.is_file(), path
    source_paths.append(path.name)
assert set(source_paths) == {"CCTVEdgeApp.swift", "DashboardBrowser.swift", "OriginPolicy.swift"}
configs = objects[target["buildConfigurationList"]]["buildConfigurations"]
for key in configs:
    settings = objects[key]["buildSettings"]
    assert (root / settings["INFOPLIST_FILE"]).is_file()
    assert settings["TARGETED_DEVICE_FAMILY"] == "1"
scheme = ET.parse(root / "CCTVEdge.xcodeproj/xcshareddata/xcschemes/CCTVEdge.xcscheme")
for reference in scheme.iter("BuildableReference"):
    assert reference.attrib["BlueprintIdentifier"] == target_id
    assert reference.attrib["BuildableName"] == objects[target["productReference"]]["path"]
print("Xcode project source, target, configuration and shared scheme references passed")
