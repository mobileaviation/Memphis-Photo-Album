package com.mementos.mobile

import androidx.compose.runtime.Composable

/** Platform pieces the shared app needs. */
expect class KeyValueStore() {
    fun getString(key: String): String?
    fun putString(key: String, value: String?)
}

expect fun defaultServerUrl(): String

expect fun platformName(): String

expect fun systemIsDutch(): Boolean

expect fun openExternalUrl(url: String)

class CameraLauncher(val supported: Boolean, private val launchBlock: () -> Unit) {
    fun launch() = launchBlock()
}

@Composable
expect fun rememberCameraLauncher(onPhoto: (com.mementos.mobile.api.UploadItem) -> Unit): CameraLauncher

@Composable
expect fun PlatformBackHandler(enabled: Boolean, onBack: () -> Unit)
