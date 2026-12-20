# Rollcall Android and iOS pilot

Use Flutter 3.50.3 and Dart 3.14.3. The application requires a trusted HTTPS origin with the API mounted at /api. Route this origin through the same Node server as the web portal and provide it without a trailing slash. Processing means the server has saved the scan. Keep the app open for receipt checks. Reopening safely retries the original signed ID. Provision an ordinary student or teacher in the web admin first. Demo password bypass is unavailable on mobile.

```sh
flutter pub get
flutter analyze
flutter test
flutter run --dart-define=API_ORIGIN=https://api.example.com
```

Teaching now shows current weekly classes in the university time zone. Faculty can tap Start attendance directly, return to an open register, display rotating codes and close attendance. Students see only their enrolled periods. The timetable refreshes during foreground use. University administrators use the web portal for manual decisions and policy administration. Students can scan, see recent history and retry queued evidence. Return online in the foreground to retry, then refresh history. Offline startup is limited to a previously registered student with a cached profile. Access expiry may require signing back in. Local time gates the offline UI only. Server time governs acceptance.

The secure storage plugin holds session credentials, cached profile and key material. SQLite contains an owner ID, random record ID and AES-GCM encrypted payload. P-256 signs the exact UTF-8 evidence. The Dart signing key is accessible in process memory. No hardware-backed signing or application attestation is claimed. Do not reuse a development install for another deployment.

Native signing, application identifiers, launcher artwork, iOS keychain configuration, permission prompts, background behavior and physical-device compatibility require validation before distribution. No binary was distributed. Recheck Android SDK, Gradle and iOS deployment targets against the locked plugin versions and test both release builds.

Select Student or Faculty at sign-in. Student history lists recent classes and semesters configured by the university. Faculty can leave the headcount blank to close on the full active roster. A saved session can still have pending reviews. The mobile app needs the API and database from the same release.
