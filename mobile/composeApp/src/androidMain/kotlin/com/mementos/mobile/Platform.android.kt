package com.mementos.mobile

import android.content.Context
import android.net.Uri
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.platform.LocalContext
import androidx.core.content.FileProvider
import com.mementos.mobile.api.UploadItem
import io.ktor.client.engine.HttpClientEngine
import io.ktor.client.engine.okhttp.OkHttp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File

actual class KeyValueStore actual constructor() {
    private val prefs = MeMenTosApplication.instance
        .getSharedPreferences("mementos.mobile", Context.MODE_PRIVATE)

    actual fun getString(key: String): String? = prefs.getString(key, null)

    actual fun putString(key: String, value: String?) {
        prefs.edit().apply {
            if (value == null) remove(key) else putString(key, value)
        }.apply()
    }
}

actual fun defaultServerUrl(): String = "http://10.0.2.2:8000"

actual fun platformName(): String = "Android ${android.os.Build.VERSION.RELEASE}"

actual fun systemIsDutch(): Boolean = java.util.Locale.getDefault().language.equals("nl", ignoreCase = true)

actual fun openExternalUrl(url: String) {
    runCatching {
        val intent = android.content.Intent(android.content.Intent.ACTION_VIEW, Uri.parse(url))
        intent.addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK)
        MeMenTosApplication.instance.startActivity(intent)
    }
}

@Composable
actual fun rememberCameraLauncher(onPhoto: (UploadItem) -> Unit): CameraLauncher {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var pendingUri by remember { mutableStateOf<Uri?>(null) }

    val launcher = rememberLauncherForActivityResult(ActivityResultContracts.TakePicture()) { success ->
        val uri = pendingUri
        if (success && uri != null) {
            scope.launch {
                val bytes = withContext(Dispatchers.IO) {
                    runCatching { context.contentResolver.openInputStream(uri)?.use { it.readBytes() } }.getOrNull()
                }
                if (bytes != null) {
                    onPhoto(UploadItem("foto-${System.currentTimeMillis()}.jpg", bytes))
                }
            }
        }
    }

    return remember {
        CameraLauncher(supported = true) {
            val file = File(context.cacheDir, "camera/foto-${System.currentTimeMillis()}.jpg")
            file.parentFile?.mkdirs()
            val uri = FileProvider.getUriForFile(context, "${context.packageName}.fileprovider", file)
            pendingUri = uri
            launcher.launch(uri)
        }
    }
}

actual fun httpClientEngine(): HttpClientEngine = OkHttp.create()

@Composable
actual fun PlatformBackHandler(enabled: Boolean, onBack: () -> Unit) {
    BackHandler(enabled = enabled, onBack = onBack)
}
