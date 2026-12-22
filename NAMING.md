# Naming

Two rules for every project:

| | Always |
| --- | --- |
| **Publisher, author or company name** | `Shilo` |
| **App ID** | `dev.shilogic.<app>` |

Example: GetContext is published by `Shilo`, and its ID is `dev.shilogic.getcontext`.

**ShiLogic is never the publisher or author.** It appears only inside app IDs, so they don't clash with anyone else's.

## Publisher, author or company name

- No exceptions. Write `Shilo` wherever a project asks who made it: publisher, author, company, manufacturer or copyright.
- Always fill it in. When it's missing, Tauri shows "shilogic" and Godot shows "Godot Engine".

## App ID

- Always three parts, with nothing after the app name.
- Lowercase letters and digits only. No hyphens: they don't work on Android.
- The only exception: a build I never release gets a fourth part, such as `dev.shilogic.getcontext.test`.
- Choose it before the first release. A changed ID is a new app to app stores, and saved data doesn't move by itself.
- It is the address `shilogic.dev` written backwards.

| Project | App ID goes in | Publisher or author goes in |
| --- | --- | --- |
| Tauri | `identifier` | `bundle.publisher` |
| Electron | `appId` in the electron-builder config | `author` in `package.json` |
| Capacitor | `appId` | `author` in `package.json` |
| Android | `applicationId` in `build.gradle` | The store account |
| iOS and macOS | Bundle identifier | The store account and copyright |
| Godot app | Bundle identifier and unique name in the export presets | Company name and copyright in the export presets |
| Godot add-on | None | `author` in `plugin.cfg` |
| Unity app | Bundle identifier in the player settings, with "Override Default Bundle Identifier" on | Company Name in the player settings |
| Unity package | `name` in `package.json` | `author` in `package.json` |

Websites, npm packages and code namespaces don't use the app ID.
