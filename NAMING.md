# Naming

How I name my apps, so every project does it the same way.

**App ID:** `dev.shilogic.<app>`, for example `dev.shilogic.getcontext`.

- Always three parts, with nothing after the app name. Lowercase letters and digits only, no hyphens: they don't work on Android.
- It is the address `shilogic.dev` written backwards. ShiLogic is the name I publish apps under: Shilo + logic.
- Only a build you don't release gets a fourth part: `dev.shilogic.getcontext.test`.
- Choose the ID before the first release. A changed ID is a new app to app stores, and saved data doesn't move by itself.

**Where it goes**

| Project | Setting |
| --- | --- |
| Tauri | `identifier` in `tauri.conf.json` |
| Capacitor | `appId` in `capacitor.config` |
| Electron | `appId` in the electron-builder config |
| Android | `applicationId` in `build.gradle` |
| iOS and macOS | Bundle identifier |
| Godot | Bundle identifier and unique name in the export presets |
| Unity | Application identifier, or `name` in a package's `package.json` |

Websites, npm packages and code namespaces don't use it.
