# iOS release (TestFlight, App Store)

How a build gets from `main` to iPhones. On every push to `main` that
touches `app/`, CI builds a signed app on a macOS runner and uploads it to
App Store Connect, where it shows up in TestFlight. No Mac is needed.

- Name: Mein Impact
- Bundle ID: `de.meinimpact.app`, SKU `meinimpact`
- iPhone only, portrait only, iOS 15 or newer
- Version: major and minor from `app/pubspec.yaml`, then the CI run number
  (e.g. `0.1.97`). For a bigger step, raise it there and in `app/VERSION`; the rest
  counts up by itself, shared with Android
- Build number: the CI run number, shared with Android
- API: `https://meinimpact-api.fly.dev/`
- Notifications: the same as on Android, all planned on the phone, no
  push. iOS runs the background check only when it wants (a few times a
  day at most, never after the app was swiped away), so news and results
  can come hours later than on Android; flame, Monday and deadline
  reminders are scheduled ahead and come on time. iOS has one switch for
  all of them, no channels.
- Dictation: Apple's speech recognition, on the device where the iPhone
  can, otherwise through Apple's servers

Everything below happens once. Keep all files from it **outside the
repository** (e.g. `C:\Users\PCUser\keys\ios`) and in your password manager.

## 1. Team ID

`V6F2ZR773J`, set in `app/ios/ExportOptions.plist` and the Xcode project.
It is not secret.

## 2. Distribution certificate

Create a private key and a signing request in Git Bash:

```bash
cd /c/Users/PCUser/keys/ios
openssl req -new -newkey rsa:2048 -nodes -keyout dist.key -out dist.csr \
  -subj "/CN=Mein Impact/C=DE"
```

developer.apple.com > **Certificates > +** > **Apple Distribution** >
upload `dist.csr` > download `distribution.cer`. Then bundle key and
certificate into one file. `-legacy` is needed because
macOS can't read OpenSSL 3's default:

```bash
openssl x509 -inform DER -in distribution.cer -out dist.pem
openssl pkcs12 -export -legacy -inkey dist.key -in dist.pem -out dist.p12
```

It asks for a password; that is `IOS_DIST_CERT_PASSWORD` below. If Git
Bash hangs at the prompt, run the command again with `winpty` in front. The
certificate is valid for a year; then repeat steps 2, 3 and 5.

## 3. Provisioning profile

developer.apple.com > **Profiles > +** > **App Store Connect** > App ID
`de.meinimpact.app` > the certificate from step 2 > name it exactly
**`MeinImpact App Store`** (the build looks for that name) > download.

## 4. App Store Connect API key

appstoreconnect.apple.com > **Users and Access > Integrations > App Store
Connect API > Team Keys > +**: name `github-ci`, access **App Manager**.
Note the **Key ID** and the **Issuer ID** shown above the list, and download
the `.p8` file. Apple offers the download only once.

## 5. Give CI the secrets

Turn the binary files into text (PowerShell):

```powershell
[Convert]::ToBase64String([IO.File]::ReadAllBytes("C:\Users\PCUser\keys\ios\dist.p12")) | Set-Clipboard
[Convert]::ToBase64String([IO.File]::ReadAllBytes("C:\Users\PCUser\keys\ios\MeinImpact_App_Store.mobileprovision")) | Set-Clipboard
```

GitHub: **Settings > Secrets and variables > Actions > New repository
secret**:

| Secret | Value |
|---|---|
| `IOS_DIST_CERT_P12_BASE64` | `dist.p12` as base64 |
| `IOS_DIST_CERT_PASSWORD` | the password from step 2 |
| `IOS_PROVISION_PROFILE_BASE64` | the `.mobileprovision` as base64 |
| `APP_STORE_CONNECT_KEY_ID` | Key ID from step 4 |
| `APP_STORE_CONNECT_ISSUER_ID` | Issuer ID from step 4 |
| `APP_STORE_CONNECT_KEY_P8` | the whole text of the `.p8` file |

Until they exist, the "Build iOS release" job only builds without signing
and leaves a warning; nothing reaches TestFlight.

## 6. TestFlight

To upload without going through `main`: GitHub **Actions > App > Run
workflow**, pick the branch. That runs the tests and sends an iOS build of
that branch to TestFlight (Android is not touched).

After the first upload, the build appears under **TestFlight** in App Store
Connect after a few minutes of processing.

- **Internal testers** (up to 100): people added under Users and Access.
  They get every build right away, no review.
- **External testers** (up to 10,000): create a group, add the build, fill
  in the test information (what to test, feedback email, privacy policy
  URL, contact for the reviewer). The first build of a version goes through
  a short Beta App Review; since every release has its own version, that is
  every release. Then switch on the **public link** and send it
  to the testers; they install the TestFlight app and open the link.

Export compliance is answered in the app itself
(`ITSAppUsesNonExemptEncryption = false`: only HTTPS), so Apple doesn't ask
per build.

## 7. Before the App Store (later)

- **App Privacy**: what the app collects (installation id, feedback
  pseudonym, anonymous tracked mark), matching the privacy policy
- Age rating questionnaire, category, description, keywords, support URL
- Screenshots for the 6.9" iPhone (1320 × 2868); no iPad, since the app is
  iPhone only
- The icon is `app/assets/branding/app-store-1024.png` (also in the app)

## 8. Check on an iPhone

What CI can't test, once per new TestFlight build that touches it:

- Notifications: "Ja, gerne" after the first action brings up iOS's
  question; a star brings it up too if it never came. Saying no, then
  "Einschalten" opens the app's page in Settings.
- A notification tapped with the app closed opens the right card.
- Dictation: the first tap asks for the microphone and for speech
  recognition; German text appears while speaking and stops on a pause.
- Letter: Apple Mail opens with the text; without a mail account the app
  says so.
