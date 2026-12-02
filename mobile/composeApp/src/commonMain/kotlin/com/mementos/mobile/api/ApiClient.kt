package com.mementos.mobile.api

import com.mementos.mobile.AppJson
import com.mementos.mobile.KeyValueStore
import com.mementos.mobile.httpClientEngine
import com.mementos.mobile.readSessionUser
import com.mementos.mobile.writeSession
import io.ktor.client.HttpClient
import io.ktor.client.call.body
import io.ktor.client.plugins.HttpTimeout
import io.ktor.client.plugins.contentnegotiation.ContentNegotiation
import io.ktor.client.request.delete
import io.ktor.client.request.forms.formData
import io.ktor.client.request.forms.submitFormWithBinaryData
import io.ktor.client.request.get
import io.ktor.client.request.header
import io.ktor.client.request.parameter
import io.ktor.client.request.patch
import io.ktor.client.request.post
import io.ktor.client.request.put
import io.ktor.client.request.setBody
import io.ktor.client.statement.HttpResponse
import io.ktor.client.statement.bodyAsText
import io.ktor.http.ContentType
import io.ktor.http.Headers
import io.ktor.http.HttpHeaders
import io.ktor.http.contentType
import io.ktor.http.encodeURLParameter
import io.ktor.http.isSuccess
import io.ktor.serialization.kotlinx.json.json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put

class ApiException(val status: Int, message: String) : Exception(message)

data class UploadItem(val name: String, val bytes: ByteArray)

fun errorText(error: Throwable): String = when (error) {
    is ApiException -> error.message ?: "The server rejected the request."
    else -> error.message?.takeIf { it.isNotBlank() }?.let { "Cannot reach the server: $it" }
        ?: "Cannot reach the server. Check the address and your connection."
}

fun normalizeServerUrl(value: String): String {
    var url = value.trim()
    if (!url.contains("://")) url = "https://$url"
    return url.trimEnd('/')
}

private fun mimeType(name: String): String = when (name.substringAfterLast('.', "").lowercase()) {
    "png" -> "image/png"
    "webp" -> "image/webp"
    "gif" -> "image/gif"
    "heic" -> "image/heic"
    "heif" -> "image/heif"
    "mp4", "m4v" -> "video/mp4"
    "mov" -> "video/quicktime"
    "webm" -> "video/webm"
    else -> "image/jpeg"
}

class ApiClient(private val store: KeyValueStore) {
    private val client = HttpClient(httpClientEngine()) {
        install(ContentNegotiation) {
            json(AppJson)
        }
        install(HttpTimeout) {
            requestTimeoutMillis = 300_000
            connectTimeoutMillis = 20_000
            socketTimeoutMillis = 300_000
        }
    }

    var baseUrl: String = normalizeServerUrl(store.getString("server.url") ?: com.mementos.mobile.defaultServerUrl())
        private set

    var token: String? = store.getString("token")
        private set

    val apiBase: String get() = "$baseUrl/api"
    val isLoggedIn: Boolean get() = !token.isNullOrBlank()

    private fun io.ktor.client.request.HttpRequestBuilder.auth() {
        token?.takeIf { it.isNotBlank() }?.let { header(HttpHeaders.Authorization, "Bearer $it") }
    }

    private fun url(path: String): String = if (path.startsWith("http")) path else "$apiBase$path"

    suspend fun login(serverUrl: String, username: String, password: String): Session {
        val clean = normalizeServerUrl(serverUrl)
        val response = client.post("$clean/api/auth/login") {
            contentType(ContentType.Application.Json)
            setBody(LoginRequest(username.trim(), password))
        }
        val result: LoginResponse = response.decode()
        baseUrl = clean
        token = result.accessToken
        store.putString("server.url", clean)
        store.putString("token", result.accessToken)
        val session = Session(result.user)
        store.writeSession(session)
        return session
    }

    suspend fun restoreSession(): Session? {
        val savedToken = token ?: return null
        return try {
            val user = me()
            Session(user).also { store.writeSession(it) }
        } catch (error: ApiException) {
            if (error.status == 401) {
                clearToken()
                null
            } else {
                store.readSessionUser()?.let(::Session)
            }
        } catch (_: Exception) {
            store.readSessionUser()?.let(::Session)
        }
    }

    fun logout() {
        clearToken()
    }

    private fun clearToken() {
        token = null
        store.putString("token", null)
        store.writeSession(null)
    }

    suspend fun me(): User {
        val user: User = client.get(url("/auth/me")) { auth() }.decode()
        store.writeSession(Session(user))
        return user
    }

    suspend fun updateProfile(displayName: String?, email: String?): User {
        val body = buildJsonObject {
            if (displayName != null) put("display_name", displayName)
            if (email != null) put("email", email)
        }
        val user: User = client.patch(url("/auth/profile")) {
            auth()
            contentType(ContentType.Application.Json)
            setBody(body.toString())
        }.decode()
        store.writeSession(Session(user))
        return user
    }

    suspend fun changePassword(current: String, new: String) {
        val response = client.post(url("/auth/change-password")) {
            auth()
            contentType(ContentType.Application.Json)
            setBody(buildJsonObject {
                put("current_password", current)
                put("new_password", new)
            }.toString())
        }
        response.ensureSuccess()
    }

    suspend fun albums(): List<Album> = client.get(url("/albums")) { auth() }.decode()

    suspend fun album(id: Int): Album = client.get(url("/albums/$id")) { auth() }.decode()

    suspend fun categoryTree(albumId: Int): CategoryTree =
        client.get(url("/albums/$albumId/tree")) { auth() }.decode()

    suspend fun photos(
        albumId: Int,
        categoryId: Int? = null,
        uncategorized: Boolean = false,
        query: String? = null,
        minRating: Int = 0,
        sort: String = "newest",
        page: Int = 1,
        pageSize: Int = 100,
    ): PhotoPage = client.get(url("/photos")) {
        auth()
        parameter("album_id", albumId)
        if (uncategorized) parameter("uncategorized", true)
        else if (categoryId != null) parameter("category_id", categoryId)
        if (!query.isNullOrBlank()) parameter("q", query.trim())
        if (minRating > 0) parameter("min_rating", minRating)
        parameter("sort", sort)
        parameter("page", page)
        parameter("page_size", pageSize)
    }.decode()

    suspend fun photo(id: Int): Photo = client.get(url("/photos/$id")) { auth() }.decode()

    suspend fun updatePhoto(
        id: Int,
        title: String?,
        description: String?,
        tags: String?,
        rating: Int,
        categoryId: Int?,
        categorySpecified: Boolean,
    ): Photo {
        val body = buildJsonObject {
            put("title", title?.takeIf { it.isNotBlank() }?.let(::JsonPrimitive) ?: JsonNull)
            put("description", description?.takeIf { it.isNotBlank() }?.let(::JsonPrimitive) ?: JsonNull)
            put("tags", tags?.takeIf { it.isNotBlank() }?.let(::JsonPrimitive) ?: JsonNull)
            put("rating", rating)
            if (categorySpecified) {
                put("category_id", categoryId?.let(::JsonPrimitive) ?: JsonNull)
            }
        }
        return client.patch(url("/photos/$id")) {
            auth()
            contentType(ContentType.Application.Json)
            setBody(body.toString())
        }.decode()
    }

    suspend fun ratePhoto(id: Int, rating: Int): Photo = client.patch(url("/photos/$id")) {
        auth()
        contentType(ContentType.Application.Json)
        setBody(buildJsonObject { put("rating", rating) }.toString())
    }.decode()

    suspend fun deletePhoto(id: Int) {
        client.delete(url("/photos/$id")) { auth() }.ensureSuccess()
    }

    suspend fun upload(albumId: Int, categoryId: Int?, files: List<UploadItem>): UploadResult {
        val response = client.submitFormWithBinaryData(
            url = url("/photos/upload"),
            formData = formData {
                append("album_id", albumId.toString())
                if (categoryId != null) append("category_id", categoryId.toString())
                files.forEach { file ->
                    append(
                        "files",
                        file.bytes,
                        Headers.build {
                            append(HttpHeaders.ContentType, mimeType(file.name))
                            append(HttpHeaders.ContentDisposition, "filename=\"${file.name.replace("\"", "")}\"")
                        },
                    )
                }
            },
        ) {
            auth()
        }
        return response.decode()
    }

    suspend fun faceCropBytes(faceId: Int): ByteArray =
        client.get(url("/faces/$faceId/crop")) { auth() }.body()

    suspend fun faces(albumId: Int, unassigned: Boolean = true, page: Int = 1): FacesResponse =
        client.get(url("/faces")) {
            auth()
            parameter("album_id", albumId)
            if (unassigned) parameter("unassigned", true)
            parameter("page", page)
        }.decode()

    suspend fun scanFaces(albumId: Int) {
        client.post(url("/faces/scan")) {
            auth()
            contentType(ContentType.Application.Json)
            setBody(buildJsonObject { put("album_id", albumId) }.toString())
        }.ensureSuccess()
    }

    suspend fun assignFace(faceId: Int, personId: Int? = null, name: String? = null, dismissed: Boolean = false): Face {
        val body = buildJsonObject {
            when {
                dismissed -> put("dismissed", true)
                personId != null -> put("person_id", personId)
                !name.isNullOrBlank() -> put("name", name.trim())
            }
        }
        return client.patch(url("/faces/$faceId")) {
            auth()
            contentType(ContentType.Application.Json)
            setBody(body.toString())
        }.decode()
    }

    suspend fun people(albumId: Int): List<Person> =
        client.get(url("/face-people")) { auth(); parameter("album_id", albumId) }.decode()

    suspend fun createPerson(albumId: Int, name: String): Person = client.post(url("/face-people")) {
        auth()
        contentType(ContentType.Application.Json)
        setBody(buildJsonObject {
            put("album_id", albumId)
            put("name", name.trim())
        }.toString())
    }.decode()

    suspend fun renamePerson(personId: Int, name: String): Person = client.patch(url("/face-people/$personId")) {
        auth()
        contentType(ContentType.Application.Json)
        setBody(buildJsonObject { put("name", name.trim()) }.toString())
    }.decode()

    suspend fun deletePerson(personId: Int) {
        client.delete(url("/face-people/$personId")) { auth() }.ensureSuccess()
    }

    suspend fun notifications(): Inbox = client.get(url("/notifications")) { auth() }.decode()

    suspend fun markNotificationRead(id: Int) {
        client.post(url("/notifications/$id/read")) { auth() }.ensureSuccess()
    }

    suspend fun markAllNotificationsRead() {
        client.post(url("/notifications/read-all")) { auth() }.ensureSuccess()
    }

    fun mediaUrl(photoId: Int, kind: String = "thumb", version: String? = null): String {
        val suffix = version?.let { "&v=${it.encodeURLParameter()}" } ?: ""
        return "$apiBase/photos/$photoId/$kind?token=${(token ?: "").encodeURLParameter()}$suffix"
    }

    fun faceCropUrl(faceId: Int): String =
        "$apiBase/faces/$faceId/crop?token=${(token ?: "").encodeURLParameter()}"

    fun originalUrl(photoId: Int): String = mediaUrl(photoId, "original")

    fun videoUrl(photoId: Int): String = mediaUrl(photoId, "video")

    private suspend fun HttpResponse.ensureSuccess() {
        if (!status.isSuccess()) throw ApiException(status.value, errorMessage())
    }

    private suspend inline fun <reified T> HttpResponse.decode(): T {
        if (status.isSuccess()) return body()
        throw ApiException(status.value, errorMessage())
    }

    private suspend fun HttpResponse.errorMessage(): String {
        val text = bodyAsText()
        val detail = runCatching {
            (AppJson.parseToJsonElement(text) as? JsonObject)?.get("detail")
        }.getOrNull()
        return when (detail) {
            is JsonPrimitive -> detail.content
            is JsonArray -> detail.joinToString(", ") { entry ->
                val obj = entry as? JsonObject
                obj?.get("msg")?.let { runCatching { it.jsonPrimitive.content }.getOrNull() }
                    ?: entry.toString()
            }
            else -> text.take(300).ifBlank { "Request failed with status ${status.value}." }
        }
    }
}

@kotlinx.serialization.Serializable
private data class LoginRequest(val username: String, val password: String)
