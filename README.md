# Android checkout response evidence

The images in `screens/` come from the **Capture Screenshot** step on each run. The Pixel 8 images were captured through BrowserStack Appium sessions on Android 14. The accepted and rejected screenshots both show “Order placed successfully”.

- [Fixture server events](fixture-server.jsonl) contain the original request and response records. The token printed by the fixture is synthetic.
- [Optics verdicts](keyword-verdicts.json) show the **Wait For Response** step from each run. [JUnit reports](junit/) contain the original Optics output.
- [Transport evidence](transport/) contains selected CDP event fields, response body reads, actual platform versions, and Appium session deletion replies. Each trace records the page target, context before and after the native tap, and the same request ID at start and completion.
- [Reproduce the fixture](https://github.com/darved2305/optics-framework/tree/260bea30/tests/integration/android_checkout_fixture) with Appium and a device or emulator.
- [Android-specific issue draft](ISSUE.md).

The baseline runs used upstream `3723a7ca`. The accepted, rejected, stale, and empty-body runs exercised the same Appium transport code as `260bea30`. The four-second delayed run used `260bea30` after rebase.

The local BiDi probe on ChromeDriver 113 created an Appium WebSocket URL and switched to `CHROMIUM`. Its next ChromeDriver window query stalled until the test stopped the owned driver. BrowserStack's Appium session returned no `webSocketUrl` for the forwarding probe. Appium documents the forwarded connection's context-switch lifetime. The performance-log traces show request delivery across the native tap with the supported HTTP endpoints. [Appium UiAutomator2 capabilities](https://appium.github.io/appium-uiautomator2-driver/latest/reference/capabilities/#chromedriverforwardbidi).
