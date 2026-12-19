# CCTV Edge for iPhone

A SwiftUI companion for the private CCTV Edge dashboard, targeting iOS 16 and newer. Enter your server's HTTPS origin, then sign in with your existing dashboard account. Live cameras, recordings, event evidence and backfill use the server's web interface inside WKWebView.

The Server button changes the dashboard address. Changing servers clears the previous WebKit cookies and website storage before connecting. Reload retries a failed connection. Media playback requires a user gesture and supports inline video. Keep Tailscale connected on the iPhone when accessing a private server away from its LAN.

The address validator accepts HTTPS origins without a path, credentials, query or fragment. Navigation is restricted to that origin. New browser windows and camera or microphone capture permissions are denied. Transport security uses the operating system's default certificate validation. The app has no native JavaScript bridge or custom certificate exceptions. Dashboard resource requests are managed by WebKit and the dashboard's own content security policy. The navigation policy does not implement a network firewall for scripts or WebSockets.

The server needs a certificate trusted by iOS. A self-signed certificate or HTTP address will not connect through this app. Camera and NVR passwords stay in the server's configuration. WebKit stores the dashboard session using its normal persistent website data store. The client does not implement push notifications, background recording, offline evidence storage or on-device detection.

## Project

Open `CCTVEdge.xcodeproj` in full Xcode, select the shared `CCTVEdge` scheme, and choose an iPhone simulator. The project has no external package dependencies. Simulator builds can run without a development team.

```bash
xcodebuild -project CCTVEdge.xcodeproj -scheme CCTVEdge \
  -configuration Debug -sdk iphonesimulator \
  -destination 'generic/platform=iOS Simulator' \
  -derivedDataPath build/DerivedData CODE_SIGNING_ALLOWED=NO build
```

Physical iPhone installation requires an Apple development team and provisioning through Xcode. The bundle identifier is `dev.cctvedge.ios`, version 0.1.0. Configure signing for the intended account before installing. App Store distribution also requires release artwork, distribution signing and review.

## Verification on this Mac

`./verify.sh` parses every Swift source file, compiles and executes the Foundation URL policy tests, validates the Info.plist and project property list, and checks that the Xcode source, target, build configuration and shared scheme references resolve.

The verification passed with Swift 6.3.3 on this Mac on 20 December 2026. URL tests cover default and custom HTTPS ports, normal API paths, cleartext, credentials, host suffix spoofing, cross-origin destinations, fragments, queries, unsupported schemes, malformed addresses and invalid ports.

This Mac has Command Line Tools only. Full Xcode, the iOS SDK and `simctl` are unavailable, so SwiftUI/UIKit/WebKit semantic compilation, simulator launch, real iPhone installation, sign-in and live/recorded video playback remain unverified. Source parsing and project validation do not establish a successful iOS build. The checked-in project is ready for the documented full-Xcode build step once that tooling is available.
