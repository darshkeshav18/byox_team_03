# Phase 7 Report — Slim Kotlin Android Companion App

**Git Tag:** `phase-7-done` (on `main`)  
**Scope Completed:** Replaced the fat Room/bank-parser Android app with a slim Kotlin capture & WebView companion integrated with FastAPI `/api/ingest` (`Authorization: Bearer <jwt>`), instant offline `QuickPeek` overlay, WorkManager retry + backend-driven `savings_warning` SMS/notification dispatch, and Gradle unit tests + debug APK build.

---

## 1. Architecture & Files Changed

### Removed vs. Original `Money_wise/android`
- Removed all 5 bank-specific parsers (`BankParsers.kt`).
- Removed Room persistence (`AppDatabase.kt`, `TransactionDao.kt`, `TransactionEntity.kt`), `TransactionRepository.kt`, and `kotlin-kapt` plugin/dependencies.
- Removed hardcoded deployment URLs from `MainActivity.kt` and removed `usesCleartextTraffic="true"` from release configuration.

### Added / Updated in `byox_team_03/android/`
- `android/build.gradle`, `android/settings.gradle`, `android/gradle.properties`, `android/gradle/wrapper/*` — Gradle `8.2` wrapper (`networkTimeout=60000`), AGP `8.2.0`, Kotlin `1.9.0`, `compileSdk 34`, `targetSdk 34`, `minSdk 26`, JVM `17`.
- `android/app/build.gradle` — Enabled `buildConfig = true`; exposed configurable `BuildConfig.DASHBOARD_URL` (default `"http://10.0.2.2:5173/"`, override via `-PMONEYWISE_DASHBOARD_URL` or env `MONEYWISE_DASHBOARD_URL`) and `BuildConfig.API_BASE_URL` (default `""`, override via `-PMONEYWISE_API_BASE_URL` or env `MONEYWISE_API_BASE_URL`); kept WorkManager `2.9.0`, Coroutines `1.7.3`, Material `1.11.0`; added `org.json:json:20240303` unit-test dependency.
- `android/app/src/main/AndroidManifest.xml` & `android/app/src/debug/AndroidManifest.xml` — Permissions (`INTERNET`, `SYSTEM_ALERT_WINDOW`, `RECEIVE_SMS`, `READ_SMS`, `SEND_SMS`, `POST_NOTIFICATIONS`) + services/receivers preserved; `android:usesCleartextTraffic="true"` restricted to `debug` builds only.
- `android/app/src/main/java/com/moneywise/notifications/QuickPeek.kt` — Single compact offline helper applying `autoSkipPatterns` (`interest`, `refund`, `reversal`, `cashback`), `nonTransactionPatterns` (OTP, promo, `failed`, `declined`), `trailingBalanceClauseRegex`, and extracting only amount & `"debit"`/`"credit"` direction for instant offline overlay firing.
- `android/app/src/main/java/com/moneywise/api/ApiClient.kt` — Thread-safe `SharedPreferences` (`MoneyWisePrefs` for `jwt_token`, `MoneyWiseQueuePrefs` for `pending_captures` + 25-entry bounded `recent_capture_payloads`), 5-second `shouldLaunchOverlayForCapture(...)` suppression, late overlay category attachment, and `/api/ingest` HTTPS/HTTP POST client parsing `savings_warning`.
- `android/app/src/main/java/com/moneywise/notifications/SmsReceiver.kt` — Capture-only SMS receiver requiring an active JWT; generates UUID `capture_id`, runs `QuickPeek.inspect(...)`, enqueues capture + `SyncWorker`, and opens `OverlayService` immediately on qualifying debits (online or offline).
- `android/app/src/main/java/com/moneywise/notifications/NotifListenerService.kt` — Capture-only notification listener for supported bank packages following the identical queue -> `SyncWorker` -> `OverlayService` pipeline.
- `android/app/src/main/java/com/moneywise/overlay/OverlayService.kt` & `res/layout/overlay_categorize.xml` — Instant `"₹<amount> spent"` floating overlay with `Need` / `Want` / `Savings` buttons and 5-second auto-dismiss (`Uncategorized` default on backend).
- `android/app/src/main/java/com/moneywise/sync/SyncWorker.kt` — Network-constrained WorkManager `CoroutineWorker` flushing queued captures to `/api/ingest`, dispatching backend-driven `savings_warning` SMS + system notification banners, and broadcasting `com.moneywise.ACTION_RELOAD_DASHBOARD` to refresh the WebView.
- `android/app/src/main/java/com/moneywise/MainActivity.kt` & `permissions/PermissionHelper.kt` — Preserved exact `AndroidBridge` JS interface signatures (`onLoginSuccess(token: String)`, `onLogout()`, `updateSavingsThreshold(income: Int, savingsTarget: Int, phoneNumber: String)`, `triggerSystemNotification(title: String, message: String)`), `DownloadManager` handler for `?dl_token=...` PDF/PPTX URLs, and runtime permission requests.
- `android/app/src/test/java/com/moneywise/notifications/QuickPeekFixtureTest.kt` — Verifies `QuickPeek.inspect` against all `18` `quickpeek` cases in `shared/fixtures/bank_parser_fixtures.json`.
- `.gitignore` — Added `*.keystore` and `*.jks` alongside existing Android build ignores (`android/.gradle/`, `android/build/`, `android/app/build/`, `android/local.properties`, `*.apk`).

---

## 2. Installed Toolchain (Machine Setup & Undo Guide)

- **JDK:** Eclipse Temurin OpenJDK `17.0.21.1+2` (`C:\Program Files\Eclipse Adoptium\jdk-17.0.21.10002-hotspot`) — installed via `winget install EclipseAdoptium.Temurin.17.JDK`
- **Android SDK (`C:\Users\Dell\AppData\Local\Android\Sdk`):**
  - `cmdline-tools\latest` (`commandlinetools-win-15859902_latest.zip`)
  - `build-tools\34.0.0`
  - `platforms\android-34`
  - `platform-tools` (`adb` `1.0.41`, version `37.0.3-16887417`)
- **User Environment Variables Set:** `JAVA_HOME`, `ANDROID_HOME`, and User `PATH` entries for `%JAVA_HOME%\bin`, `platform-tools`, and `cmdline-tools\latest\bin`. No `android/local.properties`, `.apk`, or keystores were committed to git.

---

## 3. Verification Results

- **Android Unit Tests + Debug APK (`.\gradlew.bat testDebugUnitTest assembleDebug --no-daemon --console=plain`):**
  - `BUILD SUCCESSFUL` (`40 actionable tasks: 40 executed`, exit code `0`).
  - `TEST-com.moneywise.notifications.QuickPeekFixtureTest.xml`: `tests="1" skipped="0" failures="0" errors="0"` (`matchesAllQuickPeekCasesInSharedFixtures`, checking `>= 18` shared fixture cases).
  - Generated unsigned debug APK: `android/app/build/outputs/apk/debug/app-debug.apk` (`6,156,188` bytes, git-ignored).
  - *Compiler note:* One benign Kotlin warning on deprecated `WebViewClient.shouldOverrideUrlLoading(WebView?, String?)` at `MainActivity.kt:48`.
- **Backend Tests (`pytest -q`):** `28 passed, 1 warning` in `14.70s` (existing Starlette `httpx` deprecation warning).
- **Frontend Tests & Build:**
  - `npm --prefix frontend test` (`vitest run`): `11 passed (11)`.
  - `npm --prefix frontend run build`: Built cleanly (`vite v5.4.21`; `dist/assets/index-C28VfeRe.css` `46.29 kB`, `dist/assets/index-Bd1DN_ey.js` `494.97 kB`).

---

## 4. Differences vs. Original App & Scope Note

1. **JWT Bridge vs. Legacy Username Token:** `onLoginSuccess(String)` keeps its exact method name and parameter type, storing the opaque JWT in `MoneyWisePrefs` (`jwt_token`) instead of a plaintext username; `ApiClient` authenticates `/api/ingest` requests with `Authorization: Bearer <jwt>`.
2. **Backend-Driven Savings Warning:** `SyncWorker` dispatches high-priority notification banners and SMS alerts from the backend `/api/ingest` `savings_warning` response rather than running duplicate local SQLite parser math.
3. **Device Hardware Checks Remaining:** Because no emulator image or physical device is attached here, live Android device behaviors (real bank SMS/notification broadcast timing, overlay rendering across OEM battery savers, offline Airplane-mode queue flush on reconnect, `DownloadManager` PDF/PPTX save on Android, and `adb install`) remain to be exercised manually on a physical phone.

*(Phase 8 Docker / Compose / CI remains excluded per plan.)*
