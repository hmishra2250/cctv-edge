# Android evaluation on the test host

Verified on 20 December 2026 with Android SDK 35.0.0, Android Studio OpenJDK 21, and the existing API 35 emulator. The emulator used SwiftShader software rendering, 1 GB RAM, two cores and a read-only AVD. It was stopped after verification. The temporary HTTPS fixture was also stopped.

- Origin policy tests passed for normal HTTPS addresses, default port normalization, authenticated URLs, cross-origin requests, host suffix spoofing, cleartext, unsupported schemes, invalid ports and unexpected paths.
- Java compilation, DEX conversion, manifest packaging and zip alignment passed.
- APK signatures verified for v2 and v3. The development APK is approximately 17 KB and contains no external libraries.
- `adb install --no-incremental` returned `Success`.
- `am start -W` returned `Status: ok` for the installed app.
- UIAutomator confirmed that entering `http://edge.example` kept the setup screen open and showed the HTTPS validation message.
- Connecting to a temporary self-signed HTTPS fixture at the emulator host gateway displayed the certificate verification failure message. The request was cancelled, with no bypass offered.
- After force-stop and cold start, the app retained its configured server and displayed the same certificate failure. UIAutomator confirmed both the Server button and error text.

Ignored local artifacts are under `build/evidence/`. The APK is `build/cctv-edge-development.apk`. A second copy exists on the test host at `~/Dev/2026/edge-android-test/build/cctv-edge-development.apk`.

This verification covers packaging, launch, configuration persistence, origin validation and certificate rejection. A valid HTTPS camera dashboard was unavailable during this slice, so live sign-in, recorded media, H.264 playback, WebView fullscreen behavior and background/foreground recovery remain to be tested against the real deployment. No physical Android phone was used. The APK uses a generated development signing key and has not been submitted to an app store.
