package com.mementos.mobile.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.CameraAlt
import androidx.compose.material.icons.filled.CloudUpload
import androidx.compose.material.icons.filled.PhotoLibrary
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.mementos.mobile.api.ApiClient
import com.mementos.mobile.api.CategoryTree
import com.mementos.mobile.api.FailedUpload
import com.mementos.mobile.api.UploadItem
import com.mementos.mobile.api.errorText
import com.mementos.mobile.rememberCameraLauncher
import com.mementos.mobile.ui.L
import com.mementos.mobile.ui.categoryOptions
import io.github.vinceglb.filekit.compose.rememberFilePickerLauncher
import io.github.vinceglb.filekit.core.PickerMode
import io.github.vinceglb.filekit.core.PickerType
import io.github.vinceglb.filekit.core.PlatformFile
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun UploadSheet(
    api: ApiClient,
    albumId: Int,
    tree: CategoryTree?,
    onDismiss: () -> Unit,
    onUploaded: () -> Unit,
) {
    val scope = rememberCoroutineScope()
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    var files by remember { mutableStateOf<List<PlatformFile>>(emptyList()) }
    val captured = remember { mutableStateListOf<UploadItem>() }
    var categoryId by remember { mutableStateOf<Int?>(null) }
    var categoryOpen by remember { mutableStateOf(false) }
    var uploading by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var failures by remember { mutableStateOf<List<FailedUpload>?>(null) }
    var uploadedCount by remember { mutableStateOf(0) }

    val options = categoryOptions(tree)
    val selectedCategory = options.firstOrNull { it.id == categoryId }
    val totalCount = files.size + captured.size

    val picker = rememberFilePickerLauncher(
        type = PickerType.ImageAndVideo,
        mode = PickerMode.Multiple(maxItems = 20),
    ) { result ->
        files = result.orEmpty().take(20)
    }
    val camera = rememberCameraLauncher { item -> captured.add(item) }

    fun startUpload() {
        if (totalCount == 0 || uploading) return
        uploading = true
        error = null
        scope.launch {
            try {
                val payload = withContext(Dispatchers.Default) {
                    captured.toList() + files.mapIndexed { index, file ->
                        UploadItem(file.name.ifBlank { "foto-$index" }, file.readBytes())
                    }
                }
                val result = api.upload(albumId, categoryId, payload)
                uploadedCount = result.uploaded
                if (result.failed.isNotEmpty()) {
                    failures = result.failed
                } else if (result.uploaded > 0) {
                    onUploaded()
                } else {
                    error = L.t("Er is niets geüpload.", "Nothing was uploaded.")
                }
            } catch (exception: Exception) {
                error = errorText(exception)
            } finally {
                uploading = false
            }
        }
    }

    ModalBottomSheet(onDismissRequest = onDismiss, sheetState = sheetState) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .verticalScroll(rememberScrollState())
                .imePadding()
                .navigationBarsPadding()
                .padding(horizontal = 20.dp)
                .padding(bottom = 20.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Text(L.t("Foto's uploaden", "Upload photos"), style = MaterialTheme.typography.titleLarge)
            Text(
                L.t(
                    "Kies maximaal 20 foto's of video's. Live Photo's worden waar mogelijk gecombineerd.",
                    "Choose up to 20 photos or videos. Live Photos are combined where possible.",
                ),
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                OutlinedButton(onClick = { picker.launch() }, modifier = Modifier.weight(1f)) {
                    Icon(Icons.Default.PhotoLibrary, contentDescription = null, modifier = Modifier.size(18.dp))
                    Spacer(Modifier.padding(4.dp))
                    Text(L.t("Galerij", "Gallery"))
                }
                if (camera.supported) {
                    OutlinedButton(onClick = { camera.launch() }, modifier = Modifier.weight(1f)) {
                        Icon(Icons.Default.CameraAlt, contentDescription = null, modifier = Modifier.size(18.dp))
                        Spacer(Modifier.padding(4.dp))
                        Text(L.t("Camera", "Camera"))
                    }
                }
            }

            if (totalCount > 0) {
                Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
                    Text(
                        L.t("$totalCount bestand(en) geselecteerd", "$totalCount file(s) selected"),
                        style = MaterialTheme.typography.bodyMedium,
                    )
                    files.take(5).forEach { file ->
                        Text(
                            "• ${file.name}",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                    captured.take(5).forEach { item ->
                        Text(
                            "• ${item.name}",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                    if (totalCount > 10) {
                        Text("…", style = MaterialTheme.typography.bodySmall)
                    }
                    TextButton(onClick = {
                        files = emptyList()
                        captured.clear()
                    }) { Text(L.t("Selectie wissen", "Clear selection")) }
                }
            }

            Box(modifier = Modifier.fillMaxWidth()) {
                OutlinedButton(onClick = { categoryOpen = true }, modifier = Modifier.fillMaxWidth()) {
                    Text(
                        selectedCategory?.label ?: L.t("Geen categorie", "No category"),
                        modifier = Modifier.weight(1f),
                    )
                }
                DropdownMenu(expanded = categoryOpen, onDismissRequest = { categoryOpen = false }) {
                    DropdownMenuItem(
                        text = { Text(L.t("Geen categorie", "No category")) },
                        onClick = {
                            categoryId = null
                            categoryOpen = false
                        },
                    )
                    options.forEach { option ->
                        DropdownMenuItem(
                            text = { Text("${option.label} (${option.totalPhotos})") },
                            onClick = {
                                categoryId = option.id
                                categoryOpen = false
                            },
                        )
                    }
                }
            }

            error?.let {
                Text(it, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall)
            }

            Button(
                onClick = ::startUpload,
                enabled = totalCount > 0 && !uploading,
                modifier = Modifier.fillMaxWidth().height(50.dp),
            ) {
                if (uploading) {
                    CircularProgressIndicator(
                        modifier = Modifier.size(22.dp),
                        strokeWidth = 2.dp,
                        color = MaterialTheme.colorScheme.onPrimary,
                    )
                } else {
                    Icon(Icons.Default.CloudUpload, contentDescription = null)
                    Spacer(Modifier.padding(4.dp))
                    Text(L.t("Uploaden", "Upload"))
                }
            }
        }
    }

    failures?.let { failed ->
        AlertDialog(
            onDismissRequest = {},
            title = { Text(L.t("Upload voltooid", "Upload finished")) },
            text = {
                Column {
                    Text(
                        L.t(
                            "$uploadedCount geüpload, ${failed.size} mislukt.",
                            "$uploadedCount uploaded, ${failed.size} failed.",
                        ),
                    )
                    failed.take(5).forEach { item ->
                        Text(
                            "• ${item.name ?: "?"}: ${item.error ?: "?"}",
                            style = MaterialTheme.typography.bodySmall,
                        )
                    }
                }
            },
            confirmButton = {
                TextButton(onClick = {
                    failures = null
                    onUploaded()
                }) { Text("OK") }
            },
        )
    }
}
