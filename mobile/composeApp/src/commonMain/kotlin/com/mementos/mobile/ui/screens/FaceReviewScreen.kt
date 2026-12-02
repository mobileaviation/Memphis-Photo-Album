package com.mementos.mobile.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Face
import androidx.compose.material.icons.filled.PersonAdd
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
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
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import coil3.compose.AsyncImage
import com.mementos.mobile.api.ApiClient
import com.mementos.mobile.api.Face
import com.mementos.mobile.api.FacesResponse
import com.mementos.mobile.api.Person
import com.mementos.mobile.api.User
import com.mementos.mobile.api.errorText
import com.mementos.mobile.ui.L
import com.mementos.mobile.ui.components.EmptyPane
import com.mementos.mobile.ui.components.ErrorPane
import com.mementos.mobile.ui.components.LoadingPane
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlin.math.roundToInt

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun FaceReviewScreen(
    api: ApiClient,
    albumId: Int,
    albumName: String,
    user: User,
    onBack: () -> Unit,
) {
    val scope = rememberCoroutineScope()
    var faces by remember { mutableStateOf<List<Face>>(emptyList()) }
    var people by remember { mutableStateOf<List<Person>>(emptyList()) }
    var response by remember { mutableStateOf<FacesResponse?>(null) }
    var loading by remember { mutableStateOf(true) }
    var scanning by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var reloadKey by remember { mutableIntStateOf(0) }
    var namingFace by remember { mutableStateOf<Face?>(null) }
    var editingPerson by remember { mutableStateOf<Person?>(null) }
    var actionError by remember { mutableStateOf<String?>(null) }

    suspend fun load() {
        try {
            val result = api.faces(albumId, unassigned = true)
            response = result
            faces = result.items
            people = runCatching { api.people(albumId) }.getOrDefault(emptyList())
            error = null
        } catch (exception: Exception) {
            error = errorText(exception)
        } finally {
            loading = false
        }
    }

    LaunchedEffect(reloadKey) { load() }

    fun scan() {
        if (scanning) return
        scanning = true
        scope.launch {
            try {
                api.scanFaces(albumId)
                for (attempt in 0 until 8) {
                    delay(1500)
                    val result = api.faces(albumId, unassigned = true)
                    response = result
                    faces = result.items
                    val queued = result.scans["queued"] ?: 0
                    if (queued == 0 && attempt > 0) break
                }
                people = runCatching { api.people(albumId) }.getOrDefault(people)
            } catch (exception: Exception) {
                actionError = errorText(exception)
            } finally {
                scanning = false
            }
        }
    }

    fun apply(face: Face, personId: Int? = null, name: String? = null, dismissed: Boolean = false) {
        scope.launch {
            try {
                api.assignFace(face.id, personId = personId, name = name, dismissed = dismissed)
                faces = faces.filterNot { it.id == face.id }
                if (!dismissed) {
                    people = runCatching { api.people(albumId) }.getOrDefault(people)
                }
            } catch (exception: Exception) {
                actionError = errorText(exception)
            }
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
                            L.t("Gezichten", "Faces"),
                            style = MaterialTheme.typography.titleMedium,
                            fontWeight = FontWeight.SemiBold,
                        )
                        Text(
                            albumName,
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                },
                actions = {
                    IconButton(onClick = ::scan, enabled = !scanning) {
                        if (scanning) {
                            CircularProgressIndicator(modifier = Modifier.size(20.dp), strokeWidth = 2.dp)
                        } else {
                            Icon(Icons.Default.Face, contentDescription = L.t("Scannen", "Scan"))
                        }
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
                else -> {
                    LazyVerticalGrid(
                        columns = GridCells.Adaptive(160.dp),
                        contentPadding = PaddingValues(12.dp),
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                        verticalArrangement = Arrangement.spacedBy(10.dp),
                        modifier = Modifier.fillMaxSize(),
                    ) {
                        val info = response
                        if (info != null && (!info.detectorAvailable || !info.recognitionAvailable)) {
                            item(span = { GridItemSpan(maxLineSpan) }) {
                                Card(
                                    colors = CardDefaults.cardColors(
                                        containerColor = MaterialTheme.colorScheme.surfaceVariant,
                                    ),
                                ) {
                                    Column(Modifier.padding(12.dp)) {
                                        if (!info.detectorAvailable) {
                                            Text(
                                                L.t(
                                                    "Gezichtsdetectie is niet beschikbaar op de server.",
                                                    "Face detection is not available on the server.",
                                                ),
                                                style = MaterialTheme.typography.bodySmall,
                                            )
                                        }
                                        if (!info.recognitionAvailable) {
                                            Text(
                                                L.t(
                                                    "Herkennen is uitgeschakeld; suggesties ontbreken. Namen kun je nog steeds handmatig toevoegen.",
                                                    "Recognition is disabled; suggestions are unavailable. You can still name faces manually.",
                                                ),
                                                style = MaterialTheme.typography.bodySmall,
                                            )
                                        }
                                    }
                                }
                            }
                        }

                        if (people.isNotEmpty()) {
                            item(span = { GridItemSpan(maxLineSpan) }) {
                                Column {
                                    Text(
                                        L.t("Personen in dit album", "People in this album"),
                                        style = MaterialTheme.typography.titleSmall,
                                        fontWeight = FontWeight.SemiBold,
                                    )
                                    Spacer(Modifier.height(6.dp))
                                    LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                        items(people, key = { it.id }) { person ->
                                            AssistChip(
                                                onClick = { editingPerson = person },
                                                label = {
                                                    Text(
                                                        "${person.name} (${person.references.size})",
                                                    )
                                                },
                                            )
                                        }
                                    }
                                    Spacer(Modifier.height(10.dp))
                                    Text(
                                        L.t("Nog te benoemen", "Still to name"),
                                        style = MaterialTheme.typography.titleSmall,
                                        fontWeight = FontWeight.SemiBold,
                                    )
                                }
                            }
                        }

                        if (faces.isEmpty()) {
                            item(span = { GridItemSpan(maxLineSpan) }) {
                                EmptyPane(
                                    L.t("Geen gezichten te beoordelen", "No faces to review"),
                                    L.t(
                                        "Start een scan of upload nieuwe foto's.",
                                        "Start a scan or upload new photos.",
                                    ),
                                    modifier = Modifier.height(300.dp),
                                )
                            }
                        }

                        items(faces, key = { it.id }) { face ->
                            FaceCard(
                                api = api,
                                face = face,
                                onConfirm = { suggestion -> apply(face, personId = suggestion.personId) },
                                onDismiss = { apply(face, dismissed = true) },
                                onName = { namingFace = face },
                            )
                        }
                    }
                }
            }

            response?.scans?.get("queued")?.takeIf { it > 0 }?.let { queued ->
                Text(
                    L.t("$queued gezicht(en) in wachtrij…", "$queued face(s) queued…"),
                    modifier = Modifier
                        .align(Alignment.BottomCenter)
                        .padding(16.dp)
                        .clip(RoundedCornerShape(50))
                        .background(MaterialTheme.colorScheme.surface)
                        .padding(horizontal = 14.dp, vertical = 8.dp),
                    style = MaterialTheme.typography.bodySmall,
                )
            }
        }
    }

    namingFace?.let { face ->
        NameFaceDialog(
            face = face,
            onDismiss = { namingFace = null },
            onSave = { name ->
                namingFace = null
                apply(face, name = name)
            },
        )
    }

    editingPerson?.let { person ->
        PersonDialog(
            api = api,
            person = person,
            canManage = user.isAdmin,
            onDismiss = { editingPerson = null },
            onRenamed = { renamed ->
                people = people.map { if (it.id == renamed.id) it.copy(name = renamed.name) else it }
                editingPerson = null
            },
            onDeleted = {
                people = people.filterNot { it.id == person.id }
                editingPerson = null
                reloadKey++
            },
            onError = { actionError = it },
        )
    }

    actionError?.let {
        AlertDialog(
            onDismissRequest = { actionError = null },
            confirmButton = { TextButton(onClick = { actionError = null }) { Text("OK") } },
            text = { Text(it) },
        )
    }
}

@Composable
private fun FaceCard(
    api: ApiClient,
    face: Face,
    onConfirm: (com.mementos.mobile.api.FaceSuggestion) -> Unit,
    onDismiss: () -> Unit,
    onName: () -> Unit,
) {
    val suggestion = face.suggestions.firstOrNull()
    Card(
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        elevation = CardDefaults.cardElevation(defaultElevation = 1.dp),
    ) {
        Column {
            AsyncImage(
                model = api.faceCropUrl(face.id),
                contentDescription = null,
                contentScale = ContentScale.Crop,
                modifier = Modifier
                    .fillMaxWidth()
                    .aspectRatio(1f)
                    .background(MaterialTheme.colorScheme.surfaceVariant),
            )
            Column(Modifier.padding(10.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                if (suggestion != null) {
                    Text(
                        L.t("Lijkt op ${suggestion.name}", "Looks like ${suggestion.name}"),
                        style = MaterialTheme.typography.bodyMedium,
                        fontWeight = FontWeight.SemiBold,
                    )
                    Text(
                        L.t(
                            "${(suggestion.score * 100).roundToInt()}% zeker",
                            "${(suggestion.score * 100).roundToInt()}% match",
                        ),
                        style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                    Button(
                        onClick = { onConfirm(suggestion) },
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Icon(Icons.Default.Check, contentDescription = null, modifier = Modifier.size(16.dp))
                        Spacer(Modifier.padding(3.dp))
                        Text(L.t("Bevestig", "Confirm"))
                    }
                } else {
                    OutlinedButton(onClick = onName, modifier = Modifier.fillMaxWidth()) {
                        Icon(Icons.Default.PersonAdd, contentDescription = null, modifier = Modifier.size(16.dp))
                        Spacer(Modifier.padding(3.dp))
                        Text(L.t("Naam geven", "Add name"))
                    }
                }
                TextButton(onClick = onDismiss, modifier = Modifier.fillMaxWidth()) {
                    Icon(Icons.Default.Close, contentDescription = null, modifier = Modifier.size(15.dp))
                    Spacer(Modifier.padding(3.dp))
                    Text(L.t("Niet deze persoon", "Not this person"))
                }
            }
        }
    }
}

@Composable
private fun NameFaceDialog(face: Face, onDismiss: () -> Unit, onSave: (String) -> Unit) {
    var name by remember { mutableStateOf("") }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(L.t("Wie is dit?", "Who is this?")) },
        text = {
            OutlinedTextField(
                value = name,
                onValueChange = { name = it },
                label = { Text(L.t("Naam", "Name")) },
                singleLine = true,
            )
        },
        confirmButton = {
            TextButton(onClick = { if (name.isNotBlank()) onSave(name.trim()) }) {
                Text(L.t("Opslaan", "Save"))
            }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text(L.t("Annuleren", "Cancel")) } },
    )
}

@Composable
private fun PersonDialog(
    api: ApiClient,
    person: Person,
    canManage: Boolean,
    onDismiss: () -> Unit,
    onRenamed: (Person) -> Unit,
    onDeleted: () -> Unit,
    onError: (String) -> Unit,
) {
    val scope = rememberCoroutineScope()
    var name by remember(person.id) { mutableStateOf(person.name) }
    var confirmDelete by remember { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }

    if (confirmDelete) {
        AlertDialog(
            onDismissRequest = { confirmDelete = false },
            title = { Text(L.t("${person.name} verwijderen?", "Remove ${person.name}?")) },
            text = {
                Text(
                    L.t(
                        "De naam wordt van alle gezichten gehaald. Foto's blijven bewaard.",
                        "The name is removed from all faces. Photos are kept.",
                    ),
                )
            },
            confirmButton = {
                TextButton(onClick = {
                    confirmDelete = false
                    busy = true
                    scope.launch {
                        try {
                            api.deletePerson(person.id)
                            onDeleted()
                        } catch (exception: Exception) {
                            onError(errorText(exception))
                        } finally {
                            busy = false
                        }
                    }
                }) { Text(L.t("Verwijderen", "Delete")) }
            },
            dismissButton = { TextButton(onClick = { confirmDelete = false }) { Text(L.t("Annuleren", "Cancel")) } },
        )
        return
    }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(person.name) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Text(
                    L.t(
                        "${person.references.size} referentiefoto('s)",
                        "${person.references.size} reference photo(s)",
                    ),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                if (canManage) {
                    OutlinedTextField(
                        value = name,
                        onValueChange = { name = it },
                        label = { Text(L.t("Naam wijzigen", "Rename")) },
                        singleLine = true,
                    )
                }
            }
        },
        confirmButton = {
            if (canManage) {
                TextButton(
                    enabled = name.isNotBlank() && !busy,
                    onClick = {
                        busy = true
                        scope.launch {
                            try {
                                onRenamed(api.renamePerson(person.id, name))
                            } catch (exception: Exception) {
                                onError(errorText(exception))
                            } finally {
                                busy = false
                            }
                        }
                    },
                ) { Text(L.t("Opslaan", "Save")) }
            } else {
                TextButton(onClick = onDismiss) { Text("OK") }
            }
        },
        dismissButton = {
            if (canManage) {
                TextButton(onClick = { confirmDelete = true }, enabled = !busy) {
                    Text(L.t("Verwijderen", "Delete"), color = MaterialTheme.colorScheme.error)
                }
            } else {
                TextButton(onClick = onDismiss) { Text(L.t("Sluiten", "Close")) }
            }
        },
    )
}
