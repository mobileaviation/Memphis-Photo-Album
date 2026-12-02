package com.mementos.mobile.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.Logout
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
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
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import com.mementos.mobile.api.ApiClient
import com.mementos.mobile.api.User
import com.mementos.mobile.api.errorText
import com.mementos.mobile.platformName
import com.mementos.mobile.ui.L
import com.mementos.mobile.ui.components.InitialsAvatar
import kotlinx.coroutines.launch

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SettingsScreen(
    api: ApiClient,
    user: User,
    onBack: () -> Unit,
    onUserChanged: (User) -> Unit,
    onLoggedOut: () -> Unit,
) {
    val scope = rememberCoroutineScope()
    var displayName by remember(user.id) { mutableStateOf(user.displayName) }
    var email by remember(user.id) { mutableStateOf(user.email.orEmpty()) }
    var savingProfile by remember { mutableStateOf(false) }
    var profileMessage by remember { mutableStateOf<String?>(null) }
    var profileError by remember { mutableStateOf<String?>(null) }
    var showPassword by remember { mutableStateOf(false) }
    var showLogout by remember { mutableStateOf(false) }

    fun saveProfile() {
        savingProfile = true
        profileError = null
        profileMessage = null
        scope.launch {
            try {
                val updated = api.updateProfile(displayName.trim(), email.trim())
                onUserChanged(updated)
                profileMessage = L.t("Profiel opgeslagen.", "Profile saved.")
            } catch (exception: Exception) {
                profileError = errorText(exception)
            } finally {
                savingProfile = false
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
                    Text(
                        L.t("Instellingen", "Settings"),
                        style = MaterialTheme.typography.titleMedium,
                        fontWeight = FontWeight.SemiBold,
                    )
                },
                colors = TopAppBarDefaults.topAppBarColors(containerColor = MaterialTheme.colorScheme.background),
            )
        },
    ) { padding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding)
                .verticalScroll(rememberScrollState())
                .imePadding()
                .navigationBarsPadding()
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            Card(colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface)) {
                Row(
                    modifier = Modifier.fillMaxWidth().padding(16.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(14.dp),
                ) {
                    InitialsAvatar(user.displayName, size = 56.dp)
                    Column {
                        Text(user.displayName, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                        Text(
                            "@${user.username} · ${roleLabel(user.role)}",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                        user.albumName?.let {
                            Text(it, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                    }
                }
            }

            Text(L.t("Profiel", "Profile"), style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
            OutlinedTextField(
                value = displayName,
                onValueChange = { displayName = it },
                label = { Text(L.t("Weergavenaam", "Display name")) },
                singleLine = true,
                modifier = Modifier.fillMaxWidth(),
            )
            OutlinedTextField(
                value = email,
                onValueChange = { email = it },
                label = { Text(L.t("E-mail", "E-mail")) },
                singleLine = true,
                modifier = Modifier.fillMaxWidth(),
            )
            profileError?.let { Text(it, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall) }
            profileMessage?.let { Text(it, color = MaterialTheme.colorScheme.primary, style = MaterialTheme.typography.bodySmall) }
            Button(onClick = ::saveProfile, enabled = !savingProfile) {
                Text(if (savingProfile) L.t("Opslaan…", "Saving…") else L.t("Profiel opslaan", "Save profile"))
            }

            Spacer(Modifier.height(2.dp))
            Text(L.t("Beveiliging", "Security"), style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
            OutlinedButton(onClick = { showPassword = true }) {
                Icon(Icons.Default.Lock, contentDescription = null)
                Spacer(Modifier.padding(4.dp))
                Text(L.t("Wachtwoord wijzigen", "Change password"))
            }

            Spacer(Modifier.height(2.dp))
            Text(L.t("Server", "Server"), style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
            Card(colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant)) {
                Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Text(api.baseUrl, style = MaterialTheme.typography.bodyMedium)
                    Text(
                        L.t(
                            "Het serveradres wijzigen kan door uit te loggen en opnieuw in te loggen.",
                            "To change the server address, sign out and sign in again.",
                        ),
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }

            Spacer(Modifier.height(2.dp))
            Text(L.t("Meldingen", "Notifications"), style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
            Card(colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant)) {
                Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Text(
                        L.t("Pushmeldingen op dit toestel", "Push notifications on this device"),
                        style = MaterialTheme.typography.bodyMedium,
                        fontWeight = FontWeight.Medium,
                    )
                    Text(
                        L.t(
                            "De app ondersteunt de meldingen-inbox. Native push vereist nog FCM/APNs-configuratie op de server.",
                            "The app supports the notification inbox. Native push still requires FCM/APNs configuration on the server.",
                        ),
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }

            Spacer(Modifier.height(2.dp))
            Text(
                "${platformName()} · MeMenTos Mobile 1.0.0",
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.outline,
            )

            OutlinedButton(
                onClick = { showLogout = true },
                modifier = Modifier.fillMaxWidth(),
            ) {
                Icon(Icons.AutoMirrored.Filled.Logout, contentDescription = null)
                Spacer(Modifier.padding(4.dp))
                Text(L.t("Uitloggen", "Sign out"))
            }
            Spacer(Modifier.height(24.dp))
        }
    }

    if (showPassword) {
        ChangePasswordDialog(
            api = api,
            onDismiss = { showPassword = false },
        )
    }

    if (showLogout) {
        AlertDialog(
            onDismissRequest = { showLogout = false },
            title = { Text(L.t("Uitloggen?", "Sign out?")) },
            text = { Text(L.t("Je moet opnieuw inloggen om foto's te bekijken.", "You'll need to sign in again to view photos.")) },
            confirmButton = {
                TextButton(onClick = {
                    showLogout = false
                    onLoggedOut()
                }) { Text(L.t("Uitloggen", "Sign out")) }
            },
            dismissButton = { TextButton(onClick = { showLogout = false }) { Text(L.t("Annuleren", "Cancel")) } },
        )
    }
}

@Composable
private fun ChangePasswordDialog(api: ApiClient, onDismiss: () -> Unit) {
    val scope = rememberCoroutineScope()
    var current by remember { mutableStateOf("") }
    var new by remember { mutableStateOf("") }
    var confirm by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(L.t("Wachtwoord wijzigen", "Change password")) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                OutlinedTextField(
                    value = current,
                    onValueChange = { current = it },
                    label = { Text(L.t("Huidig wachtwoord", "Current password")) },
                    visualTransformation = PasswordVisualTransformation(),
                    singleLine = true,
                )
                OutlinedTextField(
                    value = new,
                    onValueChange = { new = it },
                    label = { Text(L.t("Nieuw wachtwoord", "New password")) },
                    visualTransformation = PasswordVisualTransformation(),
                    singleLine = true,
                )
                OutlinedTextField(
                    value = confirm,
                    onValueChange = { confirm = it },
                    label = { Text(L.t("Bevestig wachtwoord", "Confirm password")) },
                    visualTransformation = PasswordVisualTransformation(),
                    singleLine = true,
                )
                error?.let { Text(it, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall) }
            }
        },
        confirmButton = {
            TextButton(
                enabled = !busy,
                onClick = {
                    when {
                        new.length < 8 -> error = L.t("Gebruik minimaal 8 tekens.", "Use at least 8 characters.")
                        new != confirm -> error = L.t("De wachtwoorden zijn niet gelijk.", "The passwords do not match.")
                        else -> {
                            busy = true
                            error = null
                            scope.launch {
                                try {
                                    api.changePassword(current, new)
                                    onDismiss()
                                } catch (exception: Exception) {
                                    error = errorText(exception)
                                } finally {
                                    busy = false
                                }
                            }
                        }
                    }
                },
            ) { Text(L.t("Opslaan", "Save")) }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text(L.t("Annuleren", "Cancel")) } },
    )
}

private fun roleLabel(role: String): String = when (role) {
    "admin" -> L.t("beheerder", "administrator")
    "editor" -> L.t("bewerker", "editor")
    else -> L.t("kijker", "viewer")
}
