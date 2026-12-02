package com.mementos.mobile.ui.screens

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
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.itemsIndexed
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.Sort
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.CloudUpload
import androidx.compose.material.icons.filled.Face
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material.icons.filled.Notifications
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.Button
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp
import com.mementos.mobile.api.Album
import com.mementos.mobile.api.ApiClient
import com.mementos.mobile.api.Category
import com.mementos.mobile.api.CategoryTree
import com.mementos.mobile.api.Photo
import com.mementos.mobile.api.User
import com.mementos.mobile.api.errorText
import com.mementos.mobile.PlatformBackHandler
import com.mementos.mobile.ui.L
import com.mementos.mobile.ui.components.EmptyPane
import com.mementos.mobile.ui.components.ErrorPane
import com.mementos.mobile.ui.components.LoadingPane
import com.mementos.mobile.ui.components.PhotoGridCard
import kotlinx.coroutines.launch

private data class CatRow(val category: Category, val depth: Int) {
    val label: String get() = "— ".repeat(depth) + category.name
}

private fun flattenCategories(nodes: List<Category>, depth: Int = 0): List<CatRow> =
    nodes.flatMap { node ->
        listOf(CatRow(node, depth)) + flattenCategories(node.children, depth + 1)
    }

private data class SortOption(val key: String, val label: String)

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun AlbumScreen(
    api: ApiClient,
    user: User,
    albumId: Int,
    albumName: String,
    onBack: () -> Unit,
    onOpenFaces: () -> Unit,
    onNotifications: () -> Unit,
) {
    val scope = rememberCoroutineScope()
    var album by remember { mutableStateOf<Album?>(null) }
    var tree by remember { mutableStateOf<CategoryTree?>(null) }
    val photos = remember { mutableStateListOf<Photo>() }
    var total by remember { mutableIntStateOf(0) }
    var page by remember { mutableIntStateOf(1) }
    var loading by remember { mutableStateOf(true) }
    var loadingMore by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var reloadKey by remember { mutableIntStateOf(0) }
    var categoryId by remember { mutableStateOf<Int?>(null) }
    var uncategorized by remember { mutableStateOf(false) }
    var sort by remember { mutableStateOf("newest") }
    var searchOpen by remember { mutableStateOf(false) }
    var queryInput by remember { mutableStateOf("") }
    var query by remember { mutableStateOf("") }
    var menuOpen by remember { mutableStateOf(false) }
    var sortOpen by remember { mutableStateOf(false) }
    var viewerIndex by remember { mutableStateOf<Int?>(null) }
    var showUpload by remember { mutableStateOf(false) }

    val sortOptions = listOf(
        SortOption("newest", L.t("Nieuwste", "Newest")),
        SortOption("oldest", L.t("Oudste", "Oldest")),
        SortOption("taken", L.t("Opnamedatum", "Date taken")),
        SortOption("name", L.t("Naam", "Name")),
        SortOption("rating", L.t("Beoordeling", "Rating")),
    )

    LaunchedEffect(reloadKey) {
        runCatching { api.album(albumId) }.onSuccess { album = it }
        runCatching { api.categoryTree(albumId) }.onSuccess { tree = it }
    }

    LaunchedEffect(reloadKey, categoryId, uncategorized, query, sort) {
        loading = true
        error = null
        try {
            val result = api.photos(
                albumId = albumId,
                categoryId = categoryId,
                uncategorized = uncategorized,
                query = query,
                sort = sort,
                page = 1,
                pageSize = 100,
            )
            photos.clear()
            photos.addAll(result.items)
            total = result.total
            page = result.page
        } catch (exception: Exception) {
            error = errorText(exception)
        } finally {
            loading = false
        }
    }

    fun loadMore() {
        if (loadingMore || loading) return
        loadingMore = true
        scope.launch {
            try {
                val result = api.photos(
                    albumId = albumId,
                    categoryId = categoryId,
                    uncategorized = uncategorized,
                    query = query,
                    sort = sort,
                    page = page + 1,
                    pageSize = 100,
                )
                photos.addAll(result.items)
                total = result.total
                page = result.page
            } catch (exception: Exception) {
                error = errorText(exception)
            } finally {
                loadingMore = false
            }
        }
    }

    PlatformBackHandler(enabled = viewerIndex != null) { viewerIndex = null }

    Box(modifier = Modifier.fillMaxSize()) {
        Scaffold(
            topBar = {
                Column {
                    TopAppBar(
                        navigationIcon = {
                            IconButton(onClick = onBack) {
                                Icon(
                                    Icons.AutoMirrored.Filled.ArrowBack,
                                    contentDescription = L.t("Terug", "Back"),
                                )
                            }
                        },
                        title = {
                            Column {
                                Text(
                                    album?.name ?: albumName.ifBlank { L.t("Album", "Album") },
                                    maxLines = 1,
                                    style = MaterialTheme.typography.titleMedium,
                                    fontWeight = FontWeight.SemiBold,
                                )
                                Text(
                                    if (total > 0) L.t("$total items", "$total items")
                                    else L.t("Album", "Album"),
                                    style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                )
                            }
                        },
                        actions = {
                            IconButton(onClick = { searchOpen = !searchOpen }) {
                                Icon(
                                    if (searchOpen) Icons.Default.Close else Icons.Default.Search,
                                    contentDescription = L.t("Zoeken", "Search"),
                                )
                            }
                            IconButton(onClick = { sortOpen = true }) {
                                Icon(Icons.AutoMirrored.Filled.Sort, contentDescription = L.t("Sorteren", "Sort"))
                            }
                            DropdownMenu(expanded = sortOpen, onDismissRequest = { sortOpen = false }) {
                                sortOptions.forEach { option ->
                                    DropdownMenuItem(
                                        text = {
                                            Text(
                                                option.label,
                                                fontWeight = if (sort == option.key) FontWeight.Bold else FontWeight.Normal,
                                            )
                                        },
                                        onClick = {
                                            sort = option.key
                                            sortOpen = false
                                        },
                                    )
                                }
                            }
                            IconButton(onClick = { reloadKey++ }) {
                                Icon(Icons.Default.Refresh, contentDescription = L.t("Vernieuwen", "Refresh"))
                            }
                            IconButton(onClick = onNotifications) {
                                Icon(Icons.Default.Notifications, contentDescription = L.t("Meldingen", "Notifications"))
                            }
                            IconButton(onClick = { menuOpen = true }) {
                                Icon(Icons.Default.MoreVert, contentDescription = L.t("Meer", "More"))
                            }
                            DropdownMenu(expanded = menuOpen, onDismissRequest = { menuOpen = false }) {
                                if (user.canEdit) {
                                    DropdownMenuItem(
                                        text = { Text(L.t("Gezichten beoordelen", "Review faces")) },
                                        leadingIcon = { Icon(Icons.Default.Face, contentDescription = null) },
                                        onClick = {
                                            menuOpen = false
                                            onOpenFaces()
                                        },
                                    )
                                }
                            }
                        },
                        colors = TopAppBarDefaults.topAppBarColors(containerColor = MaterialTheme.colorScheme.background),
                    )

                    if (searchOpen) {
                        OutlinedTextField(
                            value = queryInput,
                            onValueChange = { queryInput = it },
                            placeholder = { Text(L.t("Zoek in titel, tags of personen", "Search title, tags or people")) },
                            leadingIcon = { Icon(Icons.Default.Search, contentDescription = null) },
                            singleLine = true,
                            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
                            keyboardActions = KeyboardActions(onSearch = { query = queryInput }),
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(horizontal = 16.dp, vertical = 4.dp),
                        )
                    }

                    val categories = tree?.tree.orEmpty()
                    LazyRow(
                        contentPadding = PaddingValues(horizontal = 16.dp),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        item {
                            FilterChip(
                                selected = categoryId == null && !uncategorized,
                                onClick = {
                                    categoryId = null
                                    uncategorized = false
                                },
                                label = { Text(L.t("Alles", "All")) },
                            )
                        }
                        if ((tree?.uncategorized ?: 0) > 0) {
                            item {
                                FilterChip(
                                    selected = uncategorized,
                                    onClick = {
                                        categoryId = null
                                        uncategorized = true
                                    },
                                    label = { Text(L.t("Zonder categorie", "Uncategorized")) },
                                )
                            }
                        }
                        items(flattenCategories(categories)) { row ->
                            FilterChip(
                                selected = categoryId == row.category.id && !uncategorized,
                                onClick = {
                                    categoryId = row.category.id
                                    uncategorized = false
                                },
                                label = { Text("${row.label} (${row.category.totalPhotos})") },
                            )
                        }
                    }
                    Spacer(Modifier.height(6.dp))
                }
            },
            floatingActionButton = {
                if (user.canEdit) {
                    ExtendedFloatingActionButton(
                        onClick = { showUpload = true },
                        icon = { Icon(Icons.Default.CloudUpload, contentDescription = null) },
                        text = { Text(L.t("Uploaden", "Upload")) },
                    )
                }
            },
        ) { padding ->
            Box(modifier = Modifier.fillMaxSize().padding(padding)) {
                when {
                    loading -> LoadingPane()
                    error != null -> ErrorPane(error!!, onRetry = { reloadKey++ })
                    photos.isEmpty() -> EmptyPane(
                        L.t("Geen foto's", "No photos"),
                        if (query.isNotBlank()) {
                            L.t("Pas je zoekopdracht aan.", "Try a different search.")
                        } else {
                            L.t("Upload je eerste foto's naar dit album.", "Upload your first photos to this album.")
                        },
                    )
                    else -> LazyVerticalGrid(
                        columns = GridCells.Adaptive(120.dp),
                        contentPadding = PaddingValues(start = 12.dp, end = 12.dp, top = 8.dp, bottom = 96.dp),
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                        verticalArrangement = Arrangement.spacedBy(6.dp),
                        modifier = Modifier.fillMaxSize(),
                    ) {
                        itemsIndexed(photos, key = { _, photo -> photo.id }) { index, photo ->
                            PhotoGridCard(
                                photo = photo,
                                imageUrl = api.mediaUrl(photo.id, "thumb", photo.updatedAt),
                                onClick = { viewerIndex = index },
                            )
                        }
                        if (photos.size < total) {
                            item(span = { GridItemSpan(maxLineSpan) }) {
                                Row(
                                    modifier = Modifier.fillMaxWidth().padding(16.dp),
                                    horizontalArrangement = Arrangement.Center,
                                ) {
                                    Button(onClick = ::loadMore, enabled = !loadingMore) {
                                        if (loadingMore) {
                                            Text(L.t("Laden…", "Loading…"))
                                        } else {
                                            Text(
                                                L.t(
                                                    "Meer laden (${photos.size} van $total)",
                                                    "Load more (${photos.size} of $total)",
                                                ),
                                            )
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }

        viewerIndex?.let { index ->
            if (index in photos.indices) {
                ViewerScreen(
                    api = api,
                    photos = photos.toList(),
                    initialIndex = index,
                    canEdit = user.canEdit,
                    tree = tree,
                    onClose = { viewerIndex = null },
                    onPhotoUpdated = { updated ->
                        val position = photos.indexOfFirst { it.id == updated.id }
                        if (position >= 0) photos[position] = updated
                    },
                    onPhotoDeleted = { deletedId ->
                        val position = photos.indexOfFirst { it.id == deletedId }
                        if (position >= 0) {
                            photos.removeAt(position)
                            total = (total - 1).coerceAtLeast(0)
                        }
                        viewerIndex = null
                    },
                )
            }
        }

        if (showUpload) {
            UploadSheet(
                api = api,
                albumId = albumId,
                tree = tree,
                onDismiss = { showUpload = false },
                onUploaded = {
                    showUpload = false
                    reloadKey++
                },
            )
        }
    }
}
