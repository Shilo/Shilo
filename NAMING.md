# Naming

Two rules for every project, with no exceptions:

| | Always |
| --- | --- |
| **Publisher, author or company name** | `Shilo` |
| **App ID** | `dev.shilogic.<app>` |

Example: GetContext is published by `Shilo`, and its ID is `dev.shilogic.getcontext`.

**ShiLogic is never the publisher or author.** It appears only inside app IDs, so they don't clash with anyone else's.

## Publisher, author or company name

- Write `Shilo`, my real name, wherever a project asks who made it: publisher, author, company, manufacturer or copyright.
- Always fill it in. Tauri, for example, takes it from the app ID when it's missing and would show "shilogic".

## App ID

- Always three parts, with nothing after the app name.
- Lowercase letters and digits only. No hyphens: they don't work on Android.
- Only a build I don't release gets a fourth part: `dev.shilogic.getcontext.test`.
- Choose it before the first release. A changed ID is a new app to app stores, and saved data doesn't move by itself.
- It is the address `shilogic.dev` written backwards.

| Project | App ID goes in | Publisher or author goes in |
| --- | --- | --- |
| Tauri | `identifier` | `bundle.publisher` |
| Electron | `appId` in the electron-builder config | `author` in `package.json` |
| Capacitor | `appId` | `author` in `package.json` |
| Android | `applicationId` in `build.gradle` | The store account |
| iOS and macOS | Bundle identifier | The store account and copyright |
| Godot app | Bundle identifier and unique name in the export presets | Company name in the export presets |
| Godot add-on | None | `author` in `plugin.cfg` |
| Unity app | Application identifier | Company Name in the player settings |
| Unity package | `name` in `package.json` | `author` in `package.json` |

Websites, npm packages and code namespaces don't use the app ID.
