# CCTV Edge for Android

A small native Android shell for the private CCTV Edge dashboard. Enter the server's HTTPS origin, then sign in through the existing dashboard. Live streams, events, playback and backfill use the same web interface and account. The client supports Android 8 and newer and needs a current Android System WebView.

Use Tailscale on the phone to reach a private deployment. The server must present a certificate trusted by Android. Configure private HTTPS, for example through Tailscale Serve, before connecting. A plain HTTP IP address will be rejected. Browser authentication is stored in the application's WebView cookie jar. Changing servers clears cookies and web storage. The app never asks for camera or NVR passwords.

The Server button returns to setup. Reload reconnects after a network interruption. Web navigation and resource requests are restricted to the configured HTTPS origin. File access, cleartext traffic, mixed content, third-party cookies and WebView permission requests are disabled. Media starts after a user gesture. The application does not implement background recording, push notifications, offline surveillance media or an Android detector.

## Build

The build uses Android SDK tools directly and has no downloaded library dependencies. On the test host the installed Android Studio JDK and SDK are sufficient.

```bash
./build.sh
```

Override `JAVA_HOME`, `ANDROID_SDK_ROOT`, `BUILD_TOOLS_VERSION` and `ANDROID_PLATFORM` when tools are installed elsewhere. Defaults use `/opt/android-studio/jbr`, `$HOME/Android/Sdk`, build tools `35.0.0`, and platform `android-34`.

The script first runs origin validation tests, then compiles, packages, aligns and signs `build/cctv-edge-development.apk`. The generated key is a development key with the standard development password and remains in the ignored build directory. Keep a separate private signing key for a distributed release. This build has version code 1 and is intended for local evaluation.

Install on an explicitly selected emulator with `adb -s emulator-5580 install -r build/cctv-edge-development.apk`. The package is `dev.cctvedge.android`. App store distribution and device media compatibility require separate release testing.
