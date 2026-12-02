# MeMenTos Mobile

Kotlin Multiplatform + Compose Multiplatform client for the MeMenTos photo album
server. One shared UI and API layer powers Android phones/tablets and the iOS
host app.

```
mobile/
  composeApp/          shared Compose UI + Ktor client + models
    src/commonMain/    screens, navigation, API, localisation
    src/androidMain/   MainActivity, camera, preferences
    src/iosMain/       UIViewController entry, Darwin HTTP engine
  iosApp/              SwiftUI host, XcodeGen project definition
```

## Android

Requirements: JDK 17, Android SDK 35, Android Studio or the command line tools.

```powershell
cd mobile
$env:JAVA_HOME = 'C:\path\to\jdk-17'
$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
.\gradlew.bat :composeApp:assembleDebug
```

The APK is written to
`composeApp/build/outputs/apk/debug/composeApp-debug.apk`. A release build is
available with `.\gradlew.bat :composeApp:assembleRelease`; it is unsigned until
you add a signing config.

Install it on a connected device or emulator:

```powershell
adb install -r composeApp\build\outputs\apk\debug\composeApp-debug.apk
```

The default server address is `http://10.0.2.2:8000` for the Android emulator
(the host machine). On a physical device use the LAN address of the API, for
example `http://192.168.1.20:8000`, or the public HTTPS address. Debug builds
allow cleartext HTTP for local development; release builds require HTTPS.

## iOS

The shared Compose UI is compiled into the `ComposeApp` framework. The iOS
host is a small SwiftUI wrapper.

iOS builds require macOS with Xcode 16 (or newer). Generate the Xcode project
with [XcodeGen](https://github.com/yonaskolb/XcodeGen):

```bash
brew install xcodegen
cd mobile/iosApp
xcodegen generate
open MeMenTos.xcodeproj
```

Select your development team in Signing & Capabilities, then run on a simulator
or device. The pre-build phase calls
`:composeApp:embedAndSignAppleFrameworkForXcode` automatically.

The iOS simulator reaches the API on the Mac at `http://127.0.0.1:8000`; a
physical device needs the Mac's LAN address or the public server URL.

## Features

- JWT sign-in against the existing `/api/auth/login` endpoint, with the server
  address configurable on the login screen.
- Album overview with covers and counts, category filters, search and sorting.
- Photo grid, full-screen swipe viewer with pinch/double-tap zoom, ratings,
  metadata editing and delete for editors.
- Upload from the gallery (up to 20 photos/videos), optional category, and
  camera capture on Android. Live Photo/video playback opens in the platform
  player.
- Face review for editors: unnamed faces, SFace suggestions with confidence,
  automatic confirmation of strong (70%+) unambiguous matches, confirm/dismiss
  for weaker suggestions, manual naming, person rename/delete for admins, and an
  album scan trigger.
- Notification inbox with unread state and mark-all-read.

## Verification status

The Android debug and release builds are verified, and the debug APK was
smoke-tested on an Android 11 (API 30) emulator against the local API: sign-in,
album/category browsing, thumbnails, viewer, metadata editing, camera upload,
face review, notifications and settings. Gallery picking opens the platform
document picker; the upload path itself is shared with camera capture.

The iOS host is a scaffold: it is committed with XcodeGen configuration and the
shared Kotlin framework entry point, but it has not been compiled or signed on
this Windows host. Run `xcodegen generate` and build on macOS before shipping.

## Push notifications

The inbox works today. True background push needs server-side FCM (Android) and
APNs (iOS) credentials plus a device-token registration endpoint; the current
backend only implements Web Push for the browser PWA. The Settings screen states
this explicitly instead of pretending a toggle works. This is the next backend
increment.

## API notes

- Base URL is the server root, including any sub-path (`https://host/photos`).
  The client appends `/api`.
- Media URLs carry the JWT as `?token=` because native image loaders cannot send
  an `Authorization` header for every thumbnail.
- Tokens and the server address are stored in `SharedPreferences` (Android) or
  `NSUserDefaults` (iOS).
