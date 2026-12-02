package com.mementos.mobile.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.DoneAll
import androidx.compose.material.icons.filled.Notifications
import androidx.compose.material.icons.filled.Refresh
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
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.mementos.mobile.api.ApiClient
import com.mementos.mobile.api.Inbox
import com.mementos.mobile.api.InboxNotification
import com.mementos.mobile.api.errorText
import com.mementos.mobile.ui.L
import com.mementos.mobile.ui.components.EmptyPane
import com.mementos.mobile.ui.components.ErrorPane
import com.mementos.mobile.ui.components.LoadingPane
import com.mementos.mobile.ui.components.formatDate
import kotlinx.coroutines.launch

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun NotificationsScreen(api: ApiClient, onBack: () -> Unit, onOpenAlbum: (Int) -> Unit) {
    val scope = rememberCoroutineScope()
    var inbox by remember { mutableStateOf<Inbox?>(null) }
    var loading by remember { mutableStateOf(true) }
    var error by remember { mutableStateOf<String?>(null) }
    var reloadKey by remember { mutableIntStateOf(0) }

    LaunchedEffect(reloadKey) {
        loading = true
        error = null
        try {
            inbox = api.notifications()
        } catch (exception: Exception) {
            error = errorText(exception)
        } finally {
            loading = false
        }
    }

    Scaffold(
        topBar = {
            TopAppBar(
                navigationIcon = {
                    IconButton(onClick = onBack) {
                        Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = L.t("Terug", "Back"))
                    }
                },
                title = {
                    Column {
                        Text(
                            L.t("Meldingen", "Notifications"),
                            style = MaterialTheme.typography.titleMedium,
                            fontWeight = FontWeight.SemiBold,
                        )
                        inbox?.let {
                            Text(
                                L.t("${it.unreadCount} ongelezen", "${it.unreadCount} unread"),
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }
                    }
                },
                actions = {
                    IconButton(onClick = {
                        scope.launch {
                            runCatching { api.markAllNotificationsRead() }
                            reloadKey++
                        }
                    }) {
                        Icon(Icons.Default.DoneAll, contentDescription = L.t("Alles gelezen", "Mark all read"))
                    }
                    IconButton(onClick = { reloadKey++ }) {
                        Icon(Icons.Default.Refresh, contentDescription = L.t("Vernieuwen", "Refresh"))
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
                inbox?.items.isNullOrEmpty() -> EmptyPane(
                    L.t("Geen meldingen", "No notifications"),
                    L.t("Je bent helemaal bij.", "You're all caught up."),
                )
                else -> LazyColumn(
                    contentPadding = PaddingValues(16.dp),
                    verticalArrangement = Arrangement.spacedBy(10.dp),
                    modifier = Modifier.fillMaxSize(),
                ) {
                    items(inbox!!.items, key = { it.id }) { notification ->
                        NotificationCard(
                            notification = notification,
                            onClick = {
                                scope.launch {
                                    if (!notification.read) {
                                        runCatching { api.markNotificationRead(notification.id) }
                                        inbox = inbox?.let { current ->
                                            current.copy(
                                                unreadCount = (current.unreadCount - 1).coerceAtLeast(0),
                                                items = current.items.map {
                                                    if (it.id == notification.id) it.copy(read = true) else it
                                                },
                                            )
                                        }
                                    }
                                    val albumId = Regex("/album/(\\d+)")
                                        .find(notification.url.orEmpty())
                                        ?.groupValues
                                        ?.getOrNull(1)
                                        ?.toIntOrNull()
                                    if (albumId != null) onOpenAlbum(albumId)
                                }
                            },
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun NotificationCard(notification: InboxNotification, onClick: () -> Unit) {
    Card(
        modifier = Modifier.fillMaxWidth().clickable(onClick = onClick),
        colors = CardDefaults.cardColors(
            containerColor = if (notification.read) {
                MaterialTheme.colorScheme.surface
            } else {
                MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.45f)
            },
        ),
    ) {
        Row(
            modifier = Modifier.padding(14.dp),
            horizontalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Box(
                modifier = Modifier
                    .size(38.dp)
                    .clip(CircleShape)
                    .background(MaterialTheme.colorScheme.primary.copy(alpha = 0.12f)),
                contentAlignment = Alignment.Center,
            ) {
                Icon(
                    Icons.Default.Notifications,
                    contentDescription = null,
                    tint = MaterialTheme.colorScheme.primary,
                    modifier = Modifier.size(20.dp),
                )
            }
            Column(Modifier.weight(1f)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(
                        notification.title,
                        style = MaterialTheme.typography.titleSmall,
                        fontWeight = if (notification.read) FontWeight.Medium else FontWeight.Bold,
                        modifier = Modifier.weight(1f),
                    )
                    if (!notification.read) {
                        Box(
                            modifier = Modifier
                                .size(8.dp)
                                .clip(CircleShape)
                                .background(MaterialTheme.colorScheme.primary),
                        )
                    }
                }
                Spacer(Modifier.height(3.dp))
                Text(
                    notification.body,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                val date = formatDate(notification.createdAt)
                if (date.isNotBlank()) {
                    Spacer(Modifier.height(4.dp))
                    Text(
                        date,
                        style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.outline,
                    )
                }
            }
        }
    }
}
