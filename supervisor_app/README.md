# WORKZONE Supervisor App

Flutter app for supervisors: assigned work, daily condition reports,
attendance with photo capture, and notifications.

## Configuration

The Supabase project URL and anon key are **not stored in source**. They are
passed at build/run time with `--dart-define` and must match the Admin
website's `.env` (`SUPABASE_URL` / `SUPABASE_ANON_KEY`).

Configuration is centralised in **`lib/config/supabase_config.dart`**:

```dart
const String supabaseUrl = String.fromEnvironment('SUPABASE_URL');
const String supabaseAnonKey = String.fromEnvironment('SUPABASE_ANON_KEY');
```

> The argument to `String.fromEnvironment()` must be the variable **NAME**
> (`SUPABASE_URL`), never the value. Passing the value makes Dart look for a
> variable literally named `https://...`, which never exists - that is exactly
> what caused the original *"WORKZONE setup error: Supabase URL is missing"*.

`main.dart` initialises Supabase exactly once, before `runApp`:

```dart
WidgetsFlutterBinding.ensureInitialized();
await Supabase.initialize(
  url: SupabaseConfig.url,
  publishableKey: SupabaseConfig.anonKey,
);
runApp(const WorkzoneSupervisorApp());
```

No `.env` file is read by the Flutter app, and no validation is bypassed.

### Build the Android APK (recommended)

```powershell
.\build_supervisor.ps1
```

The script resolves the credentials (parameter -> environment variable ->
`workzone_local.env`), then runs `flutter clean`, `flutter pub get`,
`flutter analyze`, `flutter build apk --release`, **verifies that both
dart-defines actually reached the compiled binary**, and stages the APK as
`apk\workzone-supervisor-<timestamp>.apk` together with `apk\BUILD_INFO.txt`.
Old APKs in `apk\` are deleted first, so a stale binary can never be mistaken
for the latest build.

```powershell
# credentials can be supplied explicitly
.\build_supervisor.ps1 -SupabaseUrl "https://YOUR-PROJECT-REF.supabase.co" -SupabaseAnonKey "eyJ..."
```

Or use the CMD wrappers, which behave the same way:

```cmd
copy workzone_local.env.example workzone_local.env   :: fill in real values
run_supervisor.bat      :: debug run
build_supervisor.bat    :: release APK build
```

Or pass the values directly (CMD uses `^`, PowerShell uses `` ` ``):

```cmd
flutter build apk --release ^
  --dart-define=SUPABASE_URL=https://YOUR-PROJECT-REF.supabase.co ^
  --dart-define=SUPABASE_ANON_KEY=YOUR_SUPABASE_ANON_PUBLIC_KEY
```

> On Android/iOS the `--dart-define` values are **baked into the APK/IPA at
> build time**. If the app shows "Supabase URL is missing" on a device, the
> installed binary was built without the defines - rebuild and reinstall.

### Identifying the installed build

Open **Settings -> Supabase Connection** inside the app. It shows the project
reference, the masked API key and the build stamp, so you can confirm the
installed APK is the one you just built.

### Error handling

The app shows a clear setup screen (instead of crashing) when configuration is
missing or invalid:

| Situation | Message |
|-----------|---------|
| No `--dart-define=SUPABASE_URL` | `Supabase URL is missing` |
| No `--dart-define=SUPABASE_ANON_KEY` | `Supabase anonymous/public key is missing` |
| URL is not a Supabase project URL | `Invalid Supabase URL "..."` |
| `Supabase.initialize` threw | `Supabase initialization failed` |

The API key is always masked on screen and never printed in an error message.

> Never put the `service_role` key in this app - the anon key + Row Level
> Security is all the mobile client needs.

## Database prerequisite

`supabase/fix_is_admin.sql` repairs two database defects that block the
Admin Website <-> Supervisor App sync. Run it once in the Supabase SQL Editor
(non-destructive: it only replaces function definitions).

## Getting Started

- [Flutter documentation](https://docs.flutter.dev)
- [supabase_flutter package](https://pub.dev/packages/supabase_flutter)
