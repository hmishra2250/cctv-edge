#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p build
swiftc -parse CCTVEdge/*.swift
swiftc CCTVEdge/OriginPolicy.swift Tests/OriginPolicyTests.swift -o build/origin-policy-tests
./build/origin-policy-tests
plutil -lint CCTVEdge/Info.plist CCTVEdge.xcodeproj/project.pbxproj
python3 Tests/project_structure.py
