package com.mementos.mobile

import androidx.compose.runtime.Composable
import com.mementos.mobile.api.Session
import com.mementos.mobile.api.User
import io.ktor.client.engine.HttpClientEngine
import kotlinx.serialization.json.Json

internal val AppJson = Json {
    ignoreUnknownKeys = true
    explicitNulls = true
    encodeDefaults = true
    isLenient = true
}

expect fun httpClientEngine(): HttpClientEngine

/** Persisted session cache, used to keep the app usable while the network is down. */
internal fun KeyValueStore.readSessionUser(): User? {
    val raw = getString("session.user") ?: return null
    return runCatching { AppJson.decodeFromString<User>(raw) }.getOrNull()
}

internal fun KeyValueStore.writeSession(session: Session?) {
    if (session == null) {
        putString("session.user", null)
    } else {
        putString("session.user", AppJson.encodeToString(session.user))
    }
}

@Composable
internal fun NoopBackHandler(enabled: Boolean, onBack: () -> Unit) = Unit
