package com.mementos.mobile.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.detectTransformGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.FilledIconButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import coil3.compose.AsyncImage
import com.mementos.mobile.api.ApiClient
import com.mementos.mobile.api.CategoryTree
import com.mementos.mobile.api.Photo
import com.mementos.mobile.api.errorText
import com.mementos.mobile.openExternalUrl
import com.mementos.mobile.ui.L
import com.mementos.mobile.ui.components.RatingStars
import com.mementos.mobile.ui.components.formatDate
import kotlinx.coroutines.launch

@Composable
fun ViewerScreen(
    api: ApiClient,
    photos: List<Photo>,
    initialIndex: Int,
    canEdit: Boolean,
    tree: CategoryTree?,
    onClose: () -> Unit,
    onPhotoUpdated: (Photo) -> Unit,
    onPhotoDeleted: (Int) -> Unit,
) {
    val items = remember { mutableStateListOf<Photo>().apply { addAll(photos) } }
    val pagerState = rememberPagerState(initialPage = initialIndex.coerceIn(0, (items.size - 1).coerceAtLeast(0))) {
        items.size
    }
    val scope = rememberCoroutineScope()
    var editing by remember { mutableStateOf(false) }
    var confirmDelete by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf<String?>(null) }

    val current = items.getOrNull(pagerState.currentPage)

    Column(modifier = Modifier.fillMaxSize().background(Color.Black)) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .statusBarsPadding()
                .padding(horizontal = 4.dp, vertical = 2.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            IconButton(onClick = onClose) {
                Icon(Icons.Default.Close, contentDescription = L.t("Sluiten", "Close"), tint = Color.White)
            }
            Text(
                text = if (items.isEmpty()) "" else "${pagerState.currentPage + 1} / ${items.size}",
                color = Color.White.copy(alpha = 0.85f),
                style = MaterialTheme.typography.labelLarge,
                modifier = Modifier.weight(1f),
            )
            if (canEdit && current != null) {
                IconButton(onClick = { editing = true }) {
                    Icon(Icons.Default.Edit, contentDescription = L.t("Bewerken", "Edit"), tint = Color.White)
                }
                IconButton(onClick = { confirmDelete = true }) {
                    Icon(Icons.Default.Delete, contentDescription = L.t("Verwijderen", "Delete"), tint = Color.White)
                }
            }
        }

        Box(modifier = Modifier.weight(1f).fillMaxWidth()) {
            HorizontalPager(state = pagerState, modifier = Modifier.fillMaxSize()) { page ->
                val photo = items.getOrNull(page)
                if (photo != null) {
                    Box(modifier = Modifier.fillMaxSize()) {
                        ZoomablePhoto(
                            url = api.mediaUrl(photo.id, "display", photo.updatedAt),
                            contentDescription = photo.displayTitle,
                        )
                        if (photo.isVideo) {
                            FilledIconButton(
                                onClick = { openExternalUrl(api.videoUrl(photo.id)) },
                                modifier = Modifier.align(Alignment.Center).size(68.dp),
                                shape = CircleShape,
                            ) {
                                Icon(
                                    Icons.Default.PlayArrow,
                                    contentDescription = L.t("Video afspelen", "Play video"),
                                    modifier = Modifier.size(38.dp),
                                )
                            }
                        }
                        if (photo.isLivePhoto) {
                            TextButton(
                                onClick = { openExternalUrl(api.mediaUrl(photo.id, "motion")) },
                                modifier = Modifier
                                    .align(Alignment.BottomEnd)
                                    .padding(16.dp)
                                    .clip(RoundedCornerShape(50))
                                    .background(Color.Black.copy(alpha = 0.55f)),
                            ) {
                                Icon(Icons.Default.PlayArrow, contentDescription = null, tint = Color.White)
                                Text(L.t("Live foto", "Live photo"), color = Color.White)
                            }
                        }
                    }
                }
            }
        }

        current?.let { photo ->
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .background(
                        Brush.verticalGradient(
                            listOf(Color.Transparent, Color.Black.copy(alpha = 0.92f)),
                        ),
                    )
                    .navigationBarsPadding()
                    .padding(horizontal = 18.dp, vertical = 14.dp),
            ) {
                Text(
                    photo.displayTitle,
                    color = Color.White,
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.SemiBold,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                )
                Spacer(Modifier.height(3.dp))
                val meta = listOfNotNull(
                    formatDate(photo.takenAt ?: photo.createdAt).takeIf { it.isNotBlank() },
                    photo.categoryName,
                ).joinToString(" · ")
                if (meta.isNotBlank()) {
                    Text(meta, color = Color.White.copy(alpha = 0.7f), style = MaterialTheme.typography.bodySmall)
                }
                if (photo.people.isNotEmpty()) {
                    Spacer(Modifier.height(3.dp))
                    Text(
                        photo.people.joinToString(", "),
                        color = Color.White.copy(alpha = 0.85f),
                        style = MaterialTheme.typography.bodySmall,
                    )
                }
                Spacer(Modifier.height(8.dp))
                Row(verticalAlignment = Alignment.CenterVertically) {
                    RatingStars(
                        rating = photo.rating,
                        onChange = if (canEdit) { value ->
                            scope.launch {
                                try {
                                    val updated = api.ratePhoto(photo.id, value)
                                    val index = items.indexOfFirst { it.id == updated.id }
                                    if (index >= 0) items[index] = updated
                                    onPhotoUpdated(updated)
                                } catch (exception: Exception) {
                                    message = errorText(exception)
                                }
                            }
                        } else null,
                    )
                    Spacer(Modifier.weight(1f))
                    val description = photo.description
                    if (!description.isNullOrBlank()) {
                        Text(
                            description,
                            color = Color.White.copy(alpha = 0.75f),
                            style = MaterialTheme.typography.bodySmall,
                            maxLines = 2,
                            overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.fillMaxWidth(0.55f),
                        )
                    }
                }
            }
        }
    }

    if (editing && current != null) {
        EditPhotoSheet(
            api = api,
            photo = current,
            tree = tree,
            onDismiss = { editing = false },
            onSaved = { updated ->
                editing = false
                val index = items.indexOfFirst { it.id == updated.id }
                if (index >= 0) items[index] = updated
                onPhotoUpdated(updated)
            },
        )
    }

    if (confirmDelete && current != null) {
        AlertDialog(
            onDismissRequest = { confirmDelete = false },
            title = { Text(L.t("Foto verwijderen?", "Delete photo?")) },
            text = {
                Text(
                    L.t(
                        "Deze foto wordt definitief verwijderd.",
                        "This photo will be permanently deleted.",
                    ),
                )
            },
            confirmButton = {
                TextButton(onClick = {
                    confirmDelete = false
                    scope.launch {
                        try {
                            api.deletePhoto(current.id)
                            onPhotoDeleted(current.id)
                        } catch (exception: Exception) {
                            message = errorText(exception)
                        }
                    }
                }) { Text(L.t("Verwijderen", "Delete")) }
            },
            dismissButton = {
                TextButton(onClick = { confirmDelete = false }) { Text(L.t("Annuleren", "Cancel")) }
            },
        )
    }

    message?.let {
        AlertDialog(
            onDismissRequest = { message = null },
            confirmButton = { TextButton(onClick = { message = null }) { Text("OK") } },
            text = { Text(it) },
        )
    }
}

@Composable
private fun ZoomablePhoto(url: String, contentDescription: String) {
    var scale by remember { mutableFloatStateOf(1f) }
    var offset by remember { mutableStateOf(Offset.Zero) }

    Box(
        modifier = Modifier
            .fillMaxSize()
            .pointerInput(Unit) {
                detectTransformGestures { _, pan, zoom, _ ->
                    val next = (scale * zoom).coerceIn(1f, 5f)
                    scale = next
                    offset = if (next > 1f) offset + pan else Offset.Zero
                }
            }
            .pointerInput(Unit) {
                detectTapGestures(
                    onDoubleTap = {
                        scale = if (scale > 1.05f) 1f else 2.5f
                        offset = Offset.Zero
                    },
                )
            },
    ) {
        AsyncImage(
            model = url,
            contentDescription = contentDescription,
            contentScale = ContentScale.Fit,
            modifier = Modifier
                .fillMaxSize()
                .graphicsLayer {
                    scaleX = scale
                    scaleY = scale
                    translationX = offset.x
                    translationY = offset.y
                },
        )
    }
}
