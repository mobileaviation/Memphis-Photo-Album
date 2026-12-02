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
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.ui.unit.dp
import com.mementos.mobile.api.ApiClient
import com.mementos.mobile.api.CategoryTree
import com.mementos.mobile.api.Photo
import com.mementos.mobile.api.errorText
import com.mementos.mobile.ui.L
import com.mementos.mobile.ui.categoryOptions
import com.mementos.mobile.ui.components.RatingStars
import kotlinx.coroutines.launch

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun EditPhotoSheet(
    api: ApiClient,
    photo: Photo,
    tree: CategoryTree?,
    onDismiss: () -> Unit,
    onSaved: (Photo) -> Unit,
) {
    val scope = rememberCoroutineScope()
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    var title by remember(photo.id) { mutableStateOf(photo.title.orEmpty()) }
    var description by remember(photo.id) { mutableStateOf(photo.description.orEmpty()) }
    var tags by remember(photo.id) { mutableStateOf(photo.tags.orEmpty()) }
    var rating by remember(photo.id) { mutableStateOf(photo.rating) }
    var categoryId by remember(photo.id) { mutableStateOf(photo.categoryId) }
    var categoryOpen by remember { mutableStateOf(false) }
    var saving by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }

    val options = categoryOptions(tree)
    val selectedCategory = options.firstOrNull { it.id == categoryId }

    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = sheetState,
    ) {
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
            Text(
                L.t("Foto bewerken", "Edit photo"),
                style = MaterialTheme.typography.titleLarge,
            )
            OutlinedTextField(
                value = title,
                onValueChange = { title = it },
                label = { Text(L.t("Titel", "Title")) },
                singleLine = true,
                modifier = Modifier.fillMaxWidth(),
            )
            OutlinedTextField(
                value = description,
                onValueChange = { description = it },
                label = { Text(L.t("Beschrijving", "Description")) },
                minLines = 3,
                maxLines = 5,
                modifier = Modifier.fillMaxWidth(),
            )
            OutlinedTextField(
                value = tags,
                onValueChange = { tags = it },
                label = { Text(L.t("Tags (komma gescheiden)", "Tags (comma separated)")) },
                singleLine = true,
                modifier = Modifier.fillMaxWidth(),
            )
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(L.t("Beoordeling", "Rating"), style = MaterialTheme.typography.bodyMedium)
                Spacer(Modifier.padding(6.dp))
                RatingStars(rating = rating, size = 26.dp, onChange = { rating = it })
            }
            Box(modifier = Modifier.fillMaxWidth()) {
                OutlinedButton(onClick = { categoryOpen = true }, modifier = Modifier.fillMaxWidth()) {
                    Text(
                        selectedCategory?.label
                            ?: L.t("Geen categorie", "No category"),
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
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.fillMaxWidth()) {
                TextButton(onClick = onDismiss, modifier = Modifier.weight(1f)) {
                    Text(L.t("Annuleren", "Cancel"))
                }
                Button(
                    onClick = {
                        saving = true
                        error = null
                        scope.launch {
                            try {
                                onSaved(
                                    api.updatePhoto(
                                        id = photo.id,
                                        title = title,
                                        description = description,
                                        tags = tags,
                                        rating = rating,
                                        categoryId = categoryId,
                                        categorySpecified = true,
                                    ),
                                )
                            } catch (exception: Exception) {
                                error = errorText(exception)
                            } finally {
                                saving = false
                            }
                        }
                    },
                    enabled = !saving,
                    modifier = Modifier.weight(1f),
                ) {
                    if (saving) CircularProgressIndicator(modifier = Modifier.height(18.dp), strokeWidth = 2.dp)
                    else Text(L.t("Opslaan", "Save"))
                }
            }
        }
    }
}
