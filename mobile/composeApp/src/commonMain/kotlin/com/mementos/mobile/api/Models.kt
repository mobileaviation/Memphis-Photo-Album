package com.mementos.mobile.api

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

@Serializable
data class User(
    val id: Int,
    val username: String,
    val email: String? = null,
    @SerialName("display_name") val displayName: String,
    val role: String,
    @SerialName("album_id") val albumId: Int? = null,
    @SerialName("album_name") val albumName: String? = null,
    @SerialName("is_active") val isActive: Boolean = true,
    @SerialName("invitation_pending") val invitationPending: Boolean = false,
    @SerialName("activation_expires_at") val activationExpiresAt: String? = null,
    @SerialName("created_at") val createdAt: String? = null,
    @SerialName("last_login_at") val lastLoginAt: String? = null,
) {
    val canEdit: Boolean get() = role == "admin" || role == "editor"
    val isAdmin: Boolean get() = role == "admin"
}

@Serializable
data class LoginResponse(
    @SerialName("access_token") val accessToken: String,
    @SerialName("token_type") val tokenType: String = "bearer",
    val user: User,
)

@Serializable
data class Album(
    val id: Int,
    val name: String,
    val slug: String,
    val description: String? = null,
    val accent: String = "pink",
    @SerialName("created_at") val createdAt: String? = null,
    @SerialName("photo_count") val photoCount: Int = 0,
    @SerialName("category_count") val categoryCount: Int = 0,
    @SerialName("member_count") val memberCount: Int = 0,
    @SerialName("cover_photo_id") val coverPhotoId: Int? = null,
    @SerialName("cover_version") val coverVersion: String? = null,
)

@Serializable
data class PreviewPhoto(
    val id: Int,
    val version: String? = null,
)

@Serializable
data class Category(
    val id: Int,
    @SerialName("album_id") val albumId: Int,
    @SerialName("parent_id") val parentId: Int? = null,
    val name: String,
    val description: String? = null,
    @SerialName("sort_order") val sortOrder: Int = 0,
    @SerialName("photo_count") val photoCount: Int = 0,
    @SerialName("total_photos") val totalPhotos: Int = 0,
    @SerialName("preview_photos") val previewPhotos: List<PreviewPhoto> = emptyList(),
    val children: List<Category> = emptyList(),
)

@Serializable
data class CategoryTree(
    val tree: List<Category> = emptyList(),
    @SerialName("total_photos") val totalPhotos: Int = 0,
    val uncategorized: Int = 0,
    @SerialName("category_count") val categoryCount: Int = 0,
)

@Serializable
data class Photo(
    val id: Int,
    @SerialName("album_id") val albumId: Int,
    @SerialName("category_id") val categoryId: Int? = null,
    @SerialName("category_name") val categoryName: String? = null,
    val title: String? = null,
    val description: String? = null,
    val tags: String? = null,
    @SerialName("original_name") val originalName: String,
    @SerialName("mime_type") val mimeType: String,
    @SerialName("is_live_photo") val isLivePhoto: Boolean = false,
    @SerialName("is_video") val isVideo: Boolean = false,
    @SerialName("duration_seconds") val durationSeconds: Double? = null,
    @SerialName("motion_original_name") val motionOriginalName: String? = null,
    @SerialName("size_bytes") val sizeBytes: Long = 0,
    val width: Int? = null,
    val height: Int? = null,
    @SerialName("taken_at") val takenAt: String? = null,
    val rating: Int = 0,
    val people: List<String> = emptyList(),
    val latitude: Double? = null,
    val longitude: Double? = null,
    val iso: Int? = null,
    @SerialName("exposure_time") val exposureTime: Double? = null,
    val aperture: Double? = null,
    val lens: String? = null,
    @SerialName("uploaded_by") val uploadedBy: Int? = null,
    @SerialName("uploader_name") val uploaderName: String? = null,
    @SerialName("created_at") val createdAt: String? = null,
    @SerialName("updated_at") val updatedAt: String? = null,
) {
    val displayTitle: String
        get() = title?.takeIf { it.isNotBlank() } ?: originalName
}

@Serializable
data class PhotoPage(
    val items: List<Photo> = emptyList(),
    val total: Int = 0,
    val page: Int = 1,
    @SerialName("page_size") val pageSize: Int = 48,
    val pages: Int = 0,
)

@Serializable
data class FailedUpload(
    val name: String? = null,
    val error: String? = null,
)

@Serializable
data class UploadResult(
    val uploaded: Int = 0,
    val failed: List<FailedUpload> = emptyList(),
    val photos: List<Photo> = emptyList(),
)

@Serializable
data class FaceSuggestion(
    @SerialName("person_id") val personId: Int,
    val name: String,
    val score: Double,
    val confidence: String = "possible",
)

@Serializable
data class Face(
    val id: Int,
    @SerialName("photo_id") val photoId: Int,
    @SerialName("person_id") val personId: Int? = null,
    val name: String? = null,
    @SerialName("is_reference") val isReference: Boolean = false,
    val dismissed: Boolean = false,
    val x: Double = 0.0,
    val y: Double = 0.0,
    val width: Double = 0.0,
    val height: Double = 0.0,
    val suggestions: List<FaceSuggestion> = emptyList(),
)

@Serializable
data class FacesResponse(
    val items: List<Face> = emptyList(),
    val total: Int = 0,
    val page: Int = 1,
    val scans: Map<String, Int> = emptyMap(),
    @SerialName("detector_available") val detectorAvailable: Boolean = false,
    @SerialName("recognition_available") val recognitionAvailable: Boolean = false,
)

@Serializable
data class Person(
    val id: Int,
    val name: String,
    val references: List<Face> = emptyList(),
)

@Serializable
data class InboxNotification(
    val id: Int,
    val title: String,
    val body: String,
    @SerialName("created_at") val createdAt: String? = null,
    val read: Boolean = false,
    val url: String? = null,
)

@Serializable
data class Inbox(
    @SerialName("unread_count") val unreadCount: Int = 0,
    val total: Int = 0,
    val items: List<InboxNotification> = emptyList(),
)

data class Session(val user: User)
