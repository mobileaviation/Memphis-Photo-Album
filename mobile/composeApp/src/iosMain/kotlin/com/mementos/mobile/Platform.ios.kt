package com.mementos.mobile

import androidx.compose.runtime.Composable
import androidx.compose.ui.window.ComposeUIViewController
import io.ktor.client.engine.HttpClientEngine
import io.ktor.client.engine.darwin.Darwin
import platform.Foundation.NSLocale
import platform.Foundation.NSURL
import platform.Foundation.NSUserDefaults
import platform.UIKit.UIApplication
import platform.UIKit.UIDevice

actual class KeyValueStore actual constructor() {
    private val defaults = NSUserDefaults.standardUserDefaults

    actual fun getString(key: String): String? = defaults.stringForKey(key)

    actual fun putString(key: String, value: String?) {
        if (value == null) defaults.removeObjectForKey(key) else defaults.setObject(value, key)
    }
}

actual fun defaultServerUrl(): String = "http://127.0.0.1:8000"

actual fun platformName(): String = "${UIDevice.currentDevice.systemName} ${UIDevice.currentDevice.systemVersion}"

actual fun systemIsDutch(): Boolean =
    NSLocale.preferredLanguages.firstOrNull()?.toString()?.startsWith("nl") == true

actual fun openExternalUrl(url: String) {
    NSURL.URLWithString(url)?.let { UIApplication.sharedApplication.openURL(it) }
}

@Composable
actual fun rememberCameraLauncher(onPhoto: (com.mementos.mobile.api.UploadItem) -> Unit): CameraLauncher =
    CameraLauncher(supported = false) {}

actual fun httpClientEngine(): HttpClientEngine = Darwin.create()

@Composable
actual fun PlatformBackHandler(enabled: Boolean, onBack: () -> Unit) = Unit
