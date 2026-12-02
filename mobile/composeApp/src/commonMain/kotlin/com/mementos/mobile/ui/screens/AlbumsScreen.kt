package com.mementos.mobile.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Notifications
import androidx.compose.material.icons.filled.People
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.Badge
import androidx.compose.material3.BadgedBox
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import coil3.compose.AsyncImage
import com.mementos.mobile.api.Album
import com.mementos.mobile.api.ApiClient
import com.mementos.mobile.api.User
import com.mementos.mobile.api.errorText
import com.mementos.mobile.ui.L
import com.mementos.mobile.ui.components.EmptyPane
import com.mementos.mobile.ui.components.ErrorPane
import com.mementos.mobile.ui.components.GradientScrim
import com.mementos.mobile.ui.components.InitialsAvatar
import com.mementos.mobile.ui.components.LoadingPane
import com.mementos.mobile.ui.components.accentColor

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun AlbumsScreen(
    api: ApiClient,
    user: User,
    onOpenAlbum: (Album) -> Unit,
    onNotifications: () -> Unit,
    onSettings: () -> Unit,
) {
    var albums by remember { mutableStateOf<List<Album>>(emptyList()) }
    var unread by remember { mutableIntStateOf(0) }
    var loading by remember { mutableStateOf(true) }
    var error by remember { mutableStateOf<String?>(null) }
    var reloadKey by remember { mutableIntStateOf(0) }

    LaunchedEffect(reloadKey) {
        loading = true
        error = null
        try {
            albums = api.albums()
        } catch (exception: Exception) {
            error = errorText(exception)
        } finally {
            loading = false
        }
        unread = runCatching { api.notifications().unreadCount }.getOrDefault(0)
    }

    Scaffold(
        topBar = {
            TopAppBar(
                title = {
                    Column {
                        Text(
                            L.t("Hallo, ${user.displayName}", "Hello, ${user.displayName}"),
                            style = MaterialTheme.typography.titleMedium,
                            fontWeight = FontWeight.SemiBold,
                        )
                        Text(
                            L.t("Kies een album", "Choose an album"),
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                },
                actions = {
                    IconButton(onClick = { reloadKey++ }) {
                        Icon(Icons.Default.Refresh, contentDescription = L.t("Vernieuwen", "Refresh"))
                    }
                    IconButton(onClick = onNotifications) {
                        BadgedBox(
                            badge = {
                                if (unread > 0) Badge { Text(if (unread > 99) "99+" else unread.toString()) }
                            },
                        ) {
                            Icon(Icons.Default.Notifications, contentDescription = L.t("Meldingen", "Notifications"))
                        }
                    }
                    IconButton(onClick = onSettings) {
                        InitialsAvatar(user.displayName, size = 30.dp)
                    }
                },
                colors = TopAppBarDefaults.topAppBarColors(containerColor = MaterialTheme.colorScheme.background),
            )
        },
    ) { padding ->
        Box(modifier = Modifier.fillMaxSize().padding(padding)) {
            when {
                loading -> LoadingPane()
                error != null -> ErrorPane(error!!, onRetry = { reloadKey++ })
                albums.isEmpty() -> EmptyPane(
                    L.t("Nog geen albums", "No albums yet"),
                    L.t(
                        "Vraag een beheerder om je aan een album te koppelen.",
                        "Ask an administrator to give you access to an album.",
                    ),
                )
                else -> LazyVerticalGrid(
                    columns = GridCells.Adaptive(165.dp),
                    contentPadding = PaddingValues(16.dp),
                    horizontalArrangement = Arrangement.spacedBy(12.dp),
                    verticalArrangement = Arrangement.spacedBy(12.dp),
                    modifier = Modifier.fillMaxSize(),
                ) {
                    items(albums, key = { it.id }) { album ->
                        AlbumCard(album, api, onClick = { onOpenAlbum(album) })
                    }
                }
            }
        }
    }
}

@Composable
private fun AlbumCard(album: Album, api: ApiClient, onClick: () -> Unit) {
    Card(
        onClick = onClick,
        shape = RoundedCornerShape(20.dp),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        elevation = CardDefaults.cardElevation(defaultElevation = 2.dp),
    ) {
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .aspectRatio(1.18f)
                .background(
                    Brush.linearGradient(
                        listOf(
                            accentColor(album.accent).copy(alpha = 0.85f),
                            accentColor(album.accent).copy(alpha = 0.45f),
                        ),
                    ),
                ),
        ) {
            if (album.coverPhotoId != null) {
                AsyncImage(
                    model = api.mediaUrl(album.coverPhotoId, "thumb", album.coverVersion),
                    contentDescription = album.name,
                    contentScale = ContentScale.Crop,
                    modifier = Modifier.fillMaxSize(),
                )
            } else {
                Icon(
                    Icons.Default.People,
                    contentDescription = null,
                    tint = Color.White.copy(alpha = 0.55f),
                    modifier = Modifier.align(Alignment.Center).size(44.dp),
                )
            }
            GradientScrim(Modifier.fillMaxSize())
            Column(
                modifier = Modifier
                    .align(Alignment.BottomStart)
                    .fillMaxWidth()
                    .padding(14.dp),
            ) {
                Text(
                    album.name,
                    color = Color.White,
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.Bold,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                )
                Spacer(Modifier.height(2.dp))
                Text(
                    L.t(
                        "${album.photoCount} foto's · ${album.categoryCount} categorieën",
                        "${album.photoCount} photos · ${album.categoryCount} categories",
                    ),
                    color = Color.White.copy(alpha = 0.85f),
                    style = MaterialTheme.typography.bodySmall,
                )
            }
        }
    }
}
