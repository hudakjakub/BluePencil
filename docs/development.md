# Development and releases

## Project structure

```text
bluepencil/        Application, icons, PDF, OCR, printing and updates
tests/             Automated tests
windows_print/     Windows system print component
requirements/      Application and build dependencies
scripts/           Launch, build and release verification scripts
docs/              Documentation
.github/workflows/ GitHub Actions
```

## Run from source

Install Python 3.14 and run the following from the project root:

```cmd
py -3.14 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements\runtime.txt
.venv\Scripts\python.exe -m bluepencil
```

You can also double-click `BluePencil.cmd` or run it from Command Prompt.

## Verification

```cmd
.venv\Scripts\python.exe -m unittest discover -v
```

Set `RUN_WINDOWS_OCR=1` to run the integration test against the installed Windows OCR languages. Set `BLUE_PENCIL_TEST_OFFICE=1` on a PC with PowerPoint or LibreOffice to test a generated PPTX through the desktop renderer. UI tests run without displaying windows.

## Builds and releases

`VERSION` in `bluepencil/app_info.py` is the source of truth for the version number, in `MAJOR.MINOR.PATCH` format. Work on `main` in the private development repository. The public BluePencil repository contains published source versions and existing portable releases. Temporary files, virtual environments, builds and personal documents are excluded from Git.

GitHub Actions runs Windows tests on pull requests and public `main` code pushes. For direct pushes to private `main`, run the tests locally. To build a portable EXE on demand, run **CI / CD** manually. A `vMAJOR.MINOR.PATCH` tag runs tests, verifies the portable app and its in-place updater, and publishes `BluePencil-windows-x64.exe` as the release's sole uploaded asset. The tag must match `VERSION` exactly. Temporary EXE and MSIX artifacts expire after one day. Published release downloads remain available.

To publish a release, update `bluepencil/app_info.py` and `docs/CHANGELOG.md`, test the change, merge it into `main`, then create a tag:

```cmd
git tag v0.2.0
git push origin v0.2.0
```

A local Windows build requires Python 3.14 x64 and the .NET 10 SDK.

```cmd
.venv\Scripts\python.exe -m pip install -r requirements\runtime.txt -r requirements\build.txt
.venv\Scripts\python.exe scripts\build_windows.py
```

The output is written to `release/`. To check packaged resources, Qt, the PDF engine and OCR, run `BluePencil.exe --smoke-test --output smoke.json`.

## Microsoft Store package

Register and reserve the application name in [Microsoft Partner Center](https://storedeveloper.microsoft.com/). Copy the three identity values from **Product management → Product identity**. To build the unsigned Store package from the project root:

```powershell
python -m scripts.build_store --name "<Package/Identity/Name>" --publisher "<Package/Identity/Publisher>" --publisher-display-name "<PublisherDisplayName>"
```

The Windows SDK's MakeAppx tool is required. Set `MAKEAPPX` to its full path if it is not discovered automatically. The package is written to `build/store/BluePencil-x64.msix`. The Store applies the production signature after certification. The Store package version adds one to the app's major version and has a zero revision, so the first package for app 0.1.22 is 1.1.22.0.

Alternatively, run the **Microsoft Store** workflow from GitHub Actions with the same identity values and download the resulting package artifact.

Before submitting a Store version, preserve its exact source in a Git tag named `store-vMAJOR.MINOR.PATCH` and push the tag to the public repository. The Store edition's About dialog links to that tag for its source and license. Publish the exact complete corresponding source of each distributed version and keep those tags accessible.

Development builds may remain private. The public repository continues to host portable downloads and source for existing versions. Use the private remote for regular development and update the public release-source repository when releasing:

```cmd
git push origin main
git log --oneline public/main..HEAD
git diff --stat public/main HEAD
git tag store-v0.1.30
git push public store-v0.1.30
```

Store installations receive updates through Microsoft Store. The standalone EXE retains its GitHub update behavior.
