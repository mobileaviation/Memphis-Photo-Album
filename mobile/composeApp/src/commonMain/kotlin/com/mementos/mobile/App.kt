package com.mementos.mobile

import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import coil3.ImageLoader
import coil3.compose.setSingletonImageLoaderFactory
import coil3.network.ktor3.KtorNetworkFetcherFactory
import coil3.request.crossfade
import com.mementos.mobile.api.ApiClient
import com.mementos.mobile.api.Session
import com.mementos.mobile.ui.L
import com.mementos.mobile.ui.components.BrandMark
import com.mementos.mobile.ui.screens.AlbumScreen
import com.mementos.mobile.ui.screens.AlbumsScreen
import com.mementos.mobile.ui.screens.FaceReviewScreen
import com.mementos.mobile.ui.screens.LoginScreen
import com.mementos.mobile.ui.screens.NotificationsScreen
import com.mementos.mobile.ui.screens.SettingsScreen
import com.mementos.mobile.ui.theme.MeMenTosTheme

private sealed interface Screen {
    data object Albums : Screen
    data class Album(val albumId: Int, val name: String) : Screen
    data class Faces(val albumId: Int, val name: String) : Screen
    data object Notifications : Screen
    data object Settings : Screen
}

@Composable
fun App() {
    setSingletonImageLoaderFactory { context ->
        ImageLoader.Builder(context)
            .components { add(KtorNetworkFetcherFactory()) }
            .crossfade(true)
            .build()
    }

    val store = remember { KeyValueStore() }
    val api = remember { ApiClient(store) }
    var session by remember { mutableStateOf<Session?>(null) }
    var booting by remember { mutableStateOf(true) }

    LaunchedEffect(Unit) {
        session = api.restoreSession()
        booting = false
    }

    MeMenTosTheme {
        Surface(modifier = Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
            AnimatedContent(
                targetState = Triple(booting, session, api.baseUrl),
                transitionSpec = { fadeIn() togetherWith fadeOut() },
                label = "root",
            ) { (loading, currentSession, _) ->
                when {
                    loading -> SplashScreen()
                    currentSession == null -> LoginScreen(api) { loggedIn ->
                        session = loggedIn
                    }
                    else -> MainShell(
                        api = api,
                        session = currentSession,
                        onSessionChanged = { session = it },
                        onLoggedOut = {
                            api.logout()
                            session = null
                        },
                    )
                }
            }
        }
    }
}

@Composable
private fun SplashScreen() {
    Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            BrandMark(size = 72.dp)
            Spacer(Modifier.height(20.dp))
            Text("MeMenTos", style = MaterialTheme.typography.headlineSmall)
            Spacer(Modifier.height(24.dp))
            CircularProgressIndicator()
        }
    }
}

@Composable
private fun MainShell(
    api: ApiClient,
    session: Session,
    onSessionChanged: (Session) -> Unit,
    onLoggedOut: () -> Unit,
) {
    var stack by remember { mutableStateOf<List<Screen>>(listOf(Screen.Albums)) }

    fun push(screen: Screen) {
        stack = stack + screen
    }

    fun pop() {
        if (stack.size > 1) stack = stack.dropLast(1)
    }

    PlatformBackHandler(enabled = stack.size > 1) { pop() }

    when (val screen = stack.last()) {
        Screen.Albums -> AlbumsScreen(
            api = api,
            user = session.user,
            onOpenAlbum = { push(Screen.Album(it.id, it.name)) },
            onNotifications = { push(Screen.Notifications) },
            onSettings = { push(Screen.Settings) },
        )

        is Screen.Album -> AlbumScreen(
            api = api,
            user = session.user,
            albumId = screen.albumId,
            albumName = screen.name,
            onBack = { pop() },
            onOpenFaces = { push(Screen.Faces(screen.albumId, screen.name)) },
            onNotifications = { push(Screen.Notifications) },
        )

        is Screen.Faces -> FaceReviewScreen(
            api = api,
            albumId = screen.albumId,
            albumName = screen.name,
            user = session.user,
            onBack = { pop() },
        )

        Screen.Notifications -> NotificationsScreen(
            api = api,
            onBack = { pop() },
            onOpenAlbum = { albumId -> push(Screen.Album(albumId, "")) },
        )

        Screen.Settings -> SettingsScreen(
            api = api,
            user = session.user,
            onBack = { pop() },
            onUserChanged = { onSessionChanged(Session(it)) },
            onLoggedOut = onLoggedOut,
        )
    }
}
