# Wait For Response for Android Appium Chrome and debuggable WebViews

A mobile checkout can display a success banner for both an accepted order and a rejected order. An Optics suite running over Appium can tap the web control and check its banner, then `Wait For Response` returns `E0105` for the checkout API call.

Support the existing keyword in Android Chrome and debuggable WebViews when the Appium server exposes ChromeDriver network capture. Use the existing method and status filters, body limits, JSONPath checks and diagnostic masking. Requests started before the action should stay stale even when they finish after the tap. Each wait should use the foreground target of its own session.

The Playwright work shipped in [#883](https://github.com/mozarkai/optics-framework/pull/883). The Selenium work is in [#1709](https://github.com/mozarkai/optics-framework/pull/1709), and [#631](https://github.com/mozarkai/optics-framework/pull/631) made Appium web locators work through native input. [#686](https://github.com/mozarkai/optics-framework/issues/686) is the closed original browser request. [Network roadmap](https://optics-framework.org/docs/contribute/roadmap#network).
